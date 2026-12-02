"""Saida comum do runner: texto legivel ou JSON (o painel consome o JSON)."""

from __future__ import annotations

import json

from deploy_kit.report import ACTION, DRIFT, ERROR, OK, Report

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


def text_report(report: Report) -> None:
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


def output(report: Report, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
    else:
        text_report(report)
