#!/usr/bin/env python3
"""Runner de deploy do desktop: plano e apply locais (`transport: local`).

Le `ansible/files/desktop/deploy.yaml`, confere os arquivos/units/stacks na propria
maquina e, no `--apply`, instala o que difere. Nao atualiza o checkout (a fonte
e o repo da pessoa) e nao aceita comando vindo do manifesto.

Uso:
    python3 ansible/scripts/desktop/deploy_runner.py --plan [--json] [--offline]
    python3 ansible/scripts/desktop/deploy_runner.py --apply [--json]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

_KIT = Path(__file__).resolve().parents[3] / "tools" / "deploy-kit"
if str(_KIT) not in sys.path:
    sys.path.insert(0, str(_KIT))

from deploy_kit.cli import output  # noqa: E402
from deploy_kit.manifest import MANIFEST, ManifestError, load_manifest  # noqa: E402
from deploy_kit.ops import Deploy  # noqa: E402
from deploy_kit.plan import declared_plan  # noqa: E402
from deploy_kit.runner import transport_for  # noqa: E402

DESKTOP = Path(__file__).resolve().parents[2] / "files" / "desktop"
REPO = Path(__file__).resolve().parents[3]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="deploy_runner.py", description="Deploy local do desktop"
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true", help="plano: o que muda")
    mode.add_argument("--apply", action="store_true", help="aplica o manifesto")
    parser.add_argument("--json", action="store_true", help="saida JSON")
    parser.add_argument("--offline", action="store_true", help="nao aplica/consulta")
    parser.add_argument("--manifest", type=Path, default=DESKTOP / MANIFEST)
    args = parser.parse_args(argv)
    if args.offline and args.apply:
        parser.error("--offline so vale para --plan")
    try:
        manifest = load_manifest(args.manifest, base=REPO)
    except ManifestError as exc:
        print(f"deploy_runner: {exc}", file=sys.stderr)
        return 2
    if args.offline:
        report = declared_plan(manifest)
    else:
        deploy = Deploy(
            manifest, remote=transport_for(manifest), require_root=False
        )
        report = deploy.apply() if args.apply else deploy.plan()
    output(report, as_json=args.json)
    return 0 if report.ok() else 1


if __name__ == "__main__":
    raise SystemExit(main())
