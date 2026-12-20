#!/usr/bin/env python3
"""Gera o Caddyfile de um nó a partir de services.yaml, ou checa portas (--lint).

Uso:
    render.py OUT_DIR [--node NOME] [--catalog CAMINHO] [--extra-catalog CAMINHO] [--domain DOMINIO]
    render.py --lint [--catalog CAMINHO] [--extra-catalog CAMINHO] [--infra-dir CAMINHO]

OUT_DIR recebe: desktop.caddy (sem --node, nó desktop: legado) ou desktop-<NOME>.caddy (ex.: nas, a entrada
única da rede). O Caddy de cada nó roda no próprio nó (container, network_mode host) e escuta só no IP da
tailnet desse nó. --node
gera só os serviços com `node: NOME` do catálogo, com bind no IP desse nó. Não gera nada da VPS: isso
é tools/desktop/redemoinho-cli/deploy/vps/render.py, que LÊ este catálogo (um sentido só; este script
não importa nada de ansible/files/vps/).

--extra-catalog (repete) mescla só a lista `services` de um catálogo extra (ex.: extras/media/
services.yaml) no catálogo núcleo. Domínio, `nodes`, `authelia` e `internal_ports` continuam vindo do
núcleo; nome, host e porta duplicados entre núcleo e extra são erro.

Opt-in dos serviços: o catálogo declara, a instância liga em `values.SERVICES_ENABLED` de
`instance/redemoinho.yaml`. O render recebe essa lista por `--enabled` (deploy) ou por
`REDEMOINHO_SERVICES_ENABLED` (JSON, caddy-sync); `[]` (ou `--enabled ""`) desliga tudo. Sem lista
nenhuma o render usa o catálogo inteiro (testes, lint e policy pública).

Só biblioteca padrão e PyYAML.
"""

from __future__ import annotations

import argparse
import ipaddress
import os
import re
import sys
from pathlib import Path

import yaml

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_DIR = SCRIPT_DIR.parents[4]
DEFAULT_CATALOG = REPO_DIR / "ansible" / "files" / "desktop" / "services.yaml"
# Onde moram os stacks que o lint olha: services/<local>/<stack> e ansible/files/<host>.
DEFAULT_INFRA_DIRS = [REPO_DIR / "services", REPO_DIR / "ansible" / "files"]

EXPOSURES = ("admin", "guest", "local", "internal")
LOGINS = ("authelia", "oidc", "app", "none")
# Login padrão de tudo que tem rota: o Authelia, por forward_auth. Quem foge do padrão escreve
# `login` e explica o motivo no `note` (a exceção é tratada a parte).
DEFAULT_LOGIN = "authelia"
GATES = {"admin": "admin-ips.caddy"}
AUTHELIA_COPY_HEADERS = "Remote-User Remote-Groups Remote-Name Remote-Email"
NAME_RE = re.compile(r"^[a-z0-9-]+$")
# Nome de cabeçalho HTTP (token simples), para `auth_strip_headers`.
HEADER_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*$")
# Nome de arquivo TLS montado em /etc/caddy (sem caminho, sem `..`).
TLS_FILE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
TLS_FILES_NAME = "tls-files.txt"
# DNS-01: o Caddy troca DNS_PROVIDER (valor da instância, pelo compose) ao ler o arquivo, e lê o
# token (~/.config/caddy/.env) ao emitir. Nem o provedor nem o token passam por este script.
ACME_DNS = "acme_dns {$DNS_PROVIDER} {env.DNS_API_TOKEN}"
# Ponto de troca do TLS do Caddy de nó, lido de CADDY_TLS (caddy.env do deploy):
# `dns01` (padrão, produção) emite o curinga por DNS-01; `static` serve o certificado
# de arquivo em /etc/caddy (só o redemoinho lab, com a CA interna do estado do lab, e só com domínio
# `.test`: produção nunca usa).
TLS_MODES = ("dns01", "static")
STATIC_TLS_FILES = ("tls-server.crt", "tls-server.key")


class CatalogError(ValueError):
    """Catálogo inválido. A mensagem diz o que corrigir."""


# ---------------------------------------------------------------- catálogo


def _check_name(kind: str, value, seen: set[str]) -> None:
    if not isinstance(value, str) or not NAME_RE.match(value):
        raise CatalogError(f"{kind} inválido: {value!r}")
    if value in seen:
        raise CatalogError(f"{kind} repetido: {value}")
    seen.add(value)


