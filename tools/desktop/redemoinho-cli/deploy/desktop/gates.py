#!/usr/bin/env python3
"""Gate de IP de admin do Caddy de nó (NAS; o desktop é legado) (fatia 67, reduzida na 68): admin-ips.caddy.

Uso:
    tailscale status --json | gates.py gates --status - --people PESSOAS --out PASTA
    gates.py install --stage PASTA --dest PASTA

`gates` lê o status da tailnet (JSON do `tailscale status --json`) e os grupos de people.yaml
(dado de ansible/files/border-server/, só leitura; este script não importa nada de lá) e escreve uma linha
`remote_ip <ips>` para o gate de admin. Sem nó no grupo: `192.0.2.1` (fecha o gate).
Serviço guest e serviço sem login do núcleo não têm gate de IP: não entram aqui.

`install` copia para DEST só os arquivos que mudaram e imprime o nome deles (linha vazia = nada
mudou). Só biblioteca padrão e PyYAML.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import sys
import tempfile
from pathlib import Path

import yaml

# TEST-NET-1: nenhum cliente real. Gate sem nó no grupo fecha para todo mundo.
NOBODY_IP = "192.0.2.1"

# Gate -> grupos de people.yaml que entram nele. `admins` entra em todos (admin tudo acessa tudo).
GATE_GROUPS = {
    "admin-ips.caddy": ("admins",),
}
# O `install` copia para o destino o Caddyfile do nó (desktop.caddy, ou desktop-<node>.caddy; vem do
# render.py, nome em `install --config`) e o admin-ips.caddy.


class InstallError(RuntimeError):
    """Stage incompleto ou destino não gravável."""


# ---------------------------------------------------------------- pessoas e tags


def _users(value, key: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(user, str) or not user.strip() for user in value):
        raise ValueError(f"{key} precisa ser uma lista de nomes")
    return [user.strip() for user in value]


def load_people(path: Path, config: Path | None = None) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """people.yaml -> ({pessoa: grupos}, {tag: grupos}); nomes vêm do config da instância.

    O `people.yaml` público guarda só `tags`/`node_tags`/formato. `config` é o
    `instance/redemoinho.yaml`: `values.BORDER_SERVER_ADMIN_USERS` e `values.BORDER_SERVER_GUEST_USERS` preenchem
    a lista de pessoas. Nome real é valor da instância, não do repo público.
    """
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    people = {str(p["name"]): set(p.get("groups") or []) for p in data.get("people") or []}
    tags = {str(t): set(g or []) for t, g in (data.get("tags") or {}).items()}
    if config is not None:
        values = (yaml.safe_load(config.read_text(encoding="utf-8")) or {}).get("values") or {}
        for user in _users(values.get("BORDER_SERVER_ADMIN_USERS"), "BORDER_SERVER_ADMIN_USERS"):
            people[user] = {"admins"}
        for user in _users(values.get("BORDER_SERVER_GUEST_USERS"), "BORDER_SERVER_GUEST_USERS"):
            people[user] = {"guest"}
    return people, tags


def _logins(status: dict) -> dict[str, str]:
    """UserID (texto) -> nome do usuário, sem o sufixo `@...` do LoginName."""
    return {
        str(uid): str(user.get("LoginName", "")).split("@", 1)[0]
        for uid, user in (status.get("User") or {}).items()
    }


def node_groups(node: dict, logins: dict[str, str], people: dict, tags: dict) -> set[str]:
    """Grupos de um nó. Nó com tag pertence à tag (não herda o usuário); sem tag, vale o usuário."""
    node_tags = node.get("Tags") or []
    if node_tags:
        return set().union(*(tags.get(tag, set()) for tag in node_tags))
    login = logins.get(str(node.get("UserID")), "")
    return set(people.get(login, set())) if login else set()


# ---------------------------------------------------------------- gates


def valid_ips(values) -> list[str]:
    """Só IPs válidos: o valor vai para o Caddy, então texto estranho nunca passa."""
    found = set()
    for value in values or []:
        try:
            found.add(str(ipaddress.ip_address(str(value))))
        except ValueError:
            continue
    return sorted(found)


def gate_members(status: dict, people: dict, tags: dict, groups: tuple[str, ...]) -> list[str]:
    """IPs da tailnet (Self + Peer) dos nós que estão em pelo menos um dos grupos."""
    logins = _logins(status)
    nodes = [status.get("Self") or {}, *(status.get("Peer") or {}).values()]
    wanted = set(groups)
    ips: list[str] = []
    for node in nodes:
        if node_groups(node, logins, people, tags) & wanted:
            ips.extend(node.get("TailscaleIPs") or [])
    return valid_ips(ips)


def render_gate(ips: list[str]) -> str:
    """Uma linha `remote_ip`; vazio vira NOBODY_IP (fecha)."""
    return "remote_ip " + " ".join(ips or [NOBODY_IP]) + "\n"


def write_gates(status: dict, people: dict, tags: dict, out: Path) -> dict[str, list[str]]:
    out.mkdir(parents=True, exist_ok=True)
    result: dict[str, list[str]] = {}
    for name, groups in GATE_GROUPS.items():
        ips = gate_members(status, people, tags, groups)
        (out / name).write_text(render_gate(ips), encoding="utf-8")
        result[name] = ips
    return result


# ---------------------------------------------------------------- instalação


def install(stage: Path, dest: Path, config: str = "desktop.caddy") -> list[str]:
    """Copia os arquivos do stage que mudaram para dest (troca atômica). Devolve os nomes trocados."""
    files = (config, "admin-ips.caddy")
    missing = [name for name in files if not (stage / name).is_file()]
    if missing:
        raise InstallError(f"falta em {stage}: {', '.join(missing)}")  # antes de copiar qualquer coisa
    dest.mkdir(parents=True, exist_ok=True)
    # O container do Caddy monta esta pasta em /etc/caddy e roda sem capability alguma: `other`
    # precisa atravessar, senao o reload le o Caddyfile como "permission denied". Corrige tambem
    # pasta criada antes com 0700 (umask 077).
    if dest.stat().st_mode & 0o777 != 0o755:
        os.chmod(dest, 0o755)
    changed: list[str] = []
    for name in files:
        content = (stage / name).read_bytes()
        target = dest / name
        if target.is_file() and target.read_bytes() == content:
            continue
        fd, tmp = tempfile.mkstemp(dir=dest, prefix=f".{name}.")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(content)
            os.chmod(tmp, 0o644)
            os.replace(tmp, target)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        changed.append(name)
    return changed


# ---------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    gates = sub.add_parser("gates", help="calcula admin-ips.caddy e files-ips.caddy")
    gates.add_argument("--status", required=True, help="JSON do tailscale status (arquivo ou -)")
    gates.add_argument("--people", required=True, type=Path,
                       help="people.yaml público (tags/node_tags/formato; só leitura)")
    gates.add_argument("--config", type=Path,
                       help="instance/redemoinho.yaml com BORDER_SERVER_ADMIN_USERS/BORDER_SERVER_GUEST_USERS")
    gates.add_argument("--out", required=True, type=Path, help="pasta de saída")

    inst = sub.add_parser("install", help="copia para o destino só o que mudou")
    inst.add_argument("--stage", required=True, type=Path)
    inst.add_argument("--dest", required=True, type=Path)
    inst.add_argument("--config", default="desktop.caddy", help="Caddyfile do nó no stage")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "gates":
            raw = sys.stdin.read() if args.status == "-" else Path(args.status).read_text(encoding="utf-8")
            status = json.loads(raw)
            if not isinstance(status, dict):
                raise ValueError("o status da tailnet precisa ser um objeto JSON")
            people, tags = load_people(args.people, args.config)
            write_gates(status, people, tags, args.out)
            return 0
        print(" ".join(install(args.stage, args.dest, args.config)))
        return 0
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError, InstallError) as exc:
        print(f"gates: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
