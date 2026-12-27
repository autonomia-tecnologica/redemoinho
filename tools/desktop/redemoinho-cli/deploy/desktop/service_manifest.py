"""Compile `service.yaml` (one per service folder) into the generated deploy artifacts.

arch-329: a service is a folder; the catalog entry, and later the stack, Caddy, Authelia and
firewall pieces, are generated from its `service.yaml` and never edited by hand per service.
This module only reads: it discovers manifests, validates them and returns plain dicts. It imports
nothing from the CLI because the render runs on the NAS from the published artifact: the caller passes
`loads` (the render passes PyYAML, the CLI its own minimal reader). service.yaml stays in the subset
both read, and a test keeps them in agreement.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable


NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,30}$")
EXPOSURES = ("admin", "guest", "local", "internal")
LOGINS = ("authelia", "oidc", "app", "none")
ACCOUNTS = ("per_person", "role", "single", "auto", "none")
ADAPTER_MODES = ("live", "prestart")
INJECT_TYPES = ("json_body", "basic", "form_body")

# Route keys that pass through to the catalog entry with the same name.
ROUTE_KEYS = (
    "host", "label", "description", "port", "exposure", "login", "gate", "bypass_paths",
    "public_paths", "header_up", "basic_challenge", "auth_strip_headers", "note", "name",
)
TOP_KEYS = {"version", "service", "stack", "node", "description", "note", "routes", "uid",
            "data_dirs", "backup", "identity", "direct", "access"}
IDENTITY_KEYS = {"accounts", "roles", "oidc", "adapter"}


class ServiceError(ValueError):
    """A service.yaml is invalid or two of them collide."""


def discover(root: Path) -> list[Path]:
    """Every `services/<node>/<stack>/service.yaml` under `root` (core or extension), sorted."""
    return sorted((root / "services").glob("*/*/service.yaml")) if (root / "services").is_dir() else []


def _default_loads(text: str):
    import yaml

    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ValueError(str(error)) from error


def load(path: Path, loads: Callable[[str], object] | None = None) -> dict:
    """Read and validate one manifest; the folder name is the stack unless `stack` says otherwise."""
    try:
        data = (loads or _default_loads)(path.read_text(encoding="utf-8")) or {}
    except (ValueError, OSError, UnicodeDecodeError) as error:
        raise ServiceError(f"{path}: não consegui ler: {error}") from error
    where = str(path)
    if not isinstance(data, dict):
        raise ServiceError(f"{where}: o documento precisa ser um mapa")
    unknown = set(data) - TOP_KEYS
    if unknown:
        raise ServiceError(f"{where}: chaves desconhecidas {sorted(unknown)}")
    name = data.get("service")
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise ServiceError(f"{where}: `service` precisa casar {NAME_RE.pattern}")
    if data.get("stack", path.parent.name) != path.parent.name:
        raise ServiceError(f"{where}: `stack` precisa ser o nome da pasta ({path.parent.name})")
    routes = data.get("routes")
    if not isinstance(routes, list) or not routes:
        raise ServiceError(f"{where}: `routes` precisa ser uma lista não vazia")
    for route in routes:
        _check_route(route, where)
    _check_identity(data.get("identity"), where)
    return data


def _check_route(route, where: str) -> None:
    if not isinstance(route, dict):
        raise ServiceError(f"{where}: cada rota precisa ser um mapa")
    unknown = set(route) - set(ROUTE_KEYS) - {"inject"}
    if unknown:
        raise ServiceError(f"{where}: chaves de rota desconhecidas {sorted(unknown)}")
    if route.get("exposure") not in EXPOSURES:
        raise ServiceError(f"{where}: `exposure` precisa ser um de {EXPOSURES}")
    if "login" in route and route["login"] not in LOGINS:
        raise ServiceError(f"{where}: `login` precisa ser um de {LOGINS}")
    if not isinstance(route.get("port"), int):
        raise ServiceError(f"{where}: `port` precisa ser inteiro")
    inject = route.get("inject")
    if inject is not None and (not isinstance(inject, dict) or inject.get("type") not in INJECT_TYPES):
        raise ServiceError(f"{where}: `inject.type` precisa ser um de {INJECT_TYPES}")


def _check_identity(identity, where: str) -> None:
    if identity is None:
        return
    if not isinstance(identity, dict) or set(identity) - IDENTITY_KEYS:
        raise ServiceError(f"{where}: `identity` com chave desconhecida")
    if identity.get("accounts") not in ACCOUNTS:
        raise ServiceError(f"{where}: `identity.accounts` precisa ser um de {ACCOUNTS}")
    mode = (identity.get("adapter") or {}).get("mode")
    if mode is not None and mode not in ADAPTER_MODES:
        raise ServiceError(f"{where}: `identity.adapter.mode` precisa ser um de {ADAPTER_MODES}")


def catalog_entries(spec: dict, path: Path, checkout: Path) -> list[dict]:
    """The catalog entries (one per route) the hand-written `services.yaml` would hold."""
    compose = path.parent / "compose.yaml"
    entries = []
    for route in spec["routes"]:
        entry = {"name": route.get("name", spec["service"]),
                 "compose": compose.relative_to(checkout).as_posix(),
                 "node": spec.get("node", "nas")}
        for key in ("description", "note"):
            if key in spec:
                entry[key] = spec[key]
        for key in ROUTE_KEYS:
            if key in route and key != "name":
                entry[key] = route[key]
        if "inject" in route:
            entry["proxy_login"] = route["inject"]
        entries.append(entry)
    return entries


def compile_all(root: Path, checkout: Path, loads: Callable[[str], object] | None = None) -> list[dict]:
    """All catalog entries of the manifests under `root`; a repeated name or host is an error."""
    entries, seen = [], {}
    for path in discover(root):
        spec = load(path, loads)
        for entry in catalog_entries(spec, path, checkout):
            for field in ("name", "host", "port"):
                value = entry.get(field)
                if value is None:
                    continue
                if (field, value) in seen:
                    raise ServiceError(f"{path}: {field} {value!r} já usado em {seen[(field, value)]}")
                seen[(field, value)] = str(path)
            entries.append(entry)
    return entries


def core_services(catalog_path: Path, loads: Callable[[str], object] | None = None) -> list[dict]:
    """Entries compiled from the repo that owns `catalog_path` (ansible/files/trusted-device/services.yaml).

    A catalog outside a checkout (a test fixture, a temp copy) has no service folders and yields [].
    """
    parents = catalog_path.resolve().parents
    root = parents[3] if len(parents) > 3 else None
    if root is None or catalog_path.resolve().parts[-4:] != ("ansible", "files", "trusted-device", "services.yaml"):
        return []
    return compile_all(root, root, loads)