def _check_text(where: str, svc: dict, key: str) -> None:
    """`label` e `description` são opcionais; se existem, são texto não vazio."""
    if key in svc:
        value = svc[key]
        if not isinstance(value, str) or not value.strip():
            raise CatalogError(f"{where}: `{key}` precisa ser texto não vazio")


def _validate_tls(name: str, svc: dict) -> None:
    """`tls` opcional: só a CA do `client_auth`, por nome de arquivo.

    O certificado do servidor é único no ambiente: o curinga `*.<dominio>` do
    Caddy (Let's Encrypt/DNS-01), então serviço não declara `cert`/`key`.
    Os arquivos vivem em `/etc/caddy` (montagem do site). O render não lê o
    conteúdo: só declara o bloco, e o `caddy-sync` exige que os arquivos existam
    antes de validar o Caddyfile.
    """
    tls = svc.get("tls")
    if tls is None:
        svc["tls"] = None
        return
    if not isinstance(tls, dict):
        raise CatalogError(f"{name}: `tls` precisa ser um mapa")
    forbidden = set(tls) & {"cert", "key"}
    if forbidden:
        raise CatalogError(
            f"{name}: `tls.{sorted(forbidden)[0]}` não é permitido; o ambiente usa um único "
            "curinga do Caddy (arch-296)")
    unknown = set(tls) - {"client_auth_ca"}
    if unknown:
        raise CatalogError(f"{name}: `tls` tem chave desconhecida: {', '.join(sorted(unknown))}")
    for key, value in tls.items():
        if not isinstance(value, str) or not TLS_FILE_RE.match(value):
            raise CatalogError(f"{name}: `tls.{key}` precisa ser nome de arquivo em /etc/caddy")
    svc["tls"] = {"client_auth_ca": tls["client_auth_ca"]} if "client_auth_ca" in tls else None


def _check_ipv4(key: str, value) -> None:
    try:
        ipaddress.IPv4Address(value)
    except (ValueError, TypeError) as exc:
        raise CatalogError(f"`{key}` precisa ser um IPv4 da tailnet: {value!r}") from exc


def split_upstream(upstream: str) -> tuple[str, int]:
    host, sep, port = str(upstream).rpartition(":")
    if not sep or not host or not port.isdigit():
        raise CatalogError(f"`authelia.upstream` precisa ser host:porta: {upstream!r}")
    _check_ipv4("authelia.upstream", host)
    return host, int(port)


