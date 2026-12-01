#!/usr/bin/env python3
"""Gera a página textual do mapa da rede (v1) a partir dos YAMLs, ou confere a versão.

Uso:
    build.py            # grava services/netmap/app/index.html
    build.py --check    # falha se o app/index.html versionado divergir dos YAMLs
    build.py --out DIR  # grava em outra pasta (útil nos testes)

Entradas (somente leitura): hosts/desktop/services.yaml, hosts/vps/people.yaml e
hosts/vps/vps.yaml. Sem estado em tempo real e sem JavaScript.

Só biblioteca padrão e PyYAML.
"""

from __future__ import annotations

import argparse
import difflib
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
DEFAULT_CATALOG = REPO_ROOT / "hosts" / "desktop" / "services.yaml"
DEFAULT_PEOPLE = REPO_ROOT / "hosts" / "vps" / "people.yaml"
DEFAULT_VPS = REPO_ROOT / "hosts" / "vps" / "vps.yaml"
DEFAULT_OUT = SCRIPT_DIR / "app"
OUTPUT_NAME = "index.html"
DIFF_LINES = 60

sys.path.insert(0, str(SCRIPT_DIR))

from netmap.load import MapError, load_network  # noqa: E402
from netmap.render import render_page  # noqa: E402


def generate(catalog: Path, people: Path, vps: Path) -> str:
    """HTML da página, já validado."""
    return render_page(load_network(catalog, people, vps))


def _diff(current: str, expected: str) -> str:
    lines = list(
        difflib.unified_diff(
            current.splitlines(),
            expected.splitlines(),
            fromfile="versionado",
            tofile="gerado",
            lineterm="",
            n=2,
        )
    )
    if len(lines) > DIFF_LINES:
        lines = lines[:DIFF_LINES] + [f"... (diff truncado em {DIFF_LINES} linhas)"]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="confere a página versionada sem gravar")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="pasta de saída")
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--people", type=Path, default=DEFAULT_PEOPLE)
    parser.add_argument("--vps", type=Path, default=DEFAULT_VPS)
    args = parser.parse_args(argv)

    try:
        expected = generate(args.catalog, args.people, args.vps)
    except MapError as exc:
        print(f"mapa inválido: {exc}", file=sys.stderr)
        return 2

    target = args.out / OUTPUT_NAME
    if args.check:
        if not target.is_file():
            print(f"mapa desatualizado: {target} não existe (rode build.py)", file=sys.stderr)
            return 1
        current = target.read_text(encoding="utf-8")
        if current != expected:
            print(f"mapa divergente: {target}", file=sys.stderr)
            print(_diff(current, expected), file=sys.stderr)
            return 1
        print(f"mapa em dia: {target}")
        return 0

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(expected, encoding="utf-8")
    print(target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
