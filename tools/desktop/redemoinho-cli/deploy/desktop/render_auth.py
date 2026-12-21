"""Login part of a Caddy site: forward_auth to Authelia, antispoof and `proxy_login` (sec-206).

Used by render.py (same folder), which owns the catalog and the site block. `proxy_login` is item 3
of sec-206: the app only has its own login, so the Caddy injects the default user of the role.
`json_body` swaps the body of the app's login POST; `form_body` does the same with an urlencoded
form, for the admin only (anyone else gets 403 on that POST); `basic` sets `Authorization` from a
file. Whoever Authelia puts in `admin_group` is admin; everyone else gets the guest credential.

Only the standard library.
"""

from __future__ import annotations

import json
import re

AUTHELIA_COPY_HEADERS = "Remote-User Remote-Groups Remote-Name Remote-Email"
# Every authelia route drops the client's copies before anything else: forward_auth replaces them
# only on the requests it checks, and public paths or fixed answers come before it.
REMOTE_HEADERS = AUTHELIA_COPY_HEADERS.split()
PROXY_LOGIN_TYPES = ("json_body", "form_body", "basic")
# Credential files of `proxy_login`, from ~/.config/caddy/site/creds on the node (site/ is /etc/caddy).
CREDS_DIR = "/etc/caddy/creds"
CRED_FILE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
GROUP_RE = re.compile(r"^[a-z0-9-]+$")


class ProxyLoginError(ValueError):
    """Invalid `proxy_login`; render.py turns it into CatalogError."""


# ---------------------------------------------------------------- validation


def _check_paths(where: str, value, *, required: bool = False) -> list[str]:
    """List of request paths starting with /, no repeats, no whitespace, brace or backtick."""
    if value is None and not required:
        return []
    if not isinstance(value, list) or (required and not value) or not all(
        isinstance(p, str) and p.startswith("/") and not any(c.isspace() or c in "`{}" for c in p)
        for p in value
    ) or len(set(value)) != len(value):
        raise ProxyLoginError(f"{where} precisa ser lista de caminhos com /, sem repetir")
    return value


def _check_cred_file(where: str, value) -> str:
    """Credential file name in CREDS_DIR (never the value in the repo)."""
    if not isinstance(value, str) or not CRED_FILE_RE.match(value):
        raise ProxyLoginError(f"{where} precisa ser nome de arquivo em {CREDS_DIR}")
    return value


def _json_literal(where: str, value) -> str:
    """Compact JSON for a Caddyfile backtick token.

    Caddy leaves the JSON structure alone (`{"a":1}` is not a known placeholder), but a string with
    braces could name one (`{path}`), so strings carry no brace, backtick or backslash.
    """
    if not isinstance(value, (dict, list)):
        raise ProxyLoginError(f"{where} precisa ser um mapa ou uma lista (vira JSON)")

    def strings(node):
        if isinstance(node, dict):
            for key, item in node.items():
                yield str(key)
                yield from strings(item)
        elif isinstance(node, list):
            for item in node:
                yield from strings(item)
        elif isinstance(node, str):
            yield node

    if any(c in text for text in strings(value) for c in "{}`\\"):
        raise ProxyLoginError(f"{where} não pode ter chave, crase nem barra invertida em texto")
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _validate_json_body(name: str, where: str, spec: dict) -> dict:
    path = spec.get("path")
    _check_paths(f"{where}.path`", [path] if isinstance(path, str) else path, required=True)
    if "guest_body" not in spec:
        raise ProxyLoginError(f"{where}.guest_body` é obrigatório (corpo do login do guest)")
    fixed = spec.get("fixed_responses") or []
    if not isinstance(fixed, list):
        raise ProxyLoginError(f"{where}.fixed_responses` precisa ser uma lista")
    out = {
        "path": path,
        "admin_file": _check_cred_file(f"{where}.admin_file`",
                                       spec.get("admin_file", f"{name}-login-admin.json")),
        "guest_body": _json_literal(f"{where}.guest_body`", spec["guest_body"]),
        "fixed_responses": [],
    }
    for index, item in enumerate(fixed):
        item_where = f"{where}.fixed_responses[{index}]"
        if not isinstance(item, dict) or set(item) - {"path", "body"} or "body" not in item:
            raise ProxyLoginError(f"{item_where}` precisa ter só `path` e `body`")
        _check_paths(f"{item_where}.path`", [item.get("path")], required=True)
        out["fixed_responses"].append(
            {"path": item["path"], "body": _json_literal(f"{item_where}.body`", item["body"])})
    return out


