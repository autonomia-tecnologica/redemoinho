#!/usr/bin/env python3
"""Operações de guest sobre people.yaml (ansible/files/border-server) e o users.yml do Authelia.

Usado por host/bin/guest-add.sh e host/bin/guest-revoke.sh. Não grava nada sozinho:
lê da entrada padrão e escreve na saída padrão; quem grava é o script chamador.

Subcomandos:
  catalog-groups --name N            imprime os grupos de N em people: (exit 1 se não existe)
  catalog-add --name N --groups g,g  people.yaml (stdin) com N incluído em people:
  catalog-remove --name N            people.yaml (stdin) sem N em people:
  users-check                        env GUEST_NAME; exit 0 se N está no users.yml
  users-add                          documento do sops (stdin); env GUEST_NAME, GUEST_DIGEST,
                                     GUEST_DISPLAY e GUEST_EMAIL (opcional)
  users-remove                       documento do sops (stdin); env GUEST_NAME

No users-* a entrada é o documento inteiro do secrets.enc.yaml (já decifrado, em pipe).
O valor de `vpn_authelia_users_yml` é YAML com `users:`. Hash e senha nunca vão para
argv nem para a saída, exceto o que o chamador decide mostrar.

Só biblioteca padrão e PyYAML.
"""

from __future__ import annotations

import argparse
import os
import re
import sys

import yaml

KEY = "vpn_authelia_users_yml"
NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
TOP_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*:")
ENTRY_RE = re.compile(r"^  - name:\s*(\S+)\s*$")
GROUPS_OK = ("guest",)  # guest nunca entra em admins por este caminho (o grupo files saiu na fatia 68)
DIGEST_PREFIX = "$argon2id$"


def die(msg: str, code: int = 1) -> None:
    print(msg, file=sys.stderr)
    sys.exit(code)


def check_name(name: str | None) -> str:
    if not name or not NAME_RE.match(name):
        die(f"nome inválido: {name!r} (minúsculas, dígitos e hífen; 2 a 31 caracteres)")
    return name


def people_names(text: str) -> list[str]:
    data = yaml.safe_load(text) or {}
    return [p["name"] for p in (data.get("people") or [])]


def _people_span(lines: list[str]) -> tuple[int, int]:
    """Índice da linha `people:` e o fim do bloco (sem as linhas em branco finais)."""
    start = next((i for i, line in enumerate(lines) if line.rstrip("\n") == "people:"), None)
    if start is None:
        die("people.yaml sem `people:` como lista (linha `people:` sozinha)")
    for line in lines[start + 1:]:
        if TOP_RE.match(line):
            die("`people:` precisa ser a última chave de topo do catálogo")
    end = len(lines)
    while end > start + 1 and lines[end - 1].strip() == "":
        end -= 1
    return start, end


def _ensure_newline(lines: list[str]) -> list[str]:
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    return lines


def _unfold_empty_people(lines: list[str]) -> list[str]:
    """`people: []` (a forma pública vazia) vira o cabeçalho `people:` antes de incluir alguém."""
    for i, line in enumerate(lines):
        if line.strip() == "people: []":
            lines[i] = line[: len(line) - len(line.lstrip())] + "people:\n"
            return lines
    return lines


def _fold_empty_people(text: str) -> str:
    """Bloco `people:` que ficou sem ninguém volta à forma inline `people: []`."""
    lines = _ensure_newline(text.splitlines(keepends=True))
    start = next((i for i, line in enumerate(lines) if line.rstrip("\n") == "people:"), None)
    if start is None:
        return text
    end = len(lines)
    while end > start + 1 and lines[end - 1].strip() == "":
        end -= 1
    if any(ENTRY_RE.match(line.rstrip("\n")) for line in lines[start + 1:end]):
        return text
    head = lines[start].rstrip("\n").rstrip()
    return "".join(lines[:start] + [head + " []\n"] + lines[end:])


def catalog_groups(text: str, name: str) -> list[str]:
    for p in (yaml.safe_load(text) or {}).get("people") or []:
        if p["name"] == name:
            return list(p.get("groups") or [])
    die(f"{name} não está em people:", 1)
    return []


