"""pt-BR report rendered from the state and the translation catalog.

Nothing here is written by hand: the same state and translations give the same bytes. The report
groups the triaged entries by tactic and shows, for each technique and subtechnique, the triage,
the evidence the evaluator found, the gaps and the architect decision. It never shows the English
ATT&CK content: names and short texts come from `i18n`, ids stay as ATT&CK ids.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from . import evaluator, i18n, indicators
from .sources import catalog_index, source_ids
from .state import load_domain

STATUS = {
    "applicable": "aplicável",
    "not_applicable": "não aplicável",
    "uncontrollable": "não controlável",
    "pending": "pendente",
}
DECISION = {
    "mitigated": "mitigado",
    "risk_accepted": "risco aceito",
    "to_review": "a revisar",
}


def _load_sources(path: Path) -> dict[str, str]:
    return source_ids(yaml.safe_load(path.read_text(encoding="utf-8")))


def tactic_groups(catalog_dir: Path, domain: str) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    """Tactic -> techniques, in matrix order, each entry only in its first tactic."""
    index = yaml.safe_load((catalog_dir / domain / "index.yaml").read_text(encoding="utf-8"))
    seen: set[str] = set()
    groups = []
    for tactic in index.get("tactics", []):
        data = yaml.safe_load((catalog_dir / domain / tactic["file"]).read_text(encoding="utf-8"))
        members = []
        for technique in data.get("techniques", []):
            if technique["id"] in seen:
                continue
            seen.add(technique["id"])
            members.append(technique)
        groups.append((tactic, members))
    return groups


def _mitigation_label(translations: dict[str, dict[str, str]], ident: str) -> str:
    name = i18n.text(translations, "mitigations", ident)
    return f"{ident} ({name})" if name else ident


def _gap_text(gap: dict[str, Any]) -> str:
    if "source" in gap:
        return f"fonte {gap['source']}: {gap.get('reason', 'estado não definido')}"
    if "file" in gap:
        where = str(gap["file"])
        if gap.get("key"):
            where += f":{gap['key']}"
        return f"{where} ({gap.get('reason', 'evidência ausente')})"
    return str(gap.get("reason", gap.get("kind", "lacuna")))


def _ordered_unique(lines: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered = []
    for line in lines:
        if line not in seen:
            seen.add(line)
            ordered.append(line)
    return ordered


def _entry_lines(
    ident: str,
    entry: dict[str, Any] | None,
    result: dict[str, Any],
    translations: dict[str, dict[str, str]],
    counted: bool,
) -> list[str]:
    heading = "#####" if "." in ident else "####"
    if entry is None:
        return [f"{heading} {ident}", "- triagem: sem entrada no estado"]
    applicability = entry.get("applicability")
    text = i18n.text(translations, "entries", ident) or "(id sem tradução)"
    lines = [f"{heading} {ident}", f"- triagem: {STATUS.get(applicability, applicability)}. {text}"]
    if applicability == "uncontrollable":
        reduce_evidence = result.get("reduce_evidence", [])
        lines.append("- reduzível: " + ("; ".join(reduce_evidence) if reduce_evidence else "sem regra de redução"))
        return lines
    if applicability != "applicable":
        return lines
    if not counted:
        lines.append("- contagem: a técnica conta pelas subtécnicas")
        return lines
    lines.append(f"- estado definido: {'sim' if result.get('defined') else 'não'}")
    lines.append(f"- detecção: {'sim' if result.get('detectable') else 'não'}")
    evidence = [_mitigation_label(translations, ident) for ident in result.get("mitigation_evidence", [])]
    lines.append("- mitigações com evidência: " + (", ".join(evidence) if evidence else "nenhuma"))
    gaps = _ordered_unique(_gap_text(gap) for gap in result.get("gaps", []))
    lines.append("- lacunas: " + ("; ".join(gaps) if gaps else "nenhuma"))
    decision = result.get("decision", "to_review")
    label = DECISION.get(decision, decision)
    reason = entry.get("decision_reason")
    lines.append(f"- decisão: {label}" + (f" ({reason})" if reason else ""))
    rule_evidence = _ordered_unique(result.get("evidence", []))
    if rule_evidence:
        lines.append("- evidência: " + "; ".join(rule_evidence))
    return lines


def _summary_table(counts: dict[str, Any]) -> list[str]:
    def percent(value: float | None) -> str:
        return "-" if value is None else f"{value:.1f}%"

    lines = [
        "| unidade | valor |",
        "|---|---|",
        f"| unidades de contagem | {counts['units']} |",
        f"| aplicáveis | {counts['applicable']} |",
        f"| pendentes de triagem | {counts['pending']} |",
        f"| estado definido | {counts['defined']} ({percent(counts['defined_percent'])}) |",
        f"| mitigado (decisão do arquiteto) | {counts['mitigated']} ({percent(counts['mitigated_percent'])}) |",
        f"| risco aceito | {counts['risk_accepted']} |",
        f"| a revisar | {counts['to_review']} |",
        f"| não controláveis | {counts['uncontrollable']} |",
        f"| não aplicáveis | {counts['not_applicable']} |",
    ]
    if counts["pending"]:
        lines.append("")
        lines.append(
            "Percentual não publicado: há unidade pendente de triagem (decisão do arquiteto)."
        )
    return lines


def build(
    root: Path, catalog_dir: Path, model_dir: Path, sources_path: Path,
) -> dict[str, Any]:
    """Evaluation per domain and per entry, plus the counts (shared by report and evaluate)."""
    sources = _load_sources(sources_path)
    domains: dict[str, Any] = {}
    summaries: dict[str, dict[str, Any]] = {}
    for domain_dir in sorted(p for p in catalog_dir.iterdir() if p.is_dir()):
        domain = domain_dir.name
        catalog = catalog_index(domain_dir)
        entries = load_domain(model_dir, domain)
        evaluation = evaluator.evaluate_domain(entries, root, sources)
        summaries[domain] = indicators.summary(catalog, entries, evaluation)
        domains[domain] = {
            "entries": evaluation,
            "catalog": catalog,
            "state": entries,
        }
    return {"domains": domains, "summaries": summaries, "total": indicators.total(summaries)}


def render(
    root: Path, catalog_dir: Path, model_dir: Path, sources_path: Path,
    translations: dict[str, dict[str, str]],
) -> str:
    """Full pt-BR Markdown report; stable for the same state, catalog and translations."""
    built = build(root, catalog_dir, model_dir, sources_path)
    lines = [
        "# Modelo de ameaça",
        "",
        "Relatório gerado por `python3 tools/desktop/threat-model/cli.py report` a partir do estado e do",
        "catálogo de traduções. Não edite à mão.",
        "",
        "## Resumo",
        "",
        *_summary_table(built["total"]),
        "",
    ]
    for domain in sorted(built["domains"]):
        data = built["domains"][domain]
        domain_label = i18n.text(translations, "domains", domain) or domain
        lines += ["", f"## {domain_label}", "", "### Resumo do domínio", "",
                  *_summary_table(built["summaries"][domain]), ""]
        for tactic, members in tactic_groups(catalog_dir, domain):
            tactic_label = i18n.text(translations, "tactics", tactic["id"]) or tactic["id"]
            lines += ["", f"### {tactic_label} ({tactic['id']})", ""]
            for technique in members:
                ident = technique["id"]
                entry = data["state"].get(ident)
                result = data["entries"].get(ident, {})
                counted = indicators.is_counted(ident, data["catalog"])
                lines += _entry_lines(ident, entry, result, translations, counted)
                lines.append("")
    return "\n".join(lines).rstrip() + "\n"
