#!/usr/bin/env python3
"""Gera a página textual do mapa da rede (v1) a partir dos YAMLs, ou confere a versão.

Uso:
    build.py            # grava services/local-server/netmap/app/index.html
    build.py --check    # falha se o app/index.html versionado divergir dos YAMLs
    build.py --out DIR  # grava em outra pasta (útil nos testes)

Entradas (somente leitura), numa pasta de dados (`--data` ou `$NETMAP_DATA`) com
services.yaml, people.yaml e vps.yaml: no NAS, a pasta da instância (`instance/hosts/...`).
Cada arquivo também pode vir de `--catalog`, `--people` e `--vps`. `--extra-catalog` (repete) mescla
só a lista `services` de um catálogo extra (ex.: extras/media/services.yaml) no núcleo; domínio e nós
continuam vindo do núcleo. Sem estado em tempo real e sem JavaScript.

Só biblioteca padrão e PyYAML.
"""

from __future__ import annotations

import argparse
import difflib
import os
import sys
import tempfile
from pathlib import Path

import yaml

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[2]
DATA_ENV = "NETMAP_DATA"
DATA_FILES = {"catalog": "services.yaml", "people": "people.yaml", "vps": "vps.yaml"}
DEFAULT_OUT = SCRIPT_DIR / "app"
OUTPUT_NAME = "index.html"
DIFF_LINES = 60

sys.path.insert(0, str(SCRIPT_DIR))

from netmap.load import MapError, load_network  # noqa: E402
from netmap.document import write_api  # noqa: E402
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


def merge_extra_services(catalog_path: Path, extra_paths: list[Path]) -> str:
    """Catálogo núcleo com a lista `services` dos extras mesclada; devolve o YAML pronto.

    O extra não define domínio, nós nem Authelia: isso é do núcleo. O `load_network` faz a
    validação de nome/host/porta duplicados sobre o resultado.
    """
    catalog = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))
    if not isinstance(catalog, dict) or not isinstance(catalog.get("services"), list):
        raise ValueError(f"catálogo inválido: {catalog_path}")
    sys.path.insert(0, str(REPO_ROOT / "tools" / "desktop" / "redemoinho-cli" / "deploy" / "desktop"))
    import service_manifest

    # Services declared by service.yaml (arch-329) are not in a hand-written catalog; skip a name
    # the data catalog still carries (an older copy) instead of failing on the duplicate.
    known = {svc.get("name") for svc in catalog["services"] if isinstance(svc, dict)}
    catalog["services"].extend(
        entry for entry in service_manifest.compile_all(REPO_ROOT, REPO_ROOT) if entry["name"] not in known
    )
    for extra_path in extra_paths:
        extra = yaml.safe_load(extra_path.read_text(encoding="utf-8"))
        if not isinstance(extra, dict) or not isinstance(extra.get("services"), list):
            raise ValueError(f"{extra_path.name}: falta a lista `services`")
        forbidden = [key for key in ("domain", "trusted_device_tailnet_ip", "trusted_device_pc", "nodes",
                                     "authelia", "internal_ports") if key in extra]
        if forbidden:
            raise ValueError(
                f"{extra_path.name}: catálogo extra só pode trazer `services` "
                f"(tire {', '.join(forbidden)})"
            )
        catalog["services"].extend(extra["services"])
    return yaml.safe_dump(catalog, sort_keys=False, allow_unicode=True)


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
    parser.add_argument("--extra-catalog", type=Path, action="append", default=[],
                        help="catálogo extra (repete); mescla só a lista `services` no núcleo")
    parser.add_argument("--people", type=Path)
    parser.add_argument("--vps", type=Path)
    parser.add_argument("--model", type=Path, help="modelo declarativo para gerar o netmap.json")
    parser.add_argument("--api-out", type=Path, help="destino do netmap.json do Redemoinho")
    args = parser.parse_args(argv)
    if args.model or args.api_out:
        if not args.model or not args.api_out:
            print("netmap: --model e --api-out andam juntos", file=sys.stderr)
            return 2
        try:
            target = write_api(args.model, args.api_out)
        except (OSError, ValueError) as exc:
            print(f"netmap: {exc}", file=sys.stderr)
            return 2
        print(target)
        return 0
    try:
        args.catalog, args.people, args.vps = resolve_inputs(args)
    except ValueError as exc:
        print(f"netmap: {exc}", file=sys.stderr)
        return 2

    merged: Path | None = None
    try:
        text = merge_extra_services(args.catalog, args.extra_catalog)
        fd, handle = tempfile.mkstemp(prefix="netmap-catalog-", suffix=".yaml")
        os.close(fd)
        merged = Path(handle)
        merged.write_text(text, encoding="utf-8")
        args.catalog = merged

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
    except ValueError as exc:
        print(f"netmap: {exc}", file=sys.stderr)
        return 2
    finally:
        if merged is not None:
            merged.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