def _read_yaml_map(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise CatalogError(f"não consegui ler {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise CatalogError(f"{path.name} precisa ser um mapa YAML na raiz")
    return data


def _load_extra_services(path: Path, data: dict, names: set[str], hosts: set[str],
                         ports: set[int]) -> list[dict]:
    """Lê um catálogo extra e valida só a lista `services` contra o núcleo.

    O extra não define domínio, nós nem Authelia: esses vêm do catálogo núcleo. Nome, host e
    porta não podem repetir os do núcleo nem os de outro extra.
    """
    extra = _read_yaml_map(path)
    forbidden = [key for key in ("domain", "desktop_tailnet_ip", "desktop_pc", "nodes", "authelia",
                                 "internal_ports") if key in extra]
    if forbidden:
        raise CatalogError(
            f"{path.name}: catálogo extra só pode trazer `services` (tire {', '.join(forbidden)}); "
            "domínio, nós e Authelia vêm do catálogo núcleo"
        )
    services = extra.get("services")
    if not isinstance(services, list):
        raise CatalogError(f"{path.name}: falta a lista `services`")
    _validate_services(services, data, names, hosts, ports)
    return services


def _env_overrides(data: dict) -> None:
    """Troca os placeholders do catálogo público pelos valores da casa, se vierem no ambiente.

    O deploy grava `/etc/redemoinho/caddy.env` a partir de `instance/redemoinho.yaml`; o
    `caddy-sync.sh` do nó carrega esse arquivo. Sem as variáveis, o catálogo público continua
    valendo (exemplo/teste). O catálogo em si não guarda IP ou domínio da casa.
    """
    def text(name: str) -> str | None:
        value = os.environ.get(name, "").strip()
        return value or None

    tls_mode = text("CADDY_TLS")
    if tls_mode:
        data["tls_mode"] = tls_mode
    domain = text("VPN_DOMAIN") or text("CADDY_DOMAIN")
    if domain:
        data["domain"] = domain
    desktop_ip = text("DESKTOP_TAILNET_IP")
    if desktop_ip:
        data["desktop_tailnet_ip"] = desktop_ip
        nodes = data.get("nodes")
        pc = data.get("desktop_pc")
        if isinstance(nodes, dict) and pc:
            nodes[pc] = desktop_ip
    nas_ip = text("NAS_TAILNET_IP")
    if nas_ip:
        nodes = data.get("nodes")
        if isinstance(nodes, dict) and "nas" in nodes:
            nodes["nas"] = nas_ip
    vps_ip = text("VPS_TAILNET_IP")
    if vps_ip and isinstance(data.get("authelia"), dict):
        upstream = data["authelia"].get("upstream")
        if isinstance(upstream, str) and ":" in upstream:
            data["authelia"]["upstream"] = f"{vps_ip}:{upstream.rsplit(':', 1)[1]}"


def _apply_opt_in(data: dict, enabled: list[str] | None) -> None:
    """Filtra `services` pela lista de ligados (opt_in.py, mesma pasta)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import opt_in

    try:
        opt_in.apply(data, enabled)
    except ValueError as exc:
        raise CatalogError(str(exc)) from exc


def load_catalog(path: Path, extra_catalogs: list[Path] | None = None,
                 enabled: list[str] | None = None) -> dict:
    """Lê e valida services.yaml do desktop, mesclando `extra_catalogs` (só a lista `services`).

    `enabled` (ou `REDEMOINHO_SERVICES_ENABLED`) é a lista de serviços ligados: só eles ficam em
    `services`, com `enabled: true`. Sem `enabled` nem a variável, todos os serviços declarados
    ficam ligados (o exemplo público; o deploy passa a lista da instância e `[]` desliga tudo).
    Levanta CatalogError com a primeira falha.
    """
    data = _read_yaml_map(path)
    _env_overrides(data)

    for key in ("domain", "desktop_tailnet_ip", "desktop_pc", "authelia", "services"):
        if key not in data:
            raise CatalogError(f"falta a chave `{key}`")
    data.setdefault("tls_mode", TLS_MODES[0])
    if data["tls_mode"] not in TLS_MODES:
        raise CatalogError(f"`CADDY_TLS` precisa ser {' ou '.join(TLS_MODES)}")
    if data["tls_mode"] == "static" and not str(data.get("domain")).endswith(".test"):
        raise CatalogError("`CADDY_TLS=static` é só do lab: exige domínio `.test`")
    _check_ipv4("desktop_tailnet_ip", data["desktop_tailnet_ip"])
    # Sem `nodes:` vale só o desktop (o comportamento de antes). Com `nodes:`, o do desktop
    # tem de ser o desktop_tailnet_ip (é dele o bind padrão e o A do curinga).
    nodes = data.get("nodes") or {data["desktop_pc"]: data["desktop_tailnet_ip"]}
    if not isinstance(nodes, dict) or not nodes:
        raise CatalogError("`nodes` precisa ser um mapa nome -> IP da tailnet")
    for node_name, node_ip in nodes.items():
        _check_name("nó (`nodes`)", node_name, set())
        _check_ipv4(f"nodes.{node_name}", node_ip)
    if nodes.get(data["desktop_pc"]) != data["desktop_tailnet_ip"]:
        raise CatalogError(f"`nodes.{data['desktop_pc']}` precisa ser igual a `desktop_tailnet_ip`")
    data["nodes"] = nodes
    if not isinstance(data["authelia"], dict) or "upstream" not in data["authelia"]:
        raise CatalogError("`authelia.upstream` é obrigatório")
    split_upstream(data["authelia"]["upstream"])

    services = data["services"]
    if not isinstance(services, list) or not services:
        raise CatalogError("`services` precisa ser uma lista não vazia")
    data["_core_count"] = len(services)

    names: set[str] = set()
    hosts: set[str] = set()
    ports: set[int] = set()

    _validate_services(services, data, names, hosts, ports)
    for extra_path in extra_catalogs or []:
        services.extend(_load_extra_services(extra_path, data, names, hosts, ports))

    data["_declared_services"] = [dict(svc) for svc in services]
    _apply_opt_in(data, enabled)
    data["internal_ports"] = _load_internal_ports(data.get("internal_ports"), ports)
    return data


def _validate_services(services: list, data: dict, names: set[str], hosts: set[str],
                       ports: set[int]) -> None:
    """Valida e normaliza a lista `services` contra o mapa núcleo (`domain`/`nodes`). Mutação in place."""
    for svc in services:
        if not isinstance(svc, dict):
            raise CatalogError("cada item de `services` precisa ser um mapa")
        name = svc.get("name")
        _check_name("`name`", name, names)
        enabled = svc.get("enabled")
        if enabled is not None and not isinstance(enabled, bool):
            raise CatalogError(f"{name}: `enabled` precisa ser booleano (true|false)")

        port = svc.get("port")
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise CatalogError(f"{name}: `port` precisa ser inteiro de 1 a 65535")
        if port in ports:
            raise CatalogError(f"{name}: porta {port} já usada por outro serviço")
        ports.add(port)

        node = svc.get("node", data["desktop_pc"])
        if not isinstance(node, str) or node not in data["nodes"]:
            raise CatalogError(f"{name}: `node` precisa ser um de nodes ({', '.join(data['nodes'])})")
        svc["node"] = node

        exposure = svc.get("exposure")
        if exposure not in EXPOSURES:
            raise CatalogError(f"{name}: `exposure` precisa ser {'|'.join(EXPOSURES)}")
        if exposure == "local":
            # Local não tem rota nem grant: não há login a aplicar (nem default).
            forbidden = ("login", "auth_strip_headers", "tls", "app")
            present = [key for key in forbidden if key in svc]
            if present:
                raise CatalogError(f"{name}: exposure local não aceita {', '.join(sorted(present))}")
            continue

        if exposure == "internal":
            # Interno não tem rota no Caddy, nem forward_auth, nem grant: o serviço só é
            # consumido no loopback do nó (pelo Redemoinho ou por outro serviço local).
            forbidden = (
                "login", "host", "gate", "bypass_paths", "header_up", "basic_challenge",
                "auth_strip_headers", "public_paths", "remote_user_map", "tls", "app",
            )
            present = [key for key in forbidden if key in svc]
            if present:
                raise CatalogError(
                    f"{name}: exposure internal não aceita {', '.join(sorted(present))}"
                )
            continue

        # `login` ausente é authelia (o padrão). A exceção é explícita e diz o motivo no `note`.
        login = svc.get("login", DEFAULT_LOGIN)
        if login not in LOGINS:
            raise CatalogError(f"{name}: `login` precisa ser {'|'.join(LOGINS)}")
        if exposure == "admin" and login not in ("authelia", "oidc", "app", "none"):
            raise CatalogError(f"{name}: exposure admin exige login authelia, oidc, app ou none")
        if exposure == "guest" and login not in ("app", "none", "authelia"):
            raise CatalogError(f"{name}: exposure guest exige login app, none ou authelia")
        svc["login"] = login
        if login != DEFAULT_LOGIN and not (
            isinstance(svc.get("note"), str) and svc["note"].strip()
        ):
            raise CatalogError(
                f"{name}: `login: {login}` é exceção ao padrão {DEFAULT_LOGIN} e exige `note` com o motivo"
            )

        _check_name(f"{name}: `host`", svc.get("host"), hosts)
        _check_text(name, svc, "label")
        _check_text(name, svc, "description")

        gate = svc.get("gate", "admin" if exposure == "admin" else None)
        if gate not in (None, *GATES):
            raise CatalogError(f"{name}: `gate` precisa ser {'|'.join(GATES)} ou ausente")
        svc["gate"] = gate

        app_flag = svc.get("app", True)
        if not isinstance(app_flag, bool):
            raise CatalogError(f"{name}: `app` precisa ser booleano (true|false)")
        svc["app"] = app_flag
        _validate_tls(name, svc)

        bypass = svc.get("bypass_paths") or []
        if not isinstance(bypass, list) or not all(
            isinstance(p, str) and p.startswith("/") for p in bypass
        ):
            raise CatalogError(f"{name}: `bypass_paths` precisa ser lista de caminhos com /")
        if bypass and login != "authelia":
            raise CatalogError(f"{name}: `bypass_paths` só faz sentido com login authelia")
        if login == "oidc" and svc.get("gate") != "admin" and exposure == "admin":
            raise CatalogError(f"{name}: login oidc exige o gate admin (admin-ips.caddy)")
        svc["bypass_paths"] = bypass

        header_up = svc.get("header_up") or {}
        if not isinstance(header_up, dict) or not all(
            isinstance(v, str) and (v.startswith("/") or (v.startswith("{") and v.endswith("}")))
            for v in header_up.values()
        ):
            raise CatalogError(f"{name}: `header_up` precisa mapear header -> caminho absoluto ou placeholder do Caddy ({{...}})")
        svc["header_up"] = header_up

        basic_challenge = svc.get("basic_challenge", False)
        if not isinstance(basic_challenge, bool):
            raise CatalogError(f"{name}: `basic_challenge` precisa ser booleano (true|false)")
        if basic_challenge and login != "authelia":
            raise CatalogError(f"{name}: `basic_challenge` só faz sentido com login authelia")
        svc["basic_challenge"] = basic_challenge

        strip = svc.get("auth_strip_headers", [])
        if not isinstance(strip, list) or not all(
            isinstance(h, str) and HEADER_NAME_RE.match(h) for h in strip
        ) or len(set(strip)) != len(strip):
            raise CatalogError(f"{name}: `auth_strip_headers` precisa ser lista de nomes de cabeçalho HTTP, sem repetir")
        if strip and login != "authelia":
            raise CatalogError(f"{name}: `auth_strip_headers` só faz sentido com login authelia (forward_auth)")
        svc["auth_strip_headers"] = strip

        public_paths = svc.get("public_paths") or []
        if not isinstance(public_paths, list) or not all(
            isinstance(path, str) and path.startswith("/") for path in public_paths
        ) or len(set(public_paths)) != len(public_paths):
            raise CatalogError(
                f"{name}: `public_paths` precisa ser lista de caminhos com /, sem repetir"
            )
        if public_paths and login != "authelia":
            raise CatalogError(f"{name}: `public_paths` só faz sentido com login authelia")
        svc["public_paths"] = public_paths

        remote_user_map = svc.get("remote_user_map")
        if remote_user_map is not None:
            if not isinstance(remote_user_map, dict):
                raise CatalogError(f"{name}: `remote_user_map` precisa ser um mapa")
            allowed = {"header", "admin_group", "admin", "guest", "guest_group"}
            unknown = set(remote_user_map) - allowed
            if unknown:
                raise CatalogError(
                    f"{name}: `remote_user_map` tem chave desconhecida: {', '.join(sorted(unknown))}"
                )
            if login != "authelia":
                raise CatalogError(f"{name}: `remote_user_map` só faz sentido com login authelia")
            if svc["gate"] or svc["bypass_paths"]:
                raise CatalogError(
                    f"{name}: `remote_user_map` não combina com gate nem bypass_paths"
                )
            header = remote_user_map.get("header")
            admin_group = remote_user_map.get("admin_group")
            admin = remote_user_map.get("admin")
            guest = remote_user_map.get("guest")
            guest_group = remote_user_map.get("guest_group", "guest")
            if not isinstance(header, str) or not HEADER_NAME_RE.match(header):
                raise CatalogError(f"{name}: `remote_user_map.header` inválido")
            for key, value in (("admin_group", admin_group), ("guest_group", guest_group)):
                if not isinstance(value, str) or not value.strip() or any(c.isspace() for c in value):
                    raise CatalogError(f"{name}: `remote_user_map.{key}` inválido")
            for key, value in (("admin", admin), ("guest", guest)):
                if not isinstance(value, str) or not value.strip() or any(c.isspace() for c in value):
                    raise CatalogError(f"{name}: `remote_user_map.{key}` inválido")
            svc["remote_user_map"] = {
                "header": header,
                "admin_group": admin_group.strip(),
                "admin": admin.strip(),
                "guest": guest.strip(),
                "guest_group": guest_group.strip(),
            }
        else:
            svc["remote_user_map"] = None


def _load_internal_ports(internal, service_ports: set[int]) -> list[dict]:
    """`internal_ports`: portas sem rota (ex.: docker-socket-proxy) que o lint aceita só em loopback."""
    if internal is None:
        return []
    if not isinstance(internal, list):
        raise CatalogError("`internal_ports` precisa ser uma lista")
    names: set[str] = set()
    seen: set[int] = set()
    for item in internal:
        if not isinstance(item, dict):
            raise CatalogError("cada item de `internal_ports` precisa ser um mapa")
        _check_name("`internal_ports`: `name`", item.get("name"), names)
        port = item.get("port")
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise CatalogError(f"{item['name']}: `port` de internal_ports precisa ser inteiro de 1 a 65535")
        if port in service_ports:
            raise CatalogError(f"{item['name']}: porta {port} já é de um serviço do catálogo")
        if port in seen:
            raise CatalogError(f"{item['name']}: porta {port} repetida em internal_ports")
        seen.add(port)
        if not isinstance(item.get("reason"), str) or not item["reason"].strip():
            raise CatalogError(f"{item['name']}: internal_ports exige `reason` com o motivo")
    return internal


def desktop_services(catalog: dict, node: str | None = None) -> list[dict]:
    """Serviços com rota no Caddy (o que não é `local` nem `internal`); com `node`, só os desse nó."""
    return [
        s for s in catalog["services"]
        if s["exposure"] not in ("local", "internal")
        and (node is None or s["node"] == node)
    ]


def fqdn(catalog: dict, host: str) -> str:
    return f"{host}.{catalog['domain']}"


def upstream(svc: dict) -> str:
    """Upstream sempre em loopback do desktop (rede do host)."""
    return f"127.0.0.1:{svc['port']}"


# ---------------------------------------------------------------- saída


def _ident(svc: dict) -> str:
    return "@" + svc["name"].replace("-", "_")


def _header_value(value: str) -> str:
    """Caminho absoluto vira placeholder de arquivo; placeholder fica como está."""
    return value if value.startswith("{") else "{file." + value + "}"


def _remote_user_proxy(svc: dict, user: str, group: str) -> list[str]:
    """reverse_proxy ao app com o usuário/grupo fixos que o plugin que confia no proxy."""
    return [
        f"\t\t\treverse_proxy {upstream(svc)} {{",
        f"\t\t\t\theader_up Remote-User {user}",
        f"\t\t\t\theader_up Remote-Groups {group}",
        "\t\t\t}",
    ]


def _host_block(catalog: dict, svc: dict) -> list[str]:
    """Um site por host, com bind no IP da tailnet do nó do serviço. Matchers no nível do site; handles por ordem."""
    ident = _ident(svc)
    gate = GATES.get(svc["gate"]) if svc["gate"] else None
    authelia = svc["login"] == "authelia"
    out = [f"{fqdn(catalog, svc['host'])} {{"]
    out.append(f"\tbind {catalog['nodes'][svc['node']]}")
    out.append("\timport accesslog")
    tls = svc.get("tls")
    static = _static_tls(catalog)
    if tls:
        out.append(f"\ttls{static} {{")
        out.append("\t\tclient_auth {")
        out.append("\t\t\tmode verify_if_given")
        out.append(f"\t\t\ttrust_pool file /etc/caddy/{tls['client_auth_ca']}")
        out.append("\t\t}")
        out.append("\t}")
    elif static:
        out.append(f"\ttls{static}")

    if svc["remote_user_map"]:
        mapping = svc["remote_user_map"]
        out.append("\troute {")
        if svc["public_paths"]:
            out.append(f"\t\t{ident}_public {{")
            out.append(f"\t\t\tpath {' '.join(svc['public_paths'])}")
            out.append("\t\t}")
            out.append(f"\t\thandle {ident}_public {{")
            out.append(f"\t\t\treverse_proxy {upstream(svc)} {{")
            out.append("\t\t\t\theader_up -Authorization")
            out.append("\t\t\t}")
            out.append("\t\t}")
        out.append(f"\t\tforward_auth {catalog['authelia']['upstream']} {{")
        out.append("\t\t\turi /api/authz/forward-auth")
        out.append(f"\t\t\tcopy_headers {AUTHELIA_COPY_HEADERS}")
        for header in svc["auth_strip_headers"]:
            out.append(f"\t\t\theader_up -{header}")
        out.append("\t\t}")
        out.append(f"\t\t{ident}_admin {{")
        out.append(f"\t\t\theader {mapping['header']} *{mapping['admin_group']}*")
        out.append("\t\t}")
        out.append(f"\t\thandle {ident}_admin {{")
        out.extend(_remote_user_proxy(svc, mapping["admin"], mapping["admin_group"]))
        out.append("\t\t}")
        out.append("\t\thandle {")
        out.extend(_remote_user_proxy(svc, mapping["guest"], mapping["guest_group"]))
        out.append("\t\t}")
        out.append("\t}")
        out.append("}")
        out.append("")
        return out

    if svc["bypass_paths"]:
        out.append(f"\t{ident}_bypass {{")
        out.append(f"\t\tpath {' '.join(svc['bypass_paths'])}")
        if gate:
            out.append(f"\t\timport {gate}")
        out.append("\t}")
        out.append(f"\thandle {ident}_bypass {{")
        out.append(f"\t\treverse_proxy {upstream(svc)}")
        out.append("\t}")

    if gate:
        out.append(f"\t{ident} {{")
        out.append(f"\t\timport {gate}")
        out.append("\t}")
        out.append(f"\thandle {ident} {{")
    else:
        out.append("\thandle {")

    if authelia:
        if svc["basic_challenge"]:
            # Desafio explícito: o Authelia só o devolve a quem já manda Authorization; o Thunderbird
            # só manda credencial depois do 401 com WWW-Authenticate. O `header` do Caddy roda antes
            # do forward_auth (ordem de diretivas) e vale para a resposta do 401.
            out.append('\t\theader WWW-Authenticate `Basic realm="authelia"`')
        out.append(f"\t\tforward_auth {catalog['authelia']['upstream']} {{")
        out.append("\t\t\turi /api/authz/forward-auth")
        out.append(f"\t\t\tcopy_headers {AUTHELIA_COPY_HEADERS}")
        # Cabeçalhos que não podem chegar ao Authelia (ex.: Authorization do hub): só no forward_auth;
        # o reverse_proxy ao app continua com eles.
        for header in svc.get("auth_strip_headers", []):
            out.append(f"\t\t\theader_up -{header}")
        out.append("\t\t}")
    if svc["header_up"]:
        out.append(f"\t\treverse_proxy {upstream(svc)} {{")
        for header, value in svc["header_up"].items():
            out.append(f"\t\t\theader_up {header} {_header_value(value)}")
        out.append("\t\t}")
    else:
        out.append(f"\t\treverse_proxy {upstream(svc)}")
    out.append("\t}")

    if gate or svc["bypass_paths"]:
        out.append("\thandle {")
        out.append("\t\trespond 404")
        out.append("\t}")
    out.append("}")
    out.append("")
    return out


def _static_tls(catalog: dict) -> str:
    """Argumentos da diretiva `tls` no modo `static` (cert e chave em /etc/caddy); vazio no `dns01`."""
    if catalog.get("tls_mode") != "static":
        return ""
    return "".join(f" /etc/caddy/{name}" for name in STATIC_TLS_FILES)


def config_file_name(catalog: dict, node: str) -> str:
    """desktop.caddy para o desktop (o nome de sempre); desktop-<nó>.caddy para os outros."""
    return "desktop.caddy" if node == catalog["desktop_pc"] else f"desktop-{node}.caddy"


def render_desktop_caddy(catalog: dict, node: str | None = None) -> str:
    """Caddyfile de um nó (desktop.caddy é o do desktop, legado; o NAS usa --node nas; container, network_mode host).

    Escuta só no IP da tailnet do nó (padrão: desktop). Certificado curinga por DNS-01, com o token
    em DNS_API_TOKEN (ambiente do container). Ao lado, no nó: admin-ips.caddy e
    """
    node = node or catalog["desktop_pc"]
    bind = catalog["nodes"][node]
    static = _static_tls(catalog)
    if static:
        issuer = ["# TLS `static` (só o redemoinho lab): certificado de arquivo em /etc/caddy."]
        global_tls: list[str] = []
        wildcard_tls = [f"\ttls{static}"]
    else:
        issuer = ["# Espera no ambiente: DNS_PROVIDER e DNS_API_TOKEN; admin-ips.caddy na mesma",
                  "# pasta (remote_ip)."]
        global_tls = [f"\t{ACME_DNS}"]
        wildcard_tls = []
    out = [
        "# Gerado por tools/desktop/redemoinho-cli/deploy/desktop/render.py a partir de services.yaml.",
        "# Caddyfile do Caddy do desktop (container, network_mode host). Não editar à mão.",
        *([f"# Nó {node} (`nodes` do services.yaml): só os serviços com node: {node}."]
          if node != catalog["desktop_pc"] else []),
        *issuer,
        "{",
        "\tlog {",
        "\t\toutput stdout",
        "\t\tformat json",
        "\t}",
        *global_tls,
        "}",
        "",
        "# Log de acesso por site: arquivo único em /var/log/caddy/access.log (montado do host).",
        "(accesslog) {",
        "\tlog {",
        "\t\toutput file /var/log/caddy/access.log {",
        "\t\t\tmode 0640",
        "\t\t\troll_size 50mb",
        "\t\t\troll_keep 5",
        "\t\t}",
        "\t\tformat json",
        "\t}",
        "}",
        "",
        "# Curinga *.<dominio> (DNS-01). Host sem rota cai aqui: 404.",
        f"*.{catalog['domain']} {{",
        f"\tbind {bind}",
        "\timport accesslog",
        *wildcard_tls,
        "\trespond 404",
        "}",
        "",
    ]
    for svc in sorted(desktop_services(catalog, node), key=lambda s: s["host"]):
        out.extend(_host_block(catalog, svc))
    return "\n".join(out)


def _tls_files(catalog: dict, node: str | None = None) -> list[str]:
    """Arquivos TLS (cert/chave/CA) que o Caddyfile do nó referencia em /etc/caddy."""
    files: set[str] = set(STATIC_TLS_FILES) if _static_tls(catalog) else set()
    for svc in desktop_services(catalog, node):
        tls = svc.get("tls") or {}
        files.update(tls.values())
    return sorted(files)


def write_outputs(catalog: dict, out_dir: Path, node: str | None = None) -> list[Path]:
    node = node or catalog["desktop_pc"]
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / config_file_name(catalog, node)
    target.write_text(render_desktop_caddy(catalog, node), encoding="utf-8")
    written = [target]
    tls_files = _tls_files(catalog, node)
    if tls_files:
        # Sidecar interno (o `caddy-sync` lê); não vai para o stdout do CLI.
        (out_dir / TLS_FILES_NAME).write_text("\n".join(tls_files) + "\n", encoding="utf-8")
    return written


# ---------------------------------------------------------------- lint


def lint(catalog_ports: set[int], infra_dirs: Path | list[Path],
         internal_ports: set[int] | frozenset[int] = frozenset()) -> list[str]:
    """Porta publicada sem entrada no catálogo; o detalhe mora em render_lint.py (mesma pasta)."""
    # Import local da mesma pasta, só no lint: o render_vps.py carrega este arquivo por caminho e
    # não precisa do lint.
    import render_lint

    return render_lint.lint(catalog_ports, infra_dirs, internal_ports)


# ---------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out_dir", nargs="?", type=Path, help="pasta de saída")
    parser.add_argument("--lint", action="store_true", help="checa portas de services/<local>/<stack> e ansible/files/<host> contra o catálogo")
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--extra-catalog", type=Path, action="append", default=[],
                        help="catálogo extra (repete); mescla só a lista `services` no núcleo")
    parser.add_argument("--infra-dir", type=Path, action="append",
                        help="pasta de stacks (repete; padrão: services e ansible/files)")
    parser.add_argument("--domain", help="sobrepõe `domain` do catálogo")
    parser.add_argument("--node", help="nó a gerar (um nome de `nodes`; padrão: desktop)")
    parser.add_argument("--enabled", action="append", default=[],
                        help="serviço ligado (repete; vazio desliga tudo); sem ele vale REDEMOINHO_SERVICES_ENABLED; sem "
                             "nenhum dos dois, vale o catálogo inteiro")
    args = parser.parse_args(argv)

    try:
        enabled = [n for n in args.enabled if n] if args.enabled else None
        catalog = load_catalog(args.catalog, args.extra_catalog, enabled)
    except CatalogError as exc:
        print(f"catálogo inválido: {exc}", file=sys.stderr)
        return 2

    if args.lint:
        # O lint confere toda porta declarada (ligada ou não): serviço do catálogo declarado e
        # desligado continua precisando de compose válido para o dia em que a instância o ligar.
        declared = catalog.get("_declared_services") or catalog["services"]
        ports = {s["port"] for s in declared}
        internal = {p["port"] for p in catalog["internal_ports"]}
        internal |= {s["port"] for s in declared if s.get("exposure") == "internal"}
        problems = lint(ports, args.infra_dir or DEFAULT_INFRA_DIRS, internal)
        for problem in problems:
            print(problem)
        if problems:
            print(f"lint falhou: {len(problems)} problema(s)", file=sys.stderr)
            return 1
        print("lint ok: toda porta publicada em services/<local>/<stack> e ansible/files/<host> está no catálogo")
        return 0

    if args.out_dir is None:
        parser.error("informe OUT_DIR, ou use --lint")
    if args.node and args.node not in catalog["nodes"]:
        print(f"nó desconhecido: {args.node} (nodes: {', '.join(catalog['nodes'])})", file=sys.stderr)
        return 2
    if not catalog["services"]:
        print("nenhum serviço ligado (services_enabled vazio): o Caddyfile do nó sai vazio", file=sys.stderr)
    if args.domain:
        catalog["domain"] = args.domain
    for path in write_outputs(catalog, args.out_dir, args.node):
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
