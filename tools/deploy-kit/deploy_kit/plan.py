"""Plano declarado: lista o manifesto sem falar com o host.

Serve ao `--offline` dos runners e a validacao da fatia em maquina sem
transporte. Nao e o plano de diferencas: para isso use `Deploy.plan()`, que le o
estado do host e marca `drift`/`error`.
"""

from __future__ import annotations

from deploy_kit.manifest import Manifest
from deploy_kit.report import OK, Report


def declared_plan(manifest: Manifest) -> Report:
    report = Report("plan", [], offline=True)
    for repo in manifest.repos:
        if repo.manage:
            report.add("clones", repo.path, OK, f"gerenciado (remote: {repo.remote})")
        else:
            report.add("clones", repo.path, OK, "declarado (sem gerencia de git)")
    for spec in manifest.units:
        report.add("units", spec.dest, OK, f"{spec.name} ({spec.scope})")
    for spec in manifest.dropins:
        report.add("drop-ins", spec.dest, OK, spec.name)
    for spec in manifest.files:
        report.add("files", spec.dest, OK, spec.source)
    for spec in manifest.symlinks:
        report.add("symlinks", spec.dest, OK, f"-> {spec.target}")
    for stack in manifest.stacks:
        detail = "declarado (sem up)" if not stack.up else stack.project
        report.add("stacks", stack.name, OK, detail)
    for package in manifest.packages:
        detail = "declarado" + (" (opcional)" if package.optional else "")
        report.add("packages", package.name, OK, detail)
    return report
