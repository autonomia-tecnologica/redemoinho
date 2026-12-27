"""Resolve the deploy plan: the host manifest plus the extensions the instance declares.

The core does not know any extension by name or path. `instance/redemoinho.yaml` has an
`extensions:` list; each item names a path relative to the checkout and the hosts it targets.
For a targeted host, the extension must provide `deploy/<host>.yaml` with the same sections as
the host manifest (`units`, `dropins`, `files`, `system_files`, `sudoers`, `symlinks`, `stacks`,
`packages`). The resolver merges those lists and fails on a duplicate name, so an extension
never silently overrides the core.

Catalogs (`services.yaml`) are global: every extension that has one contributes to the app and
route render, even when the extension only deploys on another host. The VPS render receives the
catalog paths as `--extra-catalog`.

The merged manifest is written to a 0600 temporary file outside the repository and passed to
Ansible as `-e local_server_manifest_file=<path>`. The instance keeps only the declaration; the merged plan
is not stored.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from redemoinho_cli.ext import api


def _service_manifest():
    """The compiler lives next to the render (it runs on the NAS too); load it by file location."""
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "desktop" / "service_manifest.py"
    spec = importlib.util.spec_from_file_location("service_manifest", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

# `obsolete` e `credentials` também vêm do fragmento: quem abandona o caminho ou injeta a credencial
# é a extensão dona do app. Como toda seção do fragmento, cada entrada precisa de `name`.
SECTION_KEYS = (
    "units", "dropins", "files", "system_files", "sudoers", "symlinks", "stacks", "packages",
    "obsolete", "credentials", "oidc_clients",
)


class PlanError(ValueError):
    """The plan cannot be resolved; nothing may be applied."""

    def __init__(self, message, code=None, fields=None):
        super().__init__(message)
        self.code = code
        self.fields = fields or {}


def services_enabled(instance_root: Path) -> list[str]:
    """A lista `SERVICES_ENABLED` do `redemoinho.yaml`: nomes dos serviços do catálogo a ligar.

    Sem a chave (ou vazia), nenhum serviço é ligado: o catálogo declara, a instância liga. Chave
    que não é lista de nomes para o deploy antes de qualquer host (`PlanError.code`).
    """
    path = instance_root / api.house_values.FILE_NAME
    if not path.is_file():
        return []
    try:
        _, values = api.house_values.load_document(instance_root)
    except ValueError as error:
        raise PlanError("deploy.broken_conf", code="deploy.broken_conf",
                        fields={"path": str(path), "message": str(error)}) from error
    if "SERVICES_ENABLED" not in values or values["SERVICES_ENABLED"] in (None, ""):
        return []
    raw = values["SERVICES_ENABLED"]
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = None
    if not isinstance(raw, list) or not all(isinstance(n, str) and n.strip() for n in raw):
        raise PlanError("deploy.invalid_services_enabled", code="deploy.invalid_services_enabled",
                        fields={"path": str(path)})
    return [n.strip() for n in raw]


def catalog(checkout: Path) -> dict:
    """O catálogo do desktop lido do checkout, com os serviços declarados em `service.yaml` (arch-329)."""
    path = checkout / "ansible" / "files" / "trusted-device" / "services.yaml"
    if not path.is_file():
        return {}
    data = _load_yaml(path)
    manifest = _service_manifest()
    try:
        compiled = manifest.compile_all(checkout, checkout, api.yaml_loads)
    except manifest.ServiceError as error:
        raise PlanError(str(error)) from error
    data["services"] = [*(data.get("services") or []), *compiled]
    return data


def _is_off(entry: dict, enabled: list[str], catalog: dict) -> bool:
    """Stack de serviço do catálogo sem nenhum serviço ligado (um compose pode servir vários)."""
    services = [svc for svc in catalog.get("services") or [] if isinstance(svc, dict)]
    names = {str(svc.get("name")) for svc in services if svc.get("compose") == entry.get("file")}
    if not names:
        name = str(entry.get("name") or "")
        names = {str(svc.get("name")) for svc in services} & {name}
    return bool(names) and not names & set(enabled)


def filter_stacks(manifest: dict, enabled: list[str], catalog: dict) -> dict:
    """Manifesto só com os stacks dos serviços ligados (o resto desliga no host).

    Stack que não é serviço do catálogo (mídia, backup, extensão) fica como está.
    """
    stacks = manifest.get("stacks")
    if not isinstance(stacks, list):
        return manifest
    manifest = dict(manifest)
    manifest["stacks"] = [e for e in stacks if isinstance(e, dict) and not _is_off(e, enabled, catalog)]
    return manifest


def disabled_services(manifest: dict, enabled: list[str], catalog: dict) -> list[dict]:
    """Stacks do catálogo que estão no manifesto e não estão ligados (para o deploy baixar)."""
    return [e for e in manifest.get("stacks") or []
            if isinstance(e, dict) and _is_off(e, enabled, catalog)]


def _load_yaml(path: Path) -> dict:
    try:
        data = api.yaml_loads(path.read_text(encoding="utf-8")) or {}
    except (api.YamlError, OSError, UnicodeDecodeError) as error:
        raise PlanError(f"não consegui ler {path}: {error}") from error
    if not isinstance(data, dict):
        raise PlanError(f"{path}: o documento precisa ser um mapa")
    return data


def extensions(instance_root: Path) -> list[dict]:
    """Declared extensions: [{"path": "extras/media", "targets": ["nas"]}], in file order."""
    path = instance_root / api.house_values.FILE_NAME
    if not path.is_file():
        return []
    raw = _load_yaml(path).get("extensions", [])
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise PlanError(f"{path}: `extensions` precisa ser uma lista")
    result = []
    for item in raw:
        if not isinstance(item, dict):
            raise PlanError(f"{path}: cada extensão precisa ser um mapa")
        rel = item.get("path")
        targets = item.get("targets")
        if not isinstance(rel, str) or not rel.strip():
            raise PlanError(f"{path}: extensão sem `path`")
        if not isinstance(targets, list) or not targets:
            raise PlanError(f"{path}: extensão {rel!r} sem `targets`")
        if any(not isinstance(target, str) or not target.strip() for target in targets):
            raise PlanError(f"{path}: extensão {rel!r} tem `targets` inválido")
        result.append({"path": rel.strip(), "targets": [target.strip() for target in targets]})
    return result


def extension_root(checkout: Path, rel: str) -> Path:
    """Absolute extension root, refusing an absolute path or one that escapes the checkout."""
    candidate = Path(rel)
    if candidate.is_absolute():
        raise PlanError(f"extensão {rel!r}: o caminho precisa ser relativo ao checkout")
    root = (checkout / candidate).resolve()
    base = checkout.resolve()
    if root != base and base not in root.parents:
        raise PlanError(f"extensão {rel!r}: o caminho escapa do checkout")
    if not root.is_dir():
        raise PlanError(f"extensão {rel!r}: pasta ausente em {root}")
    return root


def catalogs(checkout: Path, instance_root: Path) -> list[Path]:
    """`services.yaml` of every declared extension that has one, in declaration order."""
    found = []
    for item in extensions(instance_root):
        path = extension_root(checkout, item["path"]) / "services.yaml"
        if path.is_file():
            found.append(path)
    return found


def icon_dirs(checkout: Path, instance_root: Path) -> list[Path]:
    """`icons/` of every declared extension that has one, in declaration order."""
    found = []
    for item in extensions(instance_root):
        path = extension_root(checkout, item["path"]) / "icons"
        if path.is_dir():
            found.append(path)
    return found


def merge_host(checkout: Path, instance_root: Path, host: str,
               manifest_path: Path) -> tuple[dict | None, list[Path]]:
    """(merged manifest, catalogs) for `host`, or (None, []) when no extension targets it.

    Raises PlanError when a targeted extension lacks `deploy/<host>.yaml`, when a name repeats
    across the core and the extension, or when an entry points to a repo not declared in the
    host manifest.
    """
    selected = [item for item in extensions(instance_root) if host in item["targets"]]
    if not selected:
        # Sem extensão: o manifesto do host vale como está (e o filtro de serviços ligados ainda
        # precisa dele), então lê e devolve o manifesto direto.
        return (_load_yaml(manifest_path), []) if manifest_path.is_file() else (None, [])
    manifest = _load_yaml(manifest_path)
    repos = {
        str(item.get("name")) for item in manifest.get("repos", [])
        if isinstance(item, dict) and item.get("name")
    }
    found_catalogs: list[Path] = []
    duplicates: list[str] = []
    for item in selected:
        root = extension_root(checkout, item["path"])
        fragment = root / "deploy" / f"{host}.yaml"
        if not fragment.is_file():
            raise PlanError(f"extensão {item['path']!r}: falta deploy/{host}.yaml")
        data = _load_yaml(fragment)
        catalog = root / "services.yaml"
        if catalog.is_file():
            found_catalogs.append(catalog)
        for key in SECTION_KEYS:
            if key not in data:
                continue
            entries = data[key]
            if not isinstance(entries, list):
                raise PlanError(f"{item['path']}/{key}: precisa ser uma lista")
            current = manifest.setdefault(key, [])
            if not isinstance(current, list):
                raise PlanError(f"{manifest_path}: `{key}` do host precisa ser uma lista")
            names = {str(entry.get("name")) for entry in current if isinstance(entry, dict)}
            for entry in entries:
                if not isinstance(entry, dict) or not entry.get("name"):
                    raise PlanError(f"{item['path']}/{key}: cada entrada precisa de `name`")
                name = str(entry["name"])
                if name in names:
                    existing = next(
                        (item for item in current
                         if isinstance(item, dict) and str(item.get("name")) == name),
                        None,
                    )
                    # Migração: a cópia manual idêntica à entrada da extensão não é conflito.
                    # Quando os campos divergem, é erro e a pessoa decide qual vale.
                    if existing == entry:
                        continue
                    duplicates.append(f"{key}: {name}")
                    continue
                repo = entry.get("repo")
                if repo and repos and str(repo) not in repos:
                    raise PlanError(
                        f"{key}: {name!r} aponta repo {repo!r}, que não está em `repos` do manifesto"
                    )
                names.add(name)
                current.append(entry)
    if duplicates:
        raise PlanError(
            f"nomes já existem no manifesto de {host}: {', '.join(duplicates)}; "
            f"remova a cópia manual antes de habilitar a extensão"
        )
    return manifest, found_catalogs


def write_manifest(manifest: dict) -> Path:
    """Write the merged manifest as YAML in a 0600 file outside the repository."""
    handle = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", prefix="redemoinho-plan-", suffix=".yaml", delete=False,
    )
    try:
        with handle:
            handle.write(api.yaml_dumps(manifest))
        os.chmod(handle.name, 0o600)
    except BaseException:
        try:
            os.unlink(handle.name)
        except OSError:
            pass
        raise
    return Path(handle.name)
