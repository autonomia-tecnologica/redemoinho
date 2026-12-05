"""Schema of a state file: one file per parent technique, `model/<domain>/<Txxxx>.yaml`.

The file holds state, not prose: the triage, the analysis ids and rules and the architect decision
(`mitigated` or `risk_accepted`, with the recorded reason). The pt-BR text the architect reads is
rendered from `i18n/<language>.yaml` by id. Name, tactics and platforms are not repeated: they
come from the catalog by id. Messages are pt-BR because the person reads them; an empty list
means the file is valid.
"""

from __future__ import annotations

import re
from typing import Any

from .rules import referenced_sources, rule_problems

DOMAINS = {"enterprise-attack", "mobile-attack"}
APPLICABILITY = {"applicable", "not_applicable", "uncontrollable", "pending"}
TECHNIQUE = re.compile(r"^T\d{4}$")
ENTRY_ID = re.compile(r"^T\d{4}(?:\.\d{3})?$")
MITIGATION = re.compile(r"^M\d{4}$")
COMPONENT = re.compile(r"^DC\d{4}$")

TOP_KEYS = {"technique", "domain", "entries"}
ENTRY_KEYS = {
    "id", "applicability", "decision", "decision_reason", "protectable",
    "mitigations", "detection", "reduce", "gaps",
}
MITIGATION_KEYS = {"id", "rule", "not_adopted"}
DETECTION_KEYS = {"data_components", "rule"}
REDUCE_KEYS = {"rule"}
GAP_KEYS = {"source", "backlog"}
DECISIONS = {"mitigated", "risk_accepted"}

# Catalog view the validator needs: entry id -> {"mitigations": [...], "data_components": [...]}.
CatalogIndex = dict[str, dict[str, Any]]


def _unknown(where: str, item: dict, allowed: set[str]) -> list[str]:
    return [f"{where}: campo desconhecido {key!r}" for key in sorted(set(item) - allowed)]


def _text(where: str, value: Any) -> list[str]:
    return [] if isinstance(value, str) and value.strip() else [f"{where}: texto vazio"]


def _mitigations(where: str, items: Any, known: set[str] | None) -> list[str]:
    if not isinstance(items, list):
        return [f"{where}: lista"]
    problems: list[str] = []
    for index, item in enumerate(items):
        at = f"{where}[{index}]"
        if not isinstance(item, dict):
            problems.append(f"{at}: mapa")
            continue
        problems += _unknown(at, item, MITIGATION_KEYS)
        ident = item.get("id")
        if not (isinstance(ident, str) and MITIGATION.match(ident)):
            problems.append(f"{at}: id de mitigação no formato M1234")
        elif known is not None and ident not in known:
            problems.append(f"{at}: {ident} não é mitigação desta técnica no ATT&CK")
        if "not_adopted" in item:
            if item["not_adopted"] is not True:
                problems.append(f"{at}.not_adopted: true")
            if "rule" in item:
                problems.append(f"{at}: mitigação não adotada não tem regra")
        else:
            problems += rule_problems(item.get("rule"), f"{at}.rule")
    return problems


def _detection(where: str, item: Any, known: set[str] | None) -> list[str]:
    if not isinstance(item, dict):
        return [f"{where}: mapa"]
    problems = _unknown(where, item, DETECTION_KEYS)
    components = item.get("data_components")
    if not isinstance(components, list) or not components:
        problems.append(f"{where}.data_components: lista não vazia")
    else:
        for comp in components:
            if not (isinstance(comp, str) and COMPONENT.match(comp)):
                problems.append(f"{where}.data_components: {comp!r} fora do formato DC1234")
            elif known is not None and comp not in known:
                problems.append(f"{where}.data_components: {comp} não detecta esta técnica")
    problems += rule_problems(item.get("rule"), f"{where}.rule")
    return problems


def _gaps(where: str, items: Any) -> list[str]:
    if not isinstance(items, list) or not items:
        return [f"{where}: lista não vazia"]
    problems: list[str] = []
    for index, gap in enumerate(items):
        at = f"{where}[{index}]"
        if not isinstance(gap, dict):
            problems.append(f"{at}: mapa")
            continue
        problems += _unknown(at, gap, GAP_KEYS)
        problems += _text(f"{at}.source", gap.get("source"))
        backlog = gap.get("backlog")
        if not (isinstance(backlog, int) and not isinstance(backlog, bool) and backlog > 0):
            problems.append(f"{at}.backlog: número do item do backlog que define o estado")
    return problems


