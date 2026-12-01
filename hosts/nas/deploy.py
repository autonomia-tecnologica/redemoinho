#!/usr/bin/env python3
"""Deploy idempotente do NAS, guiado por `deploy.yaml`.

Roda no desktop e fala com o NAS por `ssh nas`. Nenhum caminho de repo está
no código: tudo vem do manifesto. `--check` só lê; `--apply` instala só o que
difere, recarrega o systemd e sobe só os stacks que mudaram.

Uso:
    python3 hosts/nas/deploy.py --check [--json]
    python3 hosts/nas/deploy.py --apply [--json]
    python3 hosts/nas/deploy.py --rollback REV [--json]

O `core` puxa do repo público com deploy key (); a migração única do bare antigo para o
histórico público é `hosts/nas/bin/migrate-public-remote.sh`, rodada antes do primeiro apply.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from deploy_manifest import MANIFEST, ManifestError, load_manifest
from deploy_ops import Deploy
from deploy_report import ACTION, DRIFT, ERROR, OK, Report
from deploy_runners import SshRunner

LABELS = {OK: "IGUAL", DRIFT: "DIFERE", ERROR: "ERRO", ACTION: "AÇÃO"}
TITLES = {
    "clones": "clones",
    "units": "units",
    "drop-ins": "drop-ins",
    "symlinks": "symlinks",
    "stacks": "stacks",
    "systemd": "systemd",
    "root": "root",
    "rollback": "rollback",
}


def print_report(report: Report) -> None:
    current = None
    sections = [*TITLES, *(f"final:{key}" for key in TITLES)]
    for section in sections:
        items = [item for item in report.items if item.section == section]
        if not items:
            continue
        title = TITLES.get(section, section.removeprefix("final:"))
        header = f"== {title}" + (" (final)" if section.startswith("final:") else "")
        if header != current:
            print(header)
            current = header
        for item in items:
            detail = f"  ({item.detail})" if item.detail else ""
            print(f"{LABELS[item.status]:6} {item.label}{detail}")
    counts = report.counts()
    print("---")
    print(
        f"iguais: {counts[OK]}   diferentes: {counts[DRIFT]}   "
        f"erros: {counts[ERROR]}   ações: {counts[ACTION]}"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="deploy.py", description="Deploy idempotente do NAS"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="confere sem escrever (padrao)")
    mode.add_argument("--apply", action="store_true", help="aplica o manifesto")
    mode.add_argument("--rollback", metavar="REV", help="checkout do rev e reaplica")
    parser.add_argument("--json", action="store_true", help="saida JSON")
    parser.add_argument("--manifest", type=Path, default=None)
    args = parser.parse_args(argv)
    manifest_path = args.manifest or Path(__file__).resolve().parent / MANIFEST
    try:
        manifest = load_manifest(manifest_path)
    except ManifestError as exc:
        print(f"deploy: {exc}", file=sys.stderr)
        return 2
    deploy = Deploy(manifest, remote=SshRunner(manifest.ssh))
    if args.rollback:
        report = deploy.rollback(args.rollback)
    elif args.apply:
        report = deploy.apply()
    else:
        report = deploy.check()
    if args.json:
        print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
    else:
        print_report(report)
    return 0 if report.ok() else 1


if __name__ == "__main__":
    raise SystemExit(main())