def catalog_add(text: str, name: str, groups: list[str]) -> str:
    if name in people_names(text):
        die(f"{name} já está em people:")
    bad = [g for g in groups if g not in GROUPS_OK]
    if not groups or bad:
        die(f"grupos inválidos: {bad or 'vazio'} (permitidos: {', '.join(GROUPS_OK)})")
    lines = _unfold_empty_people(_ensure_newline(text.splitlines(keepends=True)))
    start, end = _people_span(lines)
    entry = f"  - name: {name}\n    groups: [{', '.join(groups)}]\n"
    out = "".join(_ensure_newline(lines[:end]) + [entry] + lines[end:])
    if name not in people_names(out):
        die("falha ao incluir em people: (catálogo não foi escrito)")
    return out


def catalog_remove(text: str, name: str) -> str:
    if name not in people_names(text):
        die(f"{name} não está em people:")
    lines = _ensure_newline(text.splitlines(keepends=True))
    start, end = _people_span(lines)
    idx = None
    for i in range(start + 1, end):
        m = ENTRY_RE.match(lines[i].rstrip("\n"))
        if m and m.group(1) == name:
            idx = i
            break
    if idx is None:
        die(f"{name} não tem bloco `  - name:` em people: (edite à mão)")
    j = idx + 1
    while j < end and not ENTRY_RE.match(lines[j].rstrip("\n")):
        j += 1
    out = _fold_empty_people("".join(lines[:idx] + lines[j:]))
    if name in people_names(out):
        die("falha ao tirar de people: (catálogo não foi escrito)")
    return out


def _users_inner(doc: dict) -> dict:
    inner = yaml.safe_load(doc.get(KEY) or "") or {}
    if not isinstance(inner.get("users"), dict):
        die(f"{KEY} sem `users:` (documento inesperado; nada gravado)")
    return inner


def _dump(obj) -> str:
    return yaml.safe_dump(obj, sort_keys=False, allow_unicode=True, width=4096)


def users_add(doc: dict, env: dict) -> dict:
    name = check_name(env.get("GUEST_NAME"))
    digest = env.get("GUEST_DIGEST", "")
    if not digest.startswith(DIGEST_PREFIX):
        die("digest ausente ou não é argon2id; nada gravado")
    inner = _users_inner(doc)
    if name in inner["users"]:
        die(f"{name} já existe em users.yml (nada gravado)")
    entry = {"displayname": env.get("GUEST_DISPLAY") or name, "password": digest}
    if env.get("GUEST_EMAIL"):
        entry["email"] = env["GUEST_EMAIL"]
    entry["groups"] = ["vpn"]  # entra no OIDC do Headscale (client headscale: one_factor)
    inner["users"][name] = entry
    doc[KEY] = _dump(inner)
    return doc


def users_remove(doc: dict, env: dict) -> dict:
    name = check_name(env.get("GUEST_NAME"))
    inner = _users_inner(doc)
    if name not in inner["users"]:
        print(f"aviso: {name} não estava em users.yml", file=sys.stderr)
        return doc
    del inner["users"][name]
    doc[KEY] = _dump(inner)
    return doc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    for cmd in ("catalog-groups", "catalog-add", "catalog-remove"):
        p = sub.add_parser(cmd)
        p.add_argument("--name", required=True)
        if cmd == "catalog-add":
            p.add_argument("--groups", required=True, help="grupos separados por vírgula")
    sub.add_parser("users-check")
    sub.add_parser("users-add")
    sub.add_parser("users-remove")
    args = parser.parse_args(argv)

    if args.cmd.startswith("catalog-"):
        name = check_name(args.name)
        text = sys.stdin.read()
        if args.cmd == "catalog-groups":
            print(",".join(catalog_groups(text, name)))
        elif args.cmd == "catalog-add":
            sys.stdout.write(catalog_add(text, name, [g.strip() for g in args.groups.split(",") if g.strip()]))
        else:
            sys.stdout.write(catalog_remove(text, name))
        return 0

    doc = yaml.safe_load(sys.stdin.read()) or {}
    if not isinstance(doc, dict):
        die("documento do sops inesperado")
    if args.cmd == "users-check":
        name = check_name(os.environ.get("GUEST_NAME"))
        return 0 if name in _users_inner(doc)["users"] else 1
    if args.cmd == "users-add":
        doc = users_add(doc, os.environ)
    else:
        doc = users_remove(doc, os.environ)
    sys.stdout.write(_dump(doc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