def entry_problems(where: str, entry: dict, catalog: CatalogIndex | None) -> list[str]:
    problems = _unknown(where, entry, ENTRY_KEYS)
    ident = entry.get("id")
    info = catalog.get(ident) if catalog is not None and isinstance(ident, str) else None
    if catalog is not None and info is None:
        problems.append(f"{where}: {ident} não existe no catálogo")
    state = entry.get("applicability")
    if state not in APPLICABILITY:
        return problems + [f"{where}.applicability: {', '.join(sorted(APPLICABILITY))}"]
    analysed = {"mitigations", "detection", "protectable", "gaps"} & set(entry)
    if state in {"not_applicable", "pending"} and (analysed or "reduce" in entry):
        problems.append(f"{where}: {state} não leva análise nem regra")
    if state == "applicable" and "reduce" in entry:
        problems.append(f"{where}: 'reduce' é só para uncontrollable")
    if state == "uncontrollable" and ({"mitigations", "detection"} & set(entry)):
        problems.append(f"{where}: uncontrollable não entra na conta; use 'reduce'")
    if "protectable" in entry and not isinstance(entry["protectable"], bool):
        problems.append(f"{where}.protectable: true ou false")
    decision = entry.get("decision")
    if decision is not None:
        if decision not in DECISIONS:
            problems.append(f"{where}.decision: {', '.join(sorted(DECISIONS))}")
        if state != "applicable":
            problems.append(f"{where}: decisão é só de entrada aplicável")
        problems += _text(f"{where}.decision_reason", entry.get("decision_reason"))
        if catalog is not None and isinstance(ident, str) and any(
            other.startswith(ident + ".") for other in catalog
        ):
            problems.append(f"{where}: decisão é da subtécnica, não da técnica-mãe")
    elif "decision_reason" in entry:
        problems.append(f"{where}.decision_reason: sem 'decision'")
    if "mitigations" in entry:
        known = set(info["mitigations"]) if info else None
        problems += _mitigations(f"{where}.mitigations", entry["mitigations"], known)
    if "detection" in entry:
        known = set(info["data_components"]) if info else None
        problems += _detection(f"{where}.detection", entry["detection"], known)
    if "reduce" in entry:
        items = entry["reduce"]
        if not isinstance(items, list) or not items:
            problems.append(f"{where}.reduce: lista não vazia")
        else:
            for index, item in enumerate(items):
                at = f"{where}.reduce[{index}]"
                if not isinstance(item, dict):
                    problems.append(f"{at}: mapa")
                    continue
                problems += _unknown(at, item, REDUCE_KEYS)
                problems += rule_problems(item.get("rule"), f"{at}.rule")
    if "gaps" in entry:
        problems += _gaps(f"{where}.gaps", entry["gaps"])
    return problems


def model_problems(doc: Any, catalog: CatalogIndex | None = None) -> list[str]:
    """Problems of one model file. Without `catalog`, only the shape is checked."""
    if not isinstance(doc, dict):
        return ["o arquivo precisa ser um mapa"]
    problems = _unknown("raiz", doc, TOP_KEYS)
    technique = doc.get("technique")
    if not (isinstance(technique, str) and TECHNIQUE.match(technique)):
        return problems + ["technique: id de técnica-mãe no formato T1234"]
    if doc.get("domain") not in DOMAINS:
        problems.append(f"domain: {', '.join(sorted(DOMAINS))}")
    entries = doc.get("entries")
    if not isinstance(entries, list) or not entries:
        return problems + ["entries: lista não vazia"]
    seen: list[str] = []
    for index, entry in enumerate(entries):
        where = f"entries[{index}]"
        if not isinstance(entry, dict):
            problems.append(f"{where}: mapa")
            continue
        ident = entry.get("id")
        if not (isinstance(ident, str) and ENTRY_ID.match(ident)):
            problems.append(f"{where}.id: formato T1234 ou T1234.001")
            continue
        if ident.split(".")[0] != technique:
            problems.append(f"{where}.id: {ident} não pertence a {technique}")
        if ident in seen:
            problems.append(f"{where}.id: {ident} repetido")
        seen.append(ident)
        problems += entry_problems(where, entry, catalog)
    if technique not in seen:
        problems.append(f"entries: falta a própria técnica {technique}")
    if catalog is not None:
        family = sorted(i for i in catalog if i.split(".")[0] == technique)
        problems += [f"entries: falta {ident} (subtécnica do catálogo)"
                     for ident in family if ident not in seen]
    return problems


def sources_used(doc: dict) -> set[str]:
    """State source ids referenced anywhere in a model file."""
    found: set[str] = set()
    for entry in doc.get("entries", []):
        for item in entry.get("mitigations", []) + entry.get("reduce", []):
            found |= referenced_sources(item.get("rule"))
        found |= referenced_sources(entry.get("detection", {}).get("rule"))
        found |= {gap.get("source") for gap in entry.get("gaps", [])}
    return found
