#!/usr/bin/env python3
"""Aplica o fragmento do tema Redemoinho no vlcrc do VLC.

O VLC 3 é Qt via plugin GTK3 e herda a paleta do sistema; o gerador só desliga
a paleta escura própria e pinta o slider de volume. Este script troca só as
chaves do fragmento dentro de `[qt]`, preservando comentários, as outras
seções e o resto do arquivo.

Uso:
    python3 apps/brand-generator/desktop/install_vlc.py --fragment brand/dist/vlc/redemoinho.conf \
        --target ~/.config/vlc/vlcrc [--dry-run|--check]
"""
from __future__ import annotations

import argparse
import pathlib
import re
import shutil
import sys

BACKUP_SUFFIX = ".bak-redemoinho"
SECTION = re.compile(r"^\s*\[(?P<name>[^\]]+)\]")
KEY = re.compile(r"^(?P<key>[A-Za-z0-9_.-]+)\s*=")


def _eol(line: str) -> str:
    if line.endswith("\r\n"):
        return "\r\n"
    if line.endswith("\n"):
        return "\n"
    return ""


def _default_eol(lines: list[str]) -> str:
    for line in lines:
        ending = _eol(line)
        if ending:
            return ending
    return "\n"


def _fragment_keys(fragment: str) -> dict[str, str]:
    """Chaves ativas do `[qt]` do fragmento, na ordem em que aparecem."""
    keys: dict[str, str] = {}
    in_qt = False
    for line in fragment.splitlines():
        stripped = line.strip()
        header = SECTION.match(stripped)
        if header:
            in_qt = header.group("name").strip() == "qt"
            continue
        if not in_qt or not stripped or stripped.startswith("#"):
            continue
        match = KEY.match(stripped)
        if match:
            keys[match.group("key")] = stripped.split("=", 1)[1].strip()
    if not keys:
        raise ValueError("o fragmento não tem chaves ativas em [qt]")
    return keys


def _section(lines: list[str], name: str) -> tuple[int, int] | None:
    """Índices de início (cabeçalho) e fim (exclusivo) da seção `name`."""
    for index, line in enumerate(lines):
        header = SECTION.match(line.strip())
        if not header or header.group("name").strip() != name:
            continue
        end = len(lines)
        for later in range(index + 1, len(lines)):
            if SECTION.match(lines[later].strip()):
                end = later
                break
        return index, end
    return None


def merge(fragment: str, current: str) -> str:
    """Devolve o vlcrc atual com as chaves do fragmento aplicadas em `[qt]`.

    Só as chaves do fragmento mudam; comentários e as outras seções ficam byte
    a byte. Chave ausente entra no fim da seção e chave comentada (`#qt-...`)
    não conta como ativa. Rodar duas vezes dá o mesmo arquivo.
    """
    wanted = _fragment_keys(fragment)
    lines = current.splitlines(keepends=True)
    bounds = _section(lines, "qt")

    if bounds is None:
        eol = _default_eol(lines)
        if lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] += eol
        if lines and lines[-1].strip():
            lines.append(eol)
        lines.append(f"[qt]{eol}")
        lines.extend(f"{key}={value}{eol}" for key, value in wanted.items())
        return "".join(lines)

    start, end = bounds
    remaining = dict(wanted)
    for index in range(start + 1, end):
        match = KEY.match(lines[index].strip())
        if not match:
            continue
        key = match.group("key")
        if key not in remaining:
            continue
        eol = _eol(lines[index]) or _default_eol(lines)
        lines[index] = f"{key}={remaining.pop(key)}{eol}"

    if remaining:
        eol = _default_eol(lines)
        insert_at = end
        while insert_at > start + 1 and not lines[insert_at - 1].strip():
            insert_at -= 1
        if insert_at > 0 and not lines[insert_at - 1].endswith(("\n", "\r")):
            lines[insert_at - 1] += eol
        block = [f"{key}={value}{eol}" for key, value in remaining.items()]
        lines[insert_at:insert_at] = block

    return "".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fragment", required=True, type=pathlib.Path,
                        help="fragmento vlcrc gerado por apps/brand-generator/theme/make_theme.py")
    parser.add_argument("--target", required=True, type=pathlib.Path,
                        help="vlcrc do usuário (~/.config/vlc/vlcrc)")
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
    try:
        merged = merge(fragment, current)
    except ValueError as error:
        print(f"erro: {error}", file=sys.stderr)
        return 1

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
    print(f"VLC: tema aplicado em {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
