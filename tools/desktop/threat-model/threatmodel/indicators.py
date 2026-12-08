"""Counting unit and the two indicators of the threat model.

The unit is the subtechnique; a parent technique only counts when it has no subtechnique, because
the technique is taken as the set of its subtechniques (architect decision). The mitigated
percentage reads the architect decision recorded in the state; the code never decides that an
entry is mitigated. No percentage is published while any unit is still pending triage.
"""

from __future__ import annotations

from typing import Any

from .schema import CatalogIndex

METRICS = (
    "units", "applicable", "pending", "missing", "defined", "mitigated",
    "risk_accepted", "to_review", "uncontrollable", "not_applicable",
)


def counting_units(catalog: CatalogIndex) -> list[str]:
    """Ids that count one each: every subtechnique, plus a parent with no subtechnique."""
    ids = set(catalog)
    subtechniques = {ident for ident in ids if "." in ident}
    parents = ids - subtechniques
    with_subtechniques = {
        parent for parent in parents
        if any(sub.startswith(parent + ".") for sub in subtechniques)
    }
    return sorted(subtechniques | (parents - with_subtechniques))


def is_counted(ident: str, catalog: CatalogIndex) -> bool:
    """Whether an entry id is a counting unit (used by the report and the evaluator)."""
    return ident in counting_units(catalog)


def _defined(evaluation: dict[str, Any] | None, ident: str) -> bool:
    value = (evaluation or {}).get(ident, False)
    if isinstance(value, dict):
        return bool(value.get("defined"))
    return bool(value)


def summary(
    catalog: CatalogIndex,
    entries: dict[str, dict[str, Any]],
    evaluation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Counts and percentages of one domain.

    `entries` is the state of the domain; `evaluation` maps entry id to the evaluator result (a
    mapping with `defined`, or a bool). Percentages are `None` while a unit is pending or missing
    from the state, as the architect decided.
    """
    counts = {metric: 0 for metric in METRICS}
    for ident in counting_units(catalog):
        counts["units"] += 1
        entry = entries.get(ident)
        if entry is None:
            counts["missing"] += 1
            counts["pending"] += 1
            continue
        applicability = entry.get("applicability")
        if applicability == "pending" or applicability not in {
            "applicable", "not_applicable", "uncontrollable",
        }:
            counts["pending"] += 1
            continue
        if applicability == "not_applicable":
            counts["not_applicable"] += 1
            continue
        if applicability == "uncontrollable":
            counts["uncontrollable"] += 1
            continue
        counts["applicable"] += 1
        if _defined(evaluation, ident):
            counts["defined"] += 1
        decision = entry.get("decision")
        if decision == "mitigated":
            counts["mitigated"] += 1
        elif decision == "risk_accepted":
            counts["risk_accepted"] += 1
        else:
            counts["to_review"] += 1
    complete = counts["pending"] == 0 and counts["missing"] == 0
    counts["defined_percent"] = (
        round(100 * counts["defined"] / counts["applicable"], 1)
        if complete and counts["applicable"] else None
    )
    counts["mitigated_percent"] = (
        round(100 * counts["mitigated"] / counts["applicable"], 1)
        if complete and counts["applicable"] else None
    )
    return counts


def total(summaries: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Sum the counts of the domains and recompute the percentages over the total."""
    combined = {metric: 0 for metric in METRICS}
    for counts in summaries.values():
        for metric in METRICS:
            combined[metric] += counts[metric]
    complete = combined["pending"] == 0 and combined["missing"] == 0
    combined["defined_percent"] = (
        round(100 * combined["defined"] / combined["applicable"], 1)
        if complete and combined["applicable"] else None
    )
    combined["mitigated_percent"] = (
        round(100 * combined["mitigated"] / combined["applicable"], 1)
        if complete and combined["applicable"] else None
    )
    return combined