def _validate_form_body(name: str, where: str, spec: dict, svc: dict) -> dict:
    """Admin-only form login: the file already holds the urlencoded body (`username=..&password=..`)."""
    path = spec.get("path")
    _check_paths(f"{where}.path`", [path] if isinstance(path, str) else path, required=True)
    if svc["exposure"] != "admin":
        raise ProxyLoginError(
            f"{where}` form_body só vale com exposure admin: não há credencial de guest, e quem "
            "não é admin recebe 403 no login")
    return {
        "path": path,
        "admin_file": _check_cred_file(f"{where}.admin_file`",
                                       spec.get("admin_file", f"{name}-login-admin.form")),
    }


def _validate_basic(name: str, where: str, spec: dict, svc: dict) -> dict:
    guest = spec.get("guest_file")
    out = {
        "admin_file": _check_cred_file(f"{where}.admin_file`", spec.get("admin_file", f"{name}-basic")),
        "guest_file": _check_cred_file(f"{where}.guest_file`", guest) if guest is not None else None,
    }
    if svc["exposure"] != "admin" and not out["guest_file"]:
        raise ProxyLoginError(
            f"{where}` basic sem `guest_file` só vale com exposure admin: o guest receberia a "
            "credencial do admin")
    if svc["bypass_paths"] and not out["guest_file"]:
        raise ProxyLoginError(
            f"{where}` basic com bypass_paths exige `guest_file`: o caminho aberto recebe a "
            "credencial do guest, nunca a do admin")
    if any(h.lower() == "authorization" for h in svc["header_up"]):
        raise ProxyLoginError(f"{where}` basic já define Authorization; tire-o de `header_up`")
    return out


def validate(name: str, svc: dict) -> dict | None:
    """Normalized `proxy_login` of an already validated service (login, paths, header_up)."""
    if "remote_user_map" in svc:
        # It only fed a third-party plugin in the app (sec-206 forbids it); silently ignoring it
        # would drop the login the catalog meant.
        raise ProxyLoginError(f"{name}: `remote_user_map` não existe mais; use `proxy_login`")
    spec = svc.get("proxy_login")
    if spec is None:
        return None
    where = f"{name}: `proxy_login"
    if not isinstance(spec, dict):
        raise ProxyLoginError(f"{where}` precisa ser um mapa")
    kind = spec.get("type")
    if kind not in PROXY_LOGIN_TYPES:
        raise ProxyLoginError(f"{where}.type` precisa ser {'|'.join(PROXY_LOGIN_TYPES)}")
    allowed = {"type", "admin_group", "admin_only_paths", "admin_file"} | {
        "json_body": {"path", "guest_body", "fixed_responses"},
        "form_body": {"path"},
        "basic": {"guest_file"},
    }[kind]
    unknown = set(spec) - allowed
    if unknown:
        raise ProxyLoginError(f"{where}` ({kind}) tem chave desconhecida: {', '.join(sorted(unknown))}")
    if svc["login"] != "authelia":
        raise ProxyLoginError(f"{where}` só faz sentido com login authelia (forward_auth)")
    admin_group = spec.get("admin_group", "admins")
    if not isinstance(admin_group, str) or not GROUP_RE.match(admin_group):
        raise ProxyLoginError(f"{where}.admin_group` inválido")
    out = {
        "type": kind,
        "admin_group": admin_group,
        "admin_only_paths": _check_paths(f"{where}.admin_only_paths`", spec.get("admin_only_paths")),
    }
    if kind == "json_body":
        out.update(_validate_json_body(name, where, spec))
        claimed = [out["path"]] + [item["path"] for item in out["fixed_responses"]]
    elif kind == "form_body":
        out.update(_validate_form_body(name, where, spec, svc))
        claimed = [out["path"]]
    else:
        out.update(_validate_basic(name, where, spec, svc))
        claimed = []
    open_paths = set(svc["public_paths"]) | set(svc["bypass_paths"])
    overlap = sorted(open_paths.intersection(claimed + out["admin_only_paths"]))
    if overlap:
        raise ProxyLoginError(
            f"{where}` não pode reusar caminho aberto (public_paths/bypass_paths): {overlap[0]}")
    return out


