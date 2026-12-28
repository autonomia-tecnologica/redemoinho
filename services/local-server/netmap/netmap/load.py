"""Leitura e validação das três fontes: catálogo do desktop, pessoas e VPS.

O build é o ponto em que os YAMLs divergem: aqui cada nó, tag e serviço é conferido
contra os outros arquivos antes de qualquer HTML ser gerado. Também não há import de
`ansible/`: os caminhos entram por parâmetro.
"""

from __future__ import annotations

import ipaddress
import re
from pathlib import Path

import yaml

from .model import (
    ROLE_ORDER,
    SOURCE_CATALOG,
    SOURCE_VPS_API,
    SOURCE_VPS_APP,
    MapError,
    NetworkMap,
    Node,
    Service,
)

NAME_RE = re.compile(r"^[a-z0-9-]+$")
EXPOSURES = ("admin", "guest", "local", "internal")
LOGINS = ("authelia", "oidc", "app", "none")
DEFAULT_LOGIN = "authelia"
GROUPS = ("admins", "guest")
GATES = ("admin",)


def _read_yaml(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise MapError(f"não consegui ler {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise MapError(f"{path}: o YAML precisa ser um mapa na raiz")
    return data


def _check_name(where: str, kind: str, value, seen: set[str]) -> str:
    if not isinstance(value, str) or not NAME_RE.match(value):
        raise MapError(f"{where}: {kind} inválido: {value!r}")
    if value in seen:
        raise MapError(f"{where}: {kind} repetido: {value}")
    seen.add(value)
    return value


def _check_ipv4(where: str, value) -> str:
    try:
        return str(ipaddress.IPv4Address(value))
    except (ValueError, TypeError) as exc:
        raise MapError(f"{where}: precisa ser um IPv4 da tailnet: {value!r}") from exc


def _check_text(where: str, data: dict, key: str, *, required: bool = False) -> str:
    value = data.get(key)
    if value is None:
        if required:
            raise MapError(f"{where}: falta `{key}`")
        return ""
    if not isinstance(value, str) or not value.strip():
        raise MapError(f"{where}: `{key}` precisa ser texto não vazio")
    return value.strip()


def _split_upstream(where: str, value) -> tuple[str, int]:
    host, sep, port = str(value).rpartition(":")
    if not sep or not host or not port.isdigit():
        raise MapError(f"{where}: precisa ser host:porta: {value!r}")
    return _check_ipv4(where, host), int(port)


def _parse_catalog(catalog: dict) -> dict:
    where = "services.yaml"
    for key in ("domain", "trusted_device_tailnet_ip", "trusted_device_pc", "authelia", "services"):
        if key not in catalog:
            raise MapError(f"{where}: falta a chave `{key}`")

    domain = catalog["domain"]
    if not isinstance(domain, str) or not domain.strip():
        raise MapError(f"{where}: `domain` precisa ser texto não vazio")
    desktop_ip = _check_ipv4(f"{where}: `trusted_device_tailnet_ip`", catalog["trusted_device_tailnet_ip"])
    trusted_device_pc = _check_name(where, "`trusted_device_pc`", catalog["trusted_device_pc"], set())

    raw_nodes = catalog.get("nodes") or {trusted_device_pc: desktop_ip}
    if not isinstance(raw_nodes, dict) or not raw_nodes:
        raise MapError(f"{where}: `nodes` precisa ser um mapa nome -> IP")
    nodes: dict[str, str] = {}
    for raw_name, raw_ip in raw_nodes.items():
        name = _check_name(f"{where}: nodes", "nó", raw_name, set())
        nodes[name] = _check_ipv4(f"{where}: nodes.{name}", raw_ip)
    if nodes.get(trusted_device_pc) != desktop_ip:
        raise MapError(f"{where}: `nodes.{trusted_device_pc}` precisa ser igual a `trusted_device_tailnet_ip`")

    authelia = catalog["authelia"]
    if not isinstance(authelia, dict) or "upstream" not in authelia:
        raise MapError(f"{where}: `authelia.upstream` é obrigatório")
    authelia_host, authelia_port = _split_upstream(
        f"{where}: `authelia.upstream`", authelia["upstream"]
    )

    raw_services = catalog["services"]
    if not isinstance(raw_services, list) or not raw_services:
        raise MapError(f"{where}: `services` precisa ser uma lista não vazia")

    names: set[str] = set()
    hosts: set[str] = set()
    ports: set[int] = set()
    services: list[Service] = []
    for raw in raw_services:
        if not isinstance(raw, dict):
            raise MapError(f"{where}: cada item de `services` precisa ser um mapa")
        name = _check_name(where, "`name`", raw.get("name"), names)

        port = raw.get("port")
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise MapError(f"{where}: {name}: `port` precisa ser inteiro de 1 a 65535")
        if port in ports:
            raise MapError(f"{where}: {name}: porta {port} já usada por outro serviço")
        ports.add(port)

        node = raw.get("node", trusted_device_pc)
        if not isinstance(node, str) or node not in nodes:
            raise MapError(
                f"{where}: {name}: `node` precisa ser um de nodes ({', '.join(nodes)})"
            )

        exposure = raw.get("exposure")
        if exposure not in EXPOSURES:
            raise MapError(f"{where}: {name}: `exposure` precisa ser {'|'.join(EXPOSURES)}")

        label = _check_text(where, raw, "label") or name
        description = _check_text(where, raw, "description")
        note = _check_text(where, raw, "note")
        host = None
        login = None
        gate = None
        if exposure in ("local", "internal"):
            if "login" in raw or "host" in raw:
                raise MapError(
                    f"{where}: {name}: exposure {exposure} não tem `host` nem `login`"
                )
        else:
            host = _check_name(f"{where}: {name}", "`host`", raw.get("host"), hosts)
            login = raw.get("login", DEFAULT_LOGIN)
            if login not in LOGINS:
                raise MapError(f"{where}: {name}: `login` precisa ser {'|'.join(LOGINS)}")
            if exposure == "guest" and login not in ("app", "none", "authelia"):
                raise MapError(f"{where}: {name}: exposure guest exige login app, none ou authelia")
            if login != DEFAULT_LOGIN and not note:
                raise MapError(
                    f"{where}: {name}: `login: {login}` é exceção ao padrão "
                    f"{DEFAULT_LOGIN} e exige `note` com o motivo"
                )
            raw_gate = raw.get("gate", "admin" if exposure == "admin" else None)
            if raw_gate not in (None, *GATES):
                raise MapError(f"{where}: {name}: `gate` precisa ser admin ou ausente")
            gate = raw_gate

        services.append(
            Service(
                name=name,
                label=label,
                description=description,
                note=note,
                port=port,
                node=node,
                source=SOURCE_CATALOG,
                host=host,
                exposure=exposure,
                login=login,
                gate=gate,
            )
        )

    return {
        "where": where,
        "domain": domain.strip(),
        "trusted_device_pc": trusted_device_pc,
        "nodes": nodes,
        "authelia": (authelia_host, authelia_port),
        "services": services,
        "hosts": hosts,
        "names": names,
    }


def _parse_people(people: dict) -> dict:
    where = "people.yaml"
    raw_tags = people.get("tags") or {}
    if not isinstance(raw_tags, dict):
        raise MapError(f"{where}: `tags` precisa ser um mapa tag -> grupos")
    tags: dict[str, tuple[str, ...]] = {}
    for tag, groups in raw_tags.items():
        if not isinstance(tag, str) or not tag.startswith("tag:"):
            raise MapError(f"{where}: tag inválida: {tag!r}")
        if not isinstance(groups, list) or any(group not in GROUPS for group in groups):
            raise MapError(f"{where}: {tag}: `groups` precisa ser subconjunto de {GROUPS}")
        tags[tag] = tuple(groups)

    raw_node_tags = people.get("node_tags") or {}
    if not isinstance(raw_node_tags, dict):
        raise MapError(f"{where}: `node_tags` precisa ser um mapa nó -> tag")
    node_tags: dict[str, str] = {}
    for node, tag in raw_node_tags.items():
        if not isinstance(node, str) or not isinstance(tag, str):
            raise MapError(f"{where}: `node_tags` precisa mapear nome -> tag")
        node_tags[node] = tag

    raw_people = people.get("people") or []
    if not isinstance(raw_people, list):
        raise MapError(f"{where}: `people` precisa ser uma lista")
    names: set[str] = set()
    for person in raw_people:
        if not isinstance(person, dict):
            raise MapError(f"{where}: cada item de `people` precisa ser um mapa")
        _check_name(where, "pessoa", person.get("name"), names)
        groups = person.get("groups") or []
        if not isinstance(groups, list) or any(group not in GROUPS for group in groups):
            raise MapError(f"{where}: {person['name']}: `groups` inválido {groups!r}")

    return {"where": where, "tags": tags, "node_tags": node_tags}


def _parse_vps(vps: dict) -> dict:
    where = "vps.yaml"
    if "border_server_tailnet_ip" not in vps:
        raise MapError(f"{where}: falta `border_server_tailnet_ip`")
    vps_ip = _check_ipv4(f"{where}: `border_server_tailnet_ip`", vps["border_server_tailnet_ip"])

    raw_apps = vps.get("apps") or []
    if not isinstance(raw_apps, list):
        raise MapError(f"{where}: `apps` precisa ser uma lista")
    names: set[str] = set()
    hosts: set[str] = set()
    ports: set[int] = set()
    apps: list[dict] = []
    for raw in raw_apps:
        if not isinstance(raw, dict):
            raise MapError(f"{where}: cada item de `apps` precisa ser um mapa")
        name = _check_name(where, "app", raw.get("name"), names)
        host = _check_name(f"{where}: {name}", "`host`", raw.get("host"), hosts)
        port = raw.get("port")
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise MapError(f"{where}: {name}: `port` precisa ser inteiro de 1 a 65535")
        if port in ports:
            raise MapError(f"{where}: {name}: porta {port} já usada por outro app da VPS")
        ports.add(port)
        apps.append({"name": name, "host": host, "port": port})

    api = None
    raw_api = vps.get("api")
    if raw_api is not None:
        if not isinstance(raw_api, dict):
            raise MapError(f"{where}: `api` precisa ser um mapa")
        host = _check_name(f"{where}: Redemoinho", "`host`", raw_api.get("host"), hosts)
        port = raw_api.get("port")
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise MapError(f"{where}: Redemoinho: `port` precisa ser inteiro de 1 a 65535")
        if raw_api.get("bind") != vps_ip:
            raise MapError(f"{where}: Redemoinho: `bind` precisa ser o `border_server_tailnet_ip` ({vps_ip})")
        if "api" in names:
            raise MapError(f"{where}: Redemoinho: `api` já é nome de um app da VPS")
        api = {"host": host, "port": port, "bind": vps_ip}

    return {
        "where": where,
        "ip": vps_ip,
        "apps": apps,
        "api": api,
        "hosts": hosts,
        "names": names,
    }


def _cross_check(catalog: dict, people: dict, vps: dict) -> None:
    """O que só aparece quando as três fontes são comparadas."""
    authelia_host, _ = catalog["authelia"]
    if authelia_host != vps["ip"]:
        raise MapError(
            "services.yaml: `authelia.upstream` precisa apontar para o "
            f"`border_server_tailnet_ip` ({vps['ip']}); veio {authelia_host}"
        )

    nodes = catalog["nodes"]
    node_tags = people["node_tags"]
    tags = people["tags"]
    if (vps["apps"] or vps["api"]) and "gateway" in nodes:
        raise MapError("services.yaml: `gateway` é reservado para o nó da VPS neste mapa")
    routed_nodes = {
        service.node for service in catalog["services"] if service.exposure != "local"
    }
    for node in node_tags:
        if node not in nodes:
            raise MapError(f"people.yaml: `node_tags` cita nó ausente no catálogo: {node}")
    for node in sorted(routed_nodes):
        if node not in node_tags:
            raise MapError(f"people.yaml: o nó {node} tem rota e não está em `node_tags`")
    for node, tag in node_tags.items():
        if tag not in tags:
            raise MapError(f"people.yaml: {node} usa a tag {tag}, ausente em `tags`")

    for app in vps["apps"]:
        if app["host"] in catalog["hosts"]:
            raise MapError(f"vps.yaml: o host {app['host']} repete um serviço do catálogo")
        if app["name"] in catalog["names"]:
            raise MapError(f"vps.yaml: o app {app['name']} repete um serviço do catálogo")
    if vps["api"]:
        host = vps["api"]["host"]
        if host in catalog["hosts"]:
            raise MapError(f"vps.yaml: o host {host} repete um serviço do catálogo")


def _build(catalog: dict, people: dict, vps: dict) -> NetworkMap:
    by_node: dict[str, list[Service]] = {name: [] for name in catalog["nodes"]}
    for service in catalog["services"]:
        by_node[service.node].append(service)

    nodes: list[Node] = []
    for name, address in catalog["nodes"].items():
        role = "desktop" if name == catalog["trusted_device_pc"] else ("nas" if name == "nas" else "server")
        tag = people["node_tags"].get(name)
        groups = people["tags"].get(tag, ()) if tag else ()
        nodes.append(
            Node(
                name=name,
                role=role,
                address=address,
                tag=tag,
                groups=tuple(groups),
                services=tuple(sorted(by_node[name], key=lambda item: item.name)),
            )
        )

    vps_services: list[Service] = [
        Service(
            name=app["name"],
            label=app["name"],
            description="App da VPS",
            note="",
            port=app["port"],
            node="gateway",
            source=SOURCE_VPS_APP,
            host=app["host"],
        )
        for app in vps["apps"]
    ]
    if vps["api"]:
        api = vps["api"]
        vps_services.append(
            Service(
                name="api",
                label="Redemoinho",
                description="API do Redemoinho",
                note=f"TLS direto na tailnet, com bind em {api['bind']}.",
                port=api["port"],
                node="gateway",
                source=SOURCE_VPS_API,
                host=api["host"],
                bind=api["bind"],
            )
        )
    if vps_services:
        nodes.append(
            Node(
                name="gateway",
                role="gateway",
                address=vps["ip"],
                tag=None,
                groups=(),
                services=tuple(sorted(vps_services, key=lambda item: item.name)),
            )
        )

    nodes.sort(key=lambda node: (ROLE_ORDER[node.role], node.name))
    return NetworkMap(
        domain=catalog["domain"],
        authelia_host=catalog["authelia"][0],
        authelia_port=catalog["authelia"][1],
        nodes=tuple(nodes),
    )


def load_network(catalog_path: Path, people_path: Path, vps_path: Path) -> NetworkMap:
    """Lê os três YAMLs, valida e devolve a topologia pronta para renderizar."""
    catalog = _parse_catalog(_read_yaml(Path(catalog_path)))
    people = _parse_people(_read_yaml(Path(people_path)))
    vps = _parse_vps(_read_yaml(Path(vps_path)))
    _cross_check(catalog, people, vps)
    return _build(catalog, people, vps)
