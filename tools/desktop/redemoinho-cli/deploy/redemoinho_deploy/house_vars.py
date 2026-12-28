"""House values -> Ansible extra-vars for `redemoinho deploy vps`.

`instance/redemoinho.yaml` is the only source of the house values. The Ansible inventory keeps
only structure (paths, unit/file lists, catalog selection); the values that used to be copied into
`host_vars/vps/vars.yml` are rendered here, in a temporary JSON file passed as `-e @file`.

Precedence: Ansible gives extra-vars the highest precedence, so the conf wins over `host_vars`
and `group_vars` (the duplicated keys were removed from the instance host_vars). The file is
created with mode 0600 outside the repository and removed after the playbook exits.

The mapping is intentionally explicit: adding a value to the conf does not silently invent an
Ansible variable. Text values fail closed when missing/empty; list values accept the YAML list
(the normal form) or a JSON-encoded list (what `redemoinho set KEY '[...]'` writes).
"""
import json
import os
import tempfile
from pathlib import Path

PROGRAM = "redemoinho deploy"


class HouseValuesError(ValueError):
    """The conf cannot produce the extra-vars (a key is missing or has the wrong shape)."""


class MissingHouseValue(HouseValuesError):
    """Keys absent/empty in the conf. The message carries only the key names, never the values."""

    def __init__(self, keys):
        self.keys = tuple(keys)
        super().__init__(", ".join(self.keys))


class InvalidHouseValue(HouseValuesError):
    """A key that exists but is not what the mapping expects (e.g. a text where a list was due)."""

    def __init__(self, key, expected):
        self.key = key
        self.expected = expected
        super().__init__(f"{key}: {expected}")


# (conf key, Ansible variable(s), shape, may be empty)
SPECS = (
    ("DOMAIN", ("border_server_domain",), "text", False),
    # The render script and the compose files read BORDER_SERVER_TAILNET_IP; Ansible connects to ansible_host.
    ("BORDER_SERVER_TAILNET_IP", ("ansible_host", "BORDER_SERVER_TAILNET_IP"), "text", False),
    ("VPS_PUBLIC_IP", ("vps_public_ip",), "text", False),
    ("TAILNET_IP_PC", ("vps_desktop_tailnet_ip",), "text", False),
    ("TAILNET_IP_NAS", ("border_server_local_server_tailnet_ip",), "text", False),
    ("DNS_PROVIDER", ("border_server_dns_provider",), "text", False),
    ("DNS_MODULE_VERSION", ("border_server_dns_module_version",), "text", False),
    ("DNS_TOKEN_VAULT_KEY", ("vps_dns_token_vault_key",), "text", False),
    ("BORDER_SERVER_ADMIN_USERS", ("vps_admin_users",), "users", False),
    ("BORDER_SERVER_GUEST_USERS", ("vps_guest_users",), "users", True),
    ("BORDER_SERVER_SUITE_APPS", ("vps_suite_apps",), "apps", True),
    # Opt-in dos serviços do NAS: nomes do catálogo a ligar. Ausente/vazio = nenhum ligado.
    ("SERVICES_ENABLED", ("services_enabled", "nas_services_enabled", "vps_services_enabled"),
     "names", True),  # optional: absent = none enabled
)


def _is_empty(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _text(value):
    if not isinstance(value, (str, int, float)):
        raise InvalidHouseValue("", "texto")
    text = str(value).strip()
    if not text:
        raise InvalidHouseValue("", "texto não vazio")
    if "\n" in text or "\r" in text or "\x00" in text:
        raise InvalidHouseValue("", "texto de uma linha")
    return text


def _list(value):
    """A YAML list, or a JSON list (the text form `redemoinho set` writes)."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError as error:
            raise InvalidHouseValue("", "lista YAML ou JSON") from error
    if not isinstance(value, list):
        raise InvalidHouseValue("", "lista")
    return value


def _users(key, value, allow_empty):
    users = []
    try:
        items = _list(value)
    except InvalidHouseValue as error:
        raise InvalidHouseValue(key, error.expected) from None
    for item in items:
        if not isinstance(item, str) or not item.strip():
            raise InvalidHouseValue(key, "lista de nomes de usuário")
        users.append(item.strip())
    if not allow_empty and not users:
        raise InvalidHouseValue(key, "lista de usuários não vazia")
    return users


def _names(key, value, allow_empty):
    """A list of service names: YAML list or JSON list; each a short lowercase name."""
    try:
        items = _list(value)
    except InvalidHouseValue as error:
        raise InvalidHouseValue(key, error.expected) from None
    names = []
    for item in items:
        if not isinstance(item, str) or not item.strip():
            raise InvalidHouseValue(key, "lista de nomes de serviço")
        names.append(item.strip())
    if not allow_empty and not names:
        raise InvalidHouseValue(key, "lista de serviços não vazia")
    return names


def _apps(key, value):
    apps = []
    try:
        items = _list(value)
    except InvalidHouseValue as error:
        raise InvalidHouseValue(key, error.expected) from None
    for item in items:
        if not isinstance(item, dict):
            raise InvalidHouseValue(key, "lista de mapas (name, label, description, groups)")
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            raise InvalidHouseValue(key, "cada app precisa de `name`")
        apps.append(dict(item))
    return apps


def extra_vars(values):
    """Ansible extra-vars (dict) from the conf `values`; raises HouseValuesError.

    Only the variables declared in SPECS are produced. A value never appears in the exception.
    """
    result = {}
    missing = []
    for key, names, shape, allow_empty in SPECS:
        value = values.get(key)
        if _is_empty(value):
            if allow_empty and key == "SERVICES_ENABLED":
                # Ausente/vazio = nenhum servico ligado (o catalogo declara, a instancia liga).
                for name in names:
                    result[name] = []
                continue
            missing.append(key)
            continue
        if shape == "text":
            try:
                rendered = _text(value)
            except InvalidHouseValue as error:
                raise InvalidHouseValue(key, error.expected) from None
        elif shape == "users":
            rendered = _users(key, value, allow_empty)
        elif shape == "apps":
            rendered = _apps(key, value)
        elif shape == "names":
            rendered = _names(key, value, allow_empty)
        else:  # pragma: no cover - SPECS is a closed table
            raise InvalidHouseValue(key, "forma conhecida")
        for name in names:
            result[name] = rendered
    if missing:
        raise MissingHouseValue(missing)
    return result


def write_extra_vars(mapping):
    """Write the mapping as JSON in a 0600 file outside the repository; return its path."""
    handle = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", prefix="redemoinho-extra-vars-", suffix=".json",
        delete=False,
    )
    try:
        with handle:
            json.dump(mapping, handle, ensure_ascii=False, sort_keys=True)
            handle.write("\n")
        os.chmod(handle.name, 0o600)
    except BaseException:
        try:
            os.unlink(handle.name)
        except OSError:
            pass
        raise
    return Path(handle.name)
