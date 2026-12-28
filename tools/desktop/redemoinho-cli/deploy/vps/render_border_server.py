#!/usr/bin/env python3
"""Gera os artefatos da tailnet a partir do catálogo do desktop e de people.yaml / vps.yaml.

Uso:
    render_border_server.py OUT_DIR [--desktop-catalog CAMINHO] [--extra-catalog CAMINHO] [--people CAMINHO]
                      [--vps CAMINHO] [--domain DOMINIO] [--date AAAA-MM-DD]

Entradas (donos diferentes, um sentido só):
    ansible/files/trusted-device/services.yaml  serviços do desktop. Este script só LÊ (nunca escreve nele).
    --enabled NOME (repete)              serviço ligado (padrão: REDEMOINHO_SERVICES_ENABLED); só os
                                          ligados viram rota, grant e app do portal
    --extra-catalog (repete)             catálogo extra (ex.: extras/media/services.yaml): só a lista
                                         `services` é mesclada; domínio, nós e Authelia são do núcleo.
    ansible/files/border-server/people.yaml     pessoas, grupos e tags (esta pasta).
    ansible/files/border-server/vps.yaml        IP da VPS na tailnet e os APKs da suíte (esta pasta).

OUT_DIR recebe: grants.hujson, policy.hujson, config.yaml e extra-records.json (Headscale, deploy da
VPS) e apps.json (página apps., que mora no NAS: o deploy do NAS usa só esta saída, arch-328).
policy.hujson é JSON estrito (sem comentário). O Caddyfile de cada nó e o gate de IP de admin
(admin-ips.caddy) não saem daqui: são de deploy/desktop/.

Só biblioteca padrão e PyYAML.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import ipaddress
import json
import os
import re
import sys
from pathlib import Path

import yaml

SCRIPT_DIR = Path(__file__).resolve().parent            # .../deploy/vps
DEPLOY_DIR = SCRIPT_DIR.parent                         # .../deploy
REPO_DIR = SCRIPT_DIR.parents[4]                       # raiz do checkout
ANSIBLE_DIR = REPO_DIR / "ansible"
VPS_DIR = ANSIBLE_DIR / "files" / "border-server"
DESKTOP_DIR = ANSIBLE_DIR / "files" / "trusted-device"
DEFAULT_DESKTOP_CATALOG = DESKTOP_DIR / "services.yaml"
DEFAULT_PEOPLE = VPS_DIR / "people.yaml"
DEFAULT_VPS = VPS_DIR / "vps.yaml"


def _load_desktop_render():
    """Carrega o validador do catálogo do desktop. Dependência de leitura: o desktop não importa isto."""
    path = DEPLOY_DIR / "desktop" / "render.py"
    spec = importlib.util.spec_from_file_location("desktop_render", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


desktop = _load_desktop_render()
CatalogError = desktop.CatalogError

GROUPS = ("admins", "guest")
NAME_RE = re.compile(r"^[a-z0-9-]+$")
# Política: 443 nas rotas do desktop (tag:homedesktop) e do NAS (tag:homenas) e na VPS, para guest;
# admins tudo. A porta do Authelia (do `authelia.upstream`) só no NAS, para o repasse da VPS.
DESKTOP_HTTPS = "tcp:443"
NAS_HTTPS = "tcp:443"
VPS_HTTPS = "tcp:443"
BORDER_SERVER_SSH = "tcp:22"
# Syncthing: só o desktop disca para o NAS, na porta 22000 da tailnet (192.0.2.5).
NAS_SYNC = "tcp:22000"
# Beszel: o hub do NAS (tag:homenas) alcança o agente do desktop (tag:homedesktop) e o da VPS
# (tag:proxy) na porta 45876 da tailnet. Nenhum outro nó alcança essa porta.
BESZEL_AGENT = "tcp:45876"


# ---------------------------------------------------------------- carga e validação


def _load_yaml(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise CatalogError(f"não consegui ler {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise CatalogError(f"{path.name} precisa ser um mapa YAML na raiz")
    return data


def _load_vps(path: Path) -> dict:
    data = _load_yaml(path)
    if "border_server_tailnet_ip" not in data:
        raise CatalogError("vps.yaml: falta `border_server_tailnet_ip`")
    try:
        ipaddress.IPv4Address(data["border_server_tailnet_ip"])
    except (ValueError, TypeError) as exc:
        raise CatalogError(f"`border_server_tailnet_ip` precisa ser um IPv4 da tailnet: {data['border_server_tailnet_ip']!r}") from exc
    if data.get("apps"):
        raise CatalogError("vps.yaml: `apps` saiu (arch-328); a página apps. é o serviço `apps` do catálogo, no NAS")
    suite_apps = data.get("suite_apps")
    if suite_apps is None:
        suite_apps = []
    if not isinstance(suite_apps, list):
        raise CatalogError("vps.yaml: `suite_apps` precisa ser uma lista")
    seen: set[str] = set()
    for app in suite_apps:
        if not isinstance(app, dict):
            raise CatalogError("cada item de `suite_apps` precisa ser um mapa")
        desktop._check_name("suite_app `name`", app.get("name"), seen)
        groups = app.get("groups", ["admins"])
        if not isinstance(groups, list) or not groups or any(g not in GROUPS for g in groups):
            raise CatalogError(
                f"suite_app {app['name']}: `groups` inválidos {groups!r}; use um subconjunto de {GROUPS}"
            )
        desktop._check_text(f"suite_app {app['name']}", app, "label")
        desktop._check_text(f"suite_app {app['name']}", app, "description")
        app["groups"] = groups
    data["suite_apps"] = suite_apps
    return data


def _load_people(path: Path) -> dict:
    data = _load_yaml(path)
    people = data.get("people") or []
    if not isinstance(people, list):
        raise CatalogError("`people` precisa ser uma lista")
    seen: set[str] = set()
    for person in people:
        if not isinstance(person, dict) or not isinstance(person.get("name"), str):
            raise CatalogError("cada pessoa precisa de `name`")
        if person["name"] in seen:
            raise CatalogError(f"pessoa repetida: {person['name']}")
        seen.add(person["name"])
        bad = [g for g in (person.get("groups") or []) if g not in GROUPS]
        if bad:
            raise CatalogError(f"{person['name']}: grupo inválido {bad}; use {GROUPS}")
    tags = data.get("tags") or {}
    if not isinstance(tags, dict):
        raise CatalogError("`tags` precisa ser um mapa tag -> grupos")
    for tag, groups in tags.items():
        if not isinstance(tag, str) or not tag.startswith("tag:"):
            raise CatalogError(f"tag inválida em `tags`: {tag!r} (use tag:nome)")
        if not isinstance(groups, list) or not groups or any(g not in GROUPS for g in groups):
            raise CatalogError(f"{tag}: grupos inválidos {groups!r}; use {GROUPS}")
    node_tags = data.get("node_tags") or {}
    if not isinstance(node_tags, dict):
        raise CatalogError("`node_tags` precisa ser um mapa nó -> tag")
    for node, tag in node_tags.items():
        if not isinstance(tag, str) or tag not in tags:
            raise CatalogError(f"node_tags.{node}: tag {tag!r} não está em `tags`")
    return {"people": people, "tags": tags, "node_tags": node_tags}


def _effective_vps_ip(vps: dict) -> str:
    """IP da VPS: o `BORDER_SERVER_TAILNET_IP` do conf quando vier no ambiente, senão o de vps.yaml."""
    raw = os.environ.get("BORDER_SERVER_TAILNET_IP", "").strip()
    if not raw:
        return str(vps["border_server_tailnet_ip"])
    try:
        ipaddress.IPv4Address(raw)
    except ValueError as exc:
        raise CatalogError(f"variável BORDER_SERVER_TAILNET_IP precisa conter um IPv4 válido: {raw!r}") from exc
    return raw


def load_catalog(desktop_path: Path, people_path: Path, vps_path: Path,
                 extra_catalogs: list[Path] | None = None,
                 enabled: list[str] | None = None) -> dict:
    """Catálogo unido para o render da VPS. Levanta CatalogError com a primeira falha.

    Serviços vêm do desktop (validados pelo próprio validador de lá), com a lista `services` dos
    catálogos extras mesclada quando informada; `enabled` (ou REDEMOINHO_SERVICES_ENABLED) é a lista
    de serviços ligados e filtra o que vira rota, grant e app do portal (serviço desligado não
    aparece no `apps.json`). Apps, IP da VPS, pessoas e tags vêm desta pasta. Confere que o
    Authelia (catálogo do desktop) está no IP da VPS.
    """
    cat = desktop.load_catalog(desktop_path, extra_catalogs, enabled)
    vps = _load_vps(vps_path)
    people = _load_people(people_path)
    vps_ip = _effective_vps_ip(vps)

    auth_host, _ = desktop.split_upstream(cat["authelia"]["upstream"])
    if auth_host != cat["nodes"].get("nas"):
        raise CatalogError(
            "`authelia.upstream` (desktop) precisa usar o IP do NAS (`nodes.nas` ou o `LOCAL_SERVER_TAILNET_IP` "
            "do conf): o Authelia mora no NAS (arch-328)"
        )

    cat["border_server_tailnet_ip"] = vps_ip
    cat["suite_apps"] = vps["suite_apps"]
    cat["people"] = people["people"]
    cat["tags"] = people["tags"]
    cat["node_tags"] = people["node_tags"]
    for svc in routed(cat):
        if svc["node"] not in cat["node_tags"]:
            raise CatalogError(
                f"{svc['name']}: o nó {svc['node']!r} não tem tag em `node_tags` (people.yaml)"
            )
    return cat


def _environment_json(name: str, default):
    """Lê um valor privado serializado em JSON no ambiente do processo de render."""
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise CatalogError(f"variável {name} precisa conter JSON válido") from exc


def apply_environment(catalog: dict) -> None:
    """Aplica valores privados do ambiente sobre os templates públicos já validados."""
    domain = os.environ.get("VPN_DOMAIN")
    if domain:
        catalog["domain"] = domain

    public_ip = os.environ.get("VPS_PUBLIC_IP")
    if public_ip:
        try:
            ipaddress.IPv4Address(public_ip)
        except ValueError as exc:
            raise CatalogError("variável VPS_PUBLIC_IP precisa conter um IPv4 válido") from exc

    ip_values = {
        "BORDER_SERVER_TAILNET_IP": ("border_server_tailnet_ip", None),
        "TRUSTED_DEVICE_TAILNET_IP": ("trusted_device_tailnet_ip", "desktop"),
        "LOCAL_SERVER_TAILNET_IP": (None, "nas"),
    }
    for env_name, (catalog_key, node) in ip_values.items():
        value = os.environ.get(env_name)
        if value is None:
            continue
        try:
            ipaddress.IPv4Address(value)
        except ValueError as exc:
            raise CatalogError(f"variável {env_name} precisa conter um IPv4 válido") from exc
        if catalog_key:
            catalog[catalog_key] = value
        if node:
            catalog["nodes"][node] = value

    nas_ip = os.environ.get("LOCAL_SERVER_TAILNET_IP")
    if nas_ip:
        catalog["authelia"]["upstream"] = f"{nas_ip}:{_authelia_port(catalog)}"

    for env_name, group in (("VPN_ADMIN_USERS_JSON", "admins"), ("VPN_GUEST_USERS_JSON", "guest")):
        users = _environment_json(env_name, None)
        if users is None:
            continue
        if not isinstance(users, list) or any(not isinstance(user, str) for user in users):
            raise CatalogError(f"variável {env_name} precisa ser uma lista JSON de usuários")
        if group == "admins" and not users:
            raise CatalogError("VPN_ADMIN_USERS_JSON não pode ser uma lista vazia")
        seen: set[str] = set()
        for user in users:
            desktop._check_name(f"usuário em {env_name}", user, seen)
        catalog["people"] = [person for person in catalog["people"] if group not in (person.get("groups") or [])]
        catalog["people"].extend({"name": user, "groups": [group]} for user in users)

    suite_apps = _environment_json("BORDER_SERVER_SUITE_APPS_JSON", None)
    if suite_apps is not None:
        if not isinstance(suite_apps, list):
            raise CatalogError("BORDER_SERVER_SUITE_APPS_JSON precisa conter uma lista JSON")
        seen: set[str] = set()
        for app in suite_apps:
            if not isinstance(app, dict):
                raise CatalogError("cada app em BORDER_SERVER_SUITE_APPS_JSON precisa ser um objeto")
            desktop._check_name("suite_app `name`", app.get("name"), seen)
            groups = app.get("groups", ["admins"])
            if not isinstance(groups, list) or not groups or any(g not in GROUPS for g in groups):
                raise CatalogError(f"suite_app {app['name']}: `groups` inválidos {groups!r}; use {GROUPS}")
            desktop._check_text(f"suite_app {app['name']}", app, "label")
            desktop._check_text(f"suite_app {app['name']}", app, "description")
            app["groups"] = groups
        catalog["suite_apps"] = suite_apps


def routed(catalog: dict) -> list[dict]:
    """Serviços do desktop com rota (o que o Caddy do desktop atende)."""
    return desktop.trusted_device_services(catalog)


def node_tag(catalog: dict, svc: dict) -> str:
    """Tag que o nó do serviço tem na tailnet (`node_tags` de people.yaml)."""
    return catalog["node_tags"][svc["node"]]


def _fqdn(catalog: dict, host: str) -> str:
    return desktop.fqdn(catalog, host)


def _authelia_port(catalog: dict) -> int:
    return desktop.split_upstream(catalog["authelia"]["upstream"])[1]


# ---------------------------------------------------------------- saídas


# Aparelho sem dono na tailnet (console de jogos): só o desktop entra nele (adb e SSH do Termux),
# e ele não é origem de nenhum grant.
CONSOLE_PORTS = ["tcp:5555", "tcp:8022"]


def _groups(catalog: dict) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {f"group:{g}": [] for g in GROUPS}
    for person in catalog["people"]:
        for group in person.get("groups") or []:
            groups[f"group:{group}"].append(f"{person['name']}@")
    return {k: sorted(v) for k, v in sorted(groups.items())}


def _first_person(catalog: dict, group: str) -> str:
    for person in catalog["people"]:
        if group in (person.get("groups") or []):
            return person["name"]
    raise CatalogError(f"o bloco tests precisa de ao menos uma pessoa em {group}")


def _desktop_serves(catalog: dict) -> bool:
    """O desktop ainda atende alguma rota (`node` = desktop no catálogo)? Sem rota, não há grant de guest para ele."""
    return any(s["node"] == catalog["trusted_device_pc"] for s in routed(catalog))


def _service_grants(catalog: dict) -> list[dict]:
    """Grants fora do admin (admin tem tudo, na policy).

    guest: 443 no Caddy do NAS (tag:homenas) e 443 na VPS; 443 no Caddy do desktop (tag:homedesktop)
    só se o desktop ainda servir alguma rota (`_desktop_serves`).
    VPS (tag:proxy): só a porta do Authelia no NAS, o repasse do auth. (sec-208); nada mais no NAS.
    desktop (tag:homedesktop): 443 e SSH (deploy) na VPS; no NAS, 443, SSH, 22000 (Syncthing) e, se o
    desktop ainda servir rota, a porta do Authelia (forward_auth do Caddy dele).
    NAS (tag:homenas): 443 e SSH só para a VPS (backup); o forward_auth dele é local.
    """
    authelia = f"tcp:{_authelia_port(catalog)}"
    guest_desktop = (
        [{"src": ["group:guest"], "dst": ["tag:homedesktop"], "ip": [DESKTOP_HTTPS]}]
        if _desktop_serves(catalog) else []
    )
    desktop_auth = [authelia] if _desktop_serves(catalog) else []
    return [
        *guest_desktop,
        {"src": ["group:guest"], "dst": ["tag:homenas"], "ip": [NAS_HTTPS]},
        {"src": ["group:guest"], "dst": ["tag:proxy"], "ip": [VPS_HTTPS]},
        {"src": ["tag:proxy"], "dst": ["tag:homenas"], "ip": [authelia]},
        {"src": ["tag:homedesktop"], "dst": ["tag:proxy"], "ip": [VPS_HTTPS, BORDER_SERVER_SSH]},
        {"src": ["tag:homenas"], "dst": ["tag:proxy"], "ip": [VPS_HTTPS, BORDER_SERVER_SSH]},
        {"src": ["tag:homedesktop"], "dst": ["tag:homenas"], "ip": [NAS_HTTPS, BORDER_SERVER_SSH, NAS_SYNC, *desktop_auth]},
        {"src": ["tag:homenas"], "dst": ["tag:homedesktop", "tag:proxy"], "ip": [BESZEL_AGENT]},
        {"src": ["tag:homedesktop"], "dst": ["tag:console"], "ip": CONSOLE_PORTS},
    ]


def _ssh_rules() -> list[dict]:
    """SSH by login: an admin's own node enters the NAS only after Authelia, for one hour.

    Tagged sources never match (Headscale does not allow check mode from them).
    """
    return [{"action": "check", "checkPeriod": "1h", "src": ["group:admins"],
             "dst": ["tag:homenas"], "users": ["admin"]}]


def render_grants(catalog: dict) -> str:
    """grants.hujson: fragmento para a policy do Headscale (grupos e grants sem admin)."""
    body = {"groups": _groups(catalog), "grants": _service_grants(catalog)}
    header = (
        "// Gerado por tools/desktop/redemoinho-cli/deploy/vps/render_border_server.py. Fragmento; a policy completa é\n"
        "// policy.hujson (mesmo conteúdo, sem comentário).\n"
    )
    return header + json.dumps(body, indent=2, ensure_ascii=False) + "\n"


def _tests(catalog: dict) -> list[dict]:
    owner = _first_person(catalog, "admins") + "@"
    friend = _first_person(catalog, "guest") + "@"
    proxy_443 = f"tag:proxy:{VPS_HTTPS.split(':')[1]}"
    authelia = f"tag:homenas:{_authelia_port(catalog)}"
    old_authelia = "tag:proxy:9091"
    desktop_443 = f"tag:homedesktop:{DESKTOP_HTTPS.split(':')[1]}"
    nas_443 = f"tag:homenas:{NAS_HTTPS.split(':')[1]}"
    # Porta crua do serviço no nó dele (desktop ou NAS): não é publicada na tailnet; guest não as
    # alcançam. A tag é a do nó que serve o serviço (`node_tags`), não a do desktop.
    raw_ports = [f"{node_tag(catalog, s)}:{s['port']}" for s in routed(catalog)]
    # Agentes do Beszel: só o hub do NAS (tag:homenas) alcança, na porta 45876 de cada nó.
    beszel_desktop = f"tag:homedesktop:{BESZEL_AGENT.split(':')[1]}"
    beszel_proxy = f"tag:proxy:{BESZEL_AGENT.split(':')[1]}"
    return [
        {
            "src": owner,
            "accept": [proxy_443, "tag:proxy:22", "tag:homedesktop:22", desktop_443,
                       "tag:homenas:22", nas_443],
        },
        {
            "src": friend,
            "accept": [proxy_443, *([desktop_443] if _desktop_serves(catalog) else []), nas_443],
            "deny": ["tag:proxy:22", "tag:proxy:80", authelia, old_authelia, "tag:homedesktop:22",
                     "tag:homedesktop:80", "tag:homenas:22", "tag:homenas:80", *raw_ports,
                     beszel_desktop, beszel_proxy, "tag:console:5555", "tag:console:8022"],
        },
        {
            # O repasse do auth.: a VPS alcança no NAS só a porta do Authelia (sec-208).
            "src": "tag:proxy",
            "accept": [authelia],
            "deny": ["tag:homedesktop:22", desktop_443, "tag:homenas:22", nas_443, *raw_ports,
                     beszel_desktop],
        },
        {
            "src": "tag:homedesktop",
            "accept": [proxy_443, "tag:proxy:22", nas_443, "tag:homenas:22",
                       *([authelia] if _desktop_serves(catalog) else []),
                       "tag:console:5555", "tag:console:8022"],
            "deny": ["tag:proxy:80", "tag:homenas:80", beszel_proxy, old_authelia],
        },
        {
            "src": "tag:homenas",
            "accept": [proxy_443, "tag:proxy:22", beszel_desktop, beszel_proxy],
            "deny": ["tag:proxy:80", "tag:homedesktop:22", desktop_443, "tag:homedesktop:80",
                     old_authelia, "tag:console:5555", "tag:console:8022"],
        },
        {
            "src": "tag:console",
            "accept": [],
            "deny": [proxy_443, "tag:proxy:22", nas_443, "tag:homenas:22", "tag:homedesktop:22", desktop_443],
        },
    ]


def render_policy(catalog: dict) -> str:
    """policy.hujson: policy completa do Headscale (JSON estrito, sem comentário)."""
    body = {
        "groups": _groups(catalog),
        "tagOwners": {
            "tag:proxy": ["group:admins"],
            "tag:homedesktop": ["group:admins"],
            "tag:homenas": ["group:admins"],
            "tag:console": ["group:admins"],
        },
        "grants": [
            {"src": ["group:admins"], "dst": ["*"], "ip": ["*"]},
            *_service_grants(catalog),
        ],
        "ssh": _ssh_rules(),
        "tests": _tests(catalog),
    }
    return json.dumps(body, indent=2, ensure_ascii=False) + "\n"


def render_extra_records(catalog: dict) -> str:
    """Um A por host: serviço do catálogo -> IP do nó dele (`nodes`). A página apps. é um serviço do
    catálogo no NAS (arch-328), então o A dela também aponta para o NAS.

    O Redemoinho é um serviço do catálogo no nó `nas` (arch-135): o A de
    `api.<dominio>` sai daqui como qualquer outro serviço, apontando para o
    NAS, e não mais para a VPS.
    """
    records = [
        {"name": _fqdn(catalog, s["host"]), "type": "A", "value": catalog["nodes"][s["node"]]}
        for s in routed(catalog)
    ]
    records.sort(key=lambda r: r["name"])
    return json.dumps(records, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _display(svc: dict) -> dict:
    """label/description do catálogo, só quando existem (o app cai no `name` sem eles)."""
    return {k: svc[k] for k in ("label", "description") if k in svc}


def render_apps(catalog: dict, generated_on: str) -> str:
    """apps.json: lido pela página apps. do NAS. Admin vê tudo; guest, só exposure guest. Quem a
    pessoa é vem do Remote-Groups do Authelia (forward_auth do Caddy do NAS), não deste arquivo.

    Os apps de `suite_apps` (APKs Android) entram com o deep link
    `redemoinho://<name>`; o front só os aceita no Android e o /api/apps deriva o ícone do host
    do link (`redemoinho://lauda` -> `lauda`). O serviço de mesmo nome sai da lista
    para o link web não competir com o APK.
    """
    suite_names = {app["name"] for app in catalog.get("suite_apps") or []}
    apps = []
    for svc in sorted(routed(catalog), key=lambda s: s["name"]):
        if svc["name"] in suite_names:
            continue  # o APK da suíte substitui a entrada web do mesmo serviço
        if svc.get("app") is False:
            continue  # serviço consumido por APK (API do Redemoinho) ou a própria página, não app do portal
        groups = ["admins"] if svc["exposure"] == "admin" else ["admins", "guest"]
        apps.append({
            "name": svc["name"],
            "href": f"https://{_fqdn(catalog, svc['host'])}",
            "groups": groups,
            **_display(svc),
        })
    for suite_app in catalog.get("suite_apps") or []:
        apps.append({
            "name": suite_app["name"],
            "href": f"redemoinho://{suite_app['name']}",
            "groups": list(suite_app.get("groups") or ["admins"]),
            **_display(suite_app),
        })
    body = {"generated_on": generated_on, "apps": apps}
    return json.dumps(body, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write_outputs(catalog: dict, out_dir: Path, generated_on: str) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    headscale_config = (VPS_DIR / "host" / "headscale" / "config.yaml").read_text(encoding="utf-8")
    public_ip = os.environ.get("VPS_PUBLIC_IP")
    if public_ip:
        headscale_config = headscale_config.replace("<IP-publico-VPS>", public_ip)
    files = {
        "grants.hujson": render_grants(catalog),
        "policy.hujson": render_policy(catalog),
        "config.yaml": headscale_config,
        "extra-records.json": render_extra_records(catalog),
        "apps.json": render_apps(catalog, generated_on),
    }
    written = []
    for rel, content in files.items():
        target = out_dir / rel
        target.write_text(content, encoding="utf-8")
        written.append(target)
    return written


# ---------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out_dir", type=Path, help="pasta de saída")
    parser.add_argument("--desktop-catalog", type=Path, default=DEFAULT_DESKTOP_CATALOG,
                        help="catálogo do desktop (só leitura)")
    parser.add_argument("--extra-catalog", type=Path, action="append", default=[],
                        help="catálogo extra (repete); mescla só a lista `services` no núcleo")
    parser.add_argument("--enabled", action="append", default=[],
                        help="serviço ligado (repete; vazio desliga tudo); sem ele vale REDEMOINHO_SERVICES_ENABLED; sem "
                             "nenhum dos dois, vale o catálogo inteiro")
    parser.add_argument("--people", type=Path, default=DEFAULT_PEOPLE, help="people.yaml")
    parser.add_argument("--vps", type=Path, default=DEFAULT_VPS, help="vps.yaml")
    parser.add_argument("--domain", help="sobrepõe `domain` do catálogo")
    parser.add_argument("--date", help="data de geração AAAA-MM-DD (padrão: hoje)")
    args = parser.parse_args(argv)

    try:
        catalog = load_catalog(args.desktop_catalog, args.people, args.vps, args.extra_catalog,
                               [n for n in args.enabled if n] if args.enabled else None)
        apply_environment(catalog)
    except CatalogError as exc:
        print(f"catálogo inválido: {exc}", file=sys.stderr)
        return 2
    if args.domain:
        catalog["domain"] = args.domain
    generated_on = args.date or dt.date.today().isoformat()
    try:
        dt.date.fromisoformat(generated_on)
    except ValueError:
        parser.error("--date precisa ser AAAA-MM-DD")
    try:
        written = write_outputs(catalog, args.out_dir, generated_on)
    except CatalogError as exc:
        print(f"catálogo inválido: {exc}", file=sys.stderr)
        return 2
    for path in written:
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