# ---------------------------------------------------------------- Caddyfile


def header_value(value: str) -> str:
    """Absolute path becomes a file placeholder; a placeholder stays as is."""
    return value if value.startswith("{") else "{file." + value + "}"


def _cred(file_name: str) -> str:
    """Placeholder read at request time (trailing newline dropped; missing file is empty)."""
    return "{file." + CREDS_DIR + "/" + file_name + "}"


def _group_regexp(group: str) -> str:
    """Whole item of the comma list in Remote-Groups: `admins` matches, `notadmins` does not."""
    return f"`^(.*,)?\\s*{group}\\s*(,.*)?$`"


def proxy(svc: dict, target: str, depth: int, headers: list[tuple[str, str]] = ()) -> list[str]:
    """reverse_proxy to the app, with the service's `header_up` plus `headers` (in order)."""
    pad = "\t" * depth
    lines = [f"header_up {h} {header_value(v)}" for h, v in svc["header_up"].items()]
    lines += [f"header_up {h} {v}".rstrip() for h, v in headers]
    if not lines:
        return [f"{pad}reverse_proxy {target}"]
    return [f"{pad}reverse_proxy {target} {{", *(f"{pad}\t{line}" for line in lines), f"{pad}}}"]


def _handle(pad: str, matcher: str, body: list[str]) -> list[str]:
    return [f"{pad}handle {matcher} {{" if matcher else f"{pad}handle {{", *body, f"{pad}}}"]


def bypass_handle(svc: dict, target: str, ident: str) -> list[str]:
    """Handle of `bypass_paths` (no Authelia): no client Remote-*, and a `basic` app gets the guest
    credential (validated: bypass with basic needs `guest_file`)."""
    headers = [(f"-{h}", "") for h in REMOTE_HEADERS] if svc["login"] == "authelia" else []
    login = svc["proxy_login"]
    if login and login["type"] == "basic":
        headers.append(("Authorization", _cred(login["guest_file"])))
    return _handle("\t", f"{ident}_bypass", proxy(svc, target, 2, headers))


