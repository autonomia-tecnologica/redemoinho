#!/usr/bin/env python3
"""Gera a página textual do mapa da rede (v1) a partir dos YAMLs, ou confere a versão.

Uso:
    build.py            # grava services/netmap/app/index.html
    build.py --check    # falha se o app/index.html versionado divergir dos YAMLs
    build.py --out DIR  # grava em outra pasta (útil nos testes)

Entradas (somente leitura), numa pasta de dados (`--data` ou `$NETMAP_DATA`) com
services.yaml, people.yaml e vps.yaml: no NAS, a pasta da instância (`instance/hosts/...`).
Cada arquivo também pode vir de `--catalog`, `--people` e `--vps`. Sem estado em tempo real e sem JavaScript.

Só biblioteca padrão e PyYAML.
"""

from __future__ import annotations

import argparse
import difflib
import os
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
DATA_ENV = "NETMAP_DATA"
DATA_FILES = {"catalog": "services.yaml", "people": "people.yaml", "vps": "vps.yaml"}
DEFAULT_OUT = SCRIPT_DIR / "app"
OUTPUT_NAME = "index.html"
DIFF_LINES = 60

sys.path.insert(0, str(SCRIPT_DIR))

from netmap.load import MapError, load_network  # noqa: E402
from netmap.render import render_page  # noqa: E402


def resolve_inputs(args: argparse.Namespace) -> tuple[Path, Path, Path]:
    """Caminhos dos três YAMLs: explícitos, ou da pasta de dados. Erro claro se faltar."""
    data = args.data
    if data is None and os.environ.get(DATA_ENV):
        data = Path(os.environ[DATA_ENV])
    explicit = {"catalog": args.catalog, "people": args.people, "vps": args.vps}
    paths = {}
    for key, name in DATA_FILES.items():
        path = explicit[key] or (data / name if data is not None else None)
        if path is None:
            raise ValueError(
                f"sem dados: informe --data DIR ou ${DATA_ENV} (com {', '.join(DATA_FILES.values())}); "
                "no NAS, a pasta da instância"
            )
        if not path.is_file():
            raise ValueError(f"arquivo de dados ausente: {path}")
        paths[key] = path
    return paths["catalog"], paths["people"], paths["vps"]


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
    parser.add_argument("--data", type=Path, help=f"pasta com os YAMLs (padrão: ${DATA_ENV})")
    parser.add_argument("--catalog", type=Path)
    parser.add_argument("--people", type=Path)
    parser.add_argument("--vps", type=Path)
    args = parser.parse_args(argv)
    try:
        args.catalog, args.people, args.vps = resolve_inputs(args)
    except ValueError as exc:
        print(f"netmap: {exc}", file=sys.stderr)
        return 2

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
