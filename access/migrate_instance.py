#!/usr/bin/env python3
"""Leva os nomes antigos (por máquina) do repo da instância para os nomes por papel.

Sem `--apply` só lista arquivo e quantidade, sem imprimir valor. O cofre cifrado não é tocado: o sops
confere a integridade do arquivo inteiro, e nenhum nome de chave do cofre muda.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

RENAMES = Path(__file__).with_name("renames.tsv")
PLACES = {"nas": "local-server", "vps": "border-server", "desktop": "trusted-device"}


def rewrite(text: str, features: bool = False) -> tuple[str, int]:
    table = dict(line.split("\t") for line in RENAMES.read_text(encoding="utf-8").splitlines())
    names = "|".join(sorted(map(re.escape, table), key=len, reverse=True))
    text, renamed = re.subn(rf"\b({names})\b", lambda m: table[m[1]], text)
    text, moved = re.subn(r"\b(ansible/files|services)/(nas|vps|desktop)(?![A-Za-z0-9_-])",
                          lambda m: f"{m[1]}/{PLACES[m[2]]}", text)
    listed = 0
    if features:  # o role `nas` sozinho só é inequívoco na lista de features; fora dela é o apelido da máquina.
        text, listed = re.subn(r"(?m)^([ \t]*-[ \t]+)nas([ \t]*)$", r"\1local_server\2", text)
    return text, renamed + moved + listed


def migrate(instance: Path, apply: bool) -> list[tuple[str, int]]:
    listed = subprocess.run(["git", "-C", str(instance), "ls-files", "-z"], check=True, capture_output=True, text=True)
    changes = []
    for name in filter(None, listed.stdout.split("\0")):
        path = instance / name
        if path.is_symlink() or not path.is_file() or ".enc." in path.name:
            continue
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue
        new, count = rewrite(text, features=path.name == "features.yml")
        if count:
            changes.append((name, count))
            if apply:
                path.write_bytes(new.encode("utf-8"))
    return changes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance", type=Path, help="pasta do repo da instância")
    parser.add_argument("--apply", action="store_true", help="grava; sem isto só mostra")
    args = parser.parse_args(argv)
    changes = migrate(args.instance, args.apply)
    for name, count in changes:
        print(f"{count:5}  {name}")
    print(f"{len(changes)} arquivo(s) {'gravados' if args.apply else 'a mudar (use --apply)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
