#!/usr/bin/env python3
"""LEGADO (o padrao agora e `ansible/playbooks/nas.yml`; lacunas em docs/ansible/nas.md). Deploy idempotente do NAS, guiado por `instance/hosts/nas/deploy.yaml`.

O manifesto real mora na instância (caminhos do disco e fontes privadas); o público traz
`ansible/files/nas/deploy.example.yaml` (modelo com placeholders). Sem o real, o deploy para com
mensagem clara; `--offline` lê o modelo, só para conferir a estrutura.

Roda no desktop e fala com o NAS por `ssh nas`. Nenhum caminho de repo esta
no codigo: tudo vem do manifesto. `--check` so le; `--apply` instala so o que
difere, recarrega o systemd e sobe so os stacks que mudaram. `--plan` e a mesma
leitura em modo plano (o que muda), e `--offline` nao fala com a maquina.

Uso:
    python3 ansible/scripts/nas/deploy.py --check [--json]
    python3 ansible/scripts/nas/deploy.py --plan [--json] [--offline]
    python3 ansible/scripts/nas/deploy.py --apply [--json]
    python3 ansible/scripts/nas/deploy.py --rollback REV [--json]

O schema comum (e o motor) mora em `tools/deploy-kit/deploy_kit/`. O `core` puxa do repo
publico por HTTPS, sem deploy key; a migracao unica do bare antigo para o
historico publico e `ansible/scripts/nas/bin/migrate-public-remote.sh`, rodada antes do
primeiro apply.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

_KIT = Path(__file__).resolve().parents[3] / "tools" / "deploy-kit"
if str(_KIT) not in sys.path:
    sys.path.insert(0, str(_KIT))

from deploy_kit.manifest import ManifestError, load_manifest  # noqa: E402
from deploy_kit.ops import Deploy  # noqa: E402
from deploy_kit.plan import declared_plan  # noqa: E402
from deploy_kit.report import ACTION, DRIFT, ERROR, OK, Report  # noqa: E402
from deploy_kit.runner import SshRunner  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
REAL_MANIFEST = REPO / "instance" / "hosts" / "nas" / "deploy.yaml"
MODEL_MANIFEST = REPO / "ansible" / "files" / "nas" / "deploy.example.yaml"

LABELS = {OK: "IGUAL", DRIFT: "DIFERE", ERROR: "ERRO", ACTION: "AÇÃO"}
TITLES = {
    "clones": "clones",
    "units": "units",
    "drop-ins": "drop-ins",
    "files": "arquivos",
    "symlinks": "symlinks",
    "stacks": "stacks",
    "packages": "pacotes",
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


def missing_instance_sources(manifest) -> list[str]:
    """Fontes de units, drop-ins e arquivos que vêm da instância e não existem no checkout."""
    specs = [*manifest.units, *manifest.dropins, *manifest.files]
    return sorted(
        str(spec.repo.local / spec.source)
        for spec in specs
        if spec.repo.name == "instance" and not (spec.repo.local / spec.source).is_file()
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="deploy.py", description="Deploy idempotente do NAS"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="confere sem escrever (padrao)")
    mode.add_argument("--plan", action="store_true", help="plano: o que muda (sem escrever)")
    mode.add_argument("--apply", action="store_true", help="aplica o manifesto")
    mode.add_argument("--rollback", metavar="REV", help="checkout do rev e reaplica")
    parser.add_argument("--json", action="store_true", help="saida JSON")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="nao fala com o host; lista o manifesto (so com --plan/--check)",
    )
    parser.add_argument("--manifest", type=Path, default=None)
    args = parser.parse_args(argv)
    manifest_path = args.manifest or REAL_MANIFEST
    if args.manifest is None and not REAL_MANIFEST.is_file():
        if not args.offline:
            print(
                "deploy: falta o manifesto real instance/hosts/nas/deploy.yaml; copie "
                "ansible/files/nas/deploy.example.yaml para lá e troque os placeholders "
                "(docs/ansible/nas.md, passo 1)",
                file=sys.stderr,
            )
            return 2
        print(
            "deploy: sem o manifesto real; --offline lê o modelo deploy.example.yaml (só estrutura)",
            file=sys.stderr,
        )
        manifest_path = MODEL_MANIFEST
    if args.offline and (args.apply or args.rollback):
        parser.error("--offline so vale para --plan/--check")
    try:
        manifest = load_manifest(manifest_path, base=REPO)
    except ManifestError as exc:
        print(f"deploy: {exc}", file=sys.stderr)
        return 2
    if manifest_path != MODEL_MANIFEST:
        missing = missing_instance_sources(manifest)
        if missing:
            for path in missing:
                print(f"deploy: falta a fonte real (instância): {path}", file=sys.stderr)
            return 2
    if args.offline:
        report = declared_plan(manifest)
    else:
        deploy = Deploy(manifest, remote=SshRunner(manifest.ssh))
        if args.rollback:
            report = deploy.rollback(args.rollback)
        elif args.apply:
            report = deploy.apply()
        elif args.plan:
            report = deploy.plan()
        else:
            report = deploy.check()
    if args.json:
        print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
    else:
        print_report(report)
    return 0 if report.ok() else 1


if __name__ == "__main__":
    raise SystemExit(main())
