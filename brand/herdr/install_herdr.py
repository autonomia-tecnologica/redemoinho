#!/usr/bin/env python3
"""Aplica o fragmento do tema Redemoinho no config.toml do Herdr.

O Herdr não tem arquivo de tema drop-in: as cores entram em `[theme]` no
`~/.config/herdr/config.toml`. Este script troca só o bloco gerenciado e as
tabelas `[theme*]`, preservando `[keys]`, `[ui]` e o resto do arquivo.

Uso:
    python3 brand/herdr/install_herdr.py --fragment brand/dist/herdr/redemoinho.toml \
        --target ~/.config/herdr/config.toml [--dry-run|--check]

Depois de aplicar, recarregue com `herdr server reload-config`.
"""
from __future__ import annotations

import argparse
import pathlib
import re
import shutil
import sys

START = "# >>> redemoinho herdr >>>"
END = "# <<< redemoinho herdr <<<"
BACKUP_SUFFIX = ".bak-redemoinho"

THEME_KEY = re.compile(r"^theme\.[^=\s]+\s*=")
TABLE_HEADER = re.compile(r"^\[\[?.+\]\]?$")


def _filter(text: str) -> list[str]:
    """Remove o bloco gerenciado, as tabelas `[theme*]` e as chaves `theme.*`."""
    kept: list[str] = []
    managed = False
    in_table = False
    theme_table = False
    for line in text.splitlines():
        stripped = line.strip()
        if managed:
            if stripped == END:
                managed = False
            continue
        if stripped == START:
            managed = True
            continue
        if TABLE_HEADER.match(stripped):
            theme_table = stripped.startswith("[theme")
            in_table = True
            if theme_table:
                continue
            kept.append(line)
            continue
        if theme_table:
            continue
        if not in_table and THEME_KEY.match(stripped):
            continue
        kept.append(line)
    return kept


def merge(fragment: str, current: str) -> str:
    """Devolve o config atual com o fragmento aplicado no fim (idempotente)."""
    kept = _filter(current)
    while kept and not kept[-1].strip():
        kept.pop()
    block = [START, *fragment.strip("\n").splitlines(), END]
    lines = kept + ([""] if kept else []) + block
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fragment", required=True, type=pathlib.Path,
                        help="fragmento TOML gerado por brand/theme/make_theme.py")
    parser.add_argument("--target", required=True, type=pathlib.Path,
                        help="config.toml do Herdr")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true",
                      help="imprime o resultado; não escreve")
    mode.add_argument("--check", action="store_true",
                      help="falha se o destino faltar ou estiver diferente")
    args = parser.parse_args(argv)

    try:
        fragment = args.fragment.read_text(encoding="utf-8")
    except OSError as error:
        print(f"erro: não consegui ler o fragmento {args.fragment}: {error}", file=sys.stderr)
        return 1

    target = args.target.expanduser()
    current = target.read_text(encoding="utf-8") if target.exists() else ""
    merged = merge(fragment, current)

    if args.check:
        if not target.exists():
            print(f"falta: {target} (rode sem --check)", file=sys.stderr)
            return 1
        if current != merged:
            print(f"difere: {target} (rode sem --check)", file=sys.stderr)
            return 1
        print(f"ok: {target} já está no tema Redemoinho")
        return 0

    if args.dry_run:
        sys.stdout.write(merged)
        return 0

    if target.exists() and current == merged:
        print(f"ok: {target} já está atualizado")
        return 0

    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        backup = target.with_name(target.name + BACKUP_SUFFIX)
        shutil.copy2(target, backup)
        print(f"backup: {backup}")
    target.write_text(merged, encoding="utf-8")
    print(f"Herdr: tema aplicado em {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