def _proxy_login_lines(svc: dict, target: str, ident: str, depth: int) -> list[str]:
    """After forward_auth: admin-only paths, then the credential of the role."""
    login = svc["proxy_login"]
    inner = "\t" * depth
    is_admin = f"header_regexp Remote-Groups {_group_regexp(login['admin_group'])}"
    out: list[str] = []
    if login["admin_only_paths"]:
        out += [f"{inner}{ident}_admin_only {{",
                f"{inner}\tpath {' '.join(login['admin_only_paths'])}",
                f"{inner}\tnot {is_admin}",
                f"{inner}}}"]
        out += _handle(inner, f"{ident}_admin_only", [f"{inner}\trespond 403"])
    if login["type"] == "json_body":
        for role, body in (("admin", _cred(login["admin_file"])), ("guest", f"`{login['guest_body']}`")):
            name = f"{ident}_login_{role}"
            out += [f"{inner}{name} {{", f"{inner}\tmethod POST", f"{inner}\tpath {login['path']}"]
            if role == "admin":
                out.append(f"{inner}\t{is_admin}")
            out.append(f"{inner}}}")
            out += _handle(inner, name, [f"{inner}\trequest_body {{", f"{inner}\t\tset {body}",
                                         f"{inner}\t}}", *proxy(svc, target, depth + 1)])
        out += proxy(svc, target, depth)
    elif login["type"] == "form_body":
        # Two complementary matchers (one request_body without a matcher would override the other):
        # the admin's POST gets the form from the file, anyone else's POST gets 403, never the
        # admin's credential. The password only goes from Caddy to the app; the browser keeps the
        # session cookie the app answers with.
        for role, test in (("admin", is_admin), ("denied", f"not {is_admin}")):
            out += [f"{inner}{ident}_login_{role} {{", f"{inner}\tmethod POST",
                    f"{inner}\tpath {login['path']}", f"{inner}\t{test}", f"{inner}}}"]
        out += _handle(inner, f"{ident}_login_admin", [
            f"{inner}\trequest_header Content-Type application/x-www-form-urlencoded",
            f"{inner}\trequest_body {{", f"{inner}\t\tset {_cred(login['admin_file'])}", f"{inner}\t}}",
            *proxy(svc, target, depth + 1)])
        out += _handle(inner, f"{ident}_login_denied", [f"{inner}\trespond 403"])
        out += proxy(svc, target, depth)
    elif login["guest_file"]:
        out.append(f"{inner}{ident}_admin {is_admin}")
        out += _handle(inner, f"{ident}_admin",
                       proxy(svc, target, depth + 1, [("Authorization", _cred(login["admin_file"]))]))
        out += _handle(inner, "",
                       proxy(svc, target, depth + 1, [("Authorization", _cred(login["guest_file"]))]))
    else:
        out += proxy(svc, target, depth, [("Authorization", _cred(login["admin_file"]))])
    return out


def authelia_route(svc: dict, target: str, authelia: str, ident: str, depth: int) -> list[str]:
    """Ordered `route` (a `handle` would sort request_header after forward_auth): antispoof,
    fixed answers and public paths, forward_auth, then the proxy login."""
    pad = "\t" * depth
    inner = "\t" * (depth + 1)
    login = svc["proxy_login"]
    out = [f"{pad}route {{"]
    out += [f"{inner}request_header -{header}" for header in REMOTE_HEADERS]
    if svc["basic_challenge"]:
        # Explicit challenge: Authelia only challenges a client that already sends Authorization;
        # Thunderbird only sends credentials after a 401 with WWW-Authenticate.
        out.append(f'{inner}header WWW-Authenticate `Basic realm="authelia"`')
    for index, item in enumerate((login or {}).get("fixed_responses", [])):
        name = f"{ident}_fixed{index}"
        out.append(f"{inner}{name} path {item['path']}")
        out += _handle(inner, name, [f"{inner}\theader Content-Type application/json",
                                     f"{inner}\trespond `{item['body']}` 200"])
    if svc["public_paths"]:
        out.append(f"{inner}{ident}_public path {' '.join(svc['public_paths'])}")
        out += _handle(inner, f"{ident}_public", proxy(svc, target, depth + 2, [("-Authorization", "")]))
    strip = list(svc["auth_strip_headers"])
    if login and login["type"] == "basic" and "Authorization" not in strip:
        # The client's Authorization is a credential neither for Authelia nor for the app.
        strip.append("Authorization")
    out += [f"{inner}forward_auth {authelia} {{",
            f"{inner}\turi /api/authz/forward-auth",
            f"{inner}\tcopy_headers {AUTHELIA_COPY_HEADERS}"]
    # Only towards Authelia: the reverse_proxy to the app still carries these headers.
    out += [f"{inner}\theader_up -{header}" for header in strip]
    out.append(f"{inner}}}")
    out += _proxy_login_lines(svc, target, ident, depth + 1) if login else proxy(svc, target, depth + 1)
    out.append(f"{pad}}}")
    return out
