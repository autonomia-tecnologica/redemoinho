#!/usr/bin/env python3
"""Runner de deploy da VPS (VPS): plano JSON e apply pelo `deploy.sh`.

O contrato e o mesmo dos outros hosts (`tools/deploy-kit/deploy_kit/`). `--plan` le
`ansible/files/vps/deploy.yaml` e confere o estado na VPS por `ssh vps`; `--offline`
lista o manifesto sem falar com a maquina. `--apply` nao executa comando vindo
do manifesto: roda o `deploy.sh` existente (fixed), que e o dono do efeito.

Uso:
    python3 ansible/scripts/vps/deploy_runner.py --plan [--json] [--offline]
    python3 ansible/scripts/vps/deploy_runner.py --apply [--json]
"""

from __future__ import annotations

import argparse
import json
import subprocess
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
from deploy_kit.report import ACTION, ERROR, Report  # noqa: E402
from deploy_kit.runner import SshRunner  # noqa: E402

VPS = Path(__file__).resolve().parents[2] / "files" / "vps"
REPO = Path(__file__).resolve().parents[3]
DEPLOY_SH = Path(__file__).resolve().parent / "deploy.sh"


def _apply_report() -> Report:
    """Roda o deploy existente e devolve o resultado; nao le comando do manifesto."""
    proc = subprocess.run(
        ["bash", str(DEPLOY_SH)], capture_output=True, check=False
    )
    stdout = proc.stdout.decode("utf-8", "replace").strip()
    stderr = proc.stderr.decode("utf-8", "replace").strip()
    report = Report("apply", [])
    if proc.returncode == 0:
        report.add("apply", "deploy.sh", ACTION, f"aplicado ({len(stdout.splitlines())} linhas)")
    else:
        detail = stderr.splitlines()[-1] if stderr else "deploy.sh falhou"
        report.add("apply", "deploy.sh", ERROR, detail)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="deploy_runner.py", description="Deploy da VPS por SSH"
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true", help="plano: o que muda")
    mode.add_argument("--apply", action="store_true", help="roda o deploy.sh")
    parser.add_argument("--json", action="store_true", help="saida JSON")
    parser.add_argument("--offline", action="store_true", help="nao fala com a VPS")
    parser.add_argument("--manifest", type=Path, default=VPS / MANIFEST)
    args = parser.parse_args(argv)
    if args.offline and args.apply:
        parser.error("--offline so vale para --plan")
    if args.apply:
        report = _apply_report()
        if args.json:
            print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
        else:
            output(report, as_json=False)
        return 0 if report.ok() else 1
    try:
        manifest = load_manifest(args.manifest, base=REPO)
    except ManifestError as exc:
        print(f"deploy_runner: {exc}", file=sys.stderr)
        return 2
    if args.offline:
        report = declared_plan(manifest)
    else:
        report = Deploy(
            manifest, remote=SshRunner(manifest.ssh), require_root=True
        ).plan()
    output(report, as_json=args.json)
    return 0 if report.ok() else 1


if __name__ == "__main__":
    raise SystemExit(main())
