"""Triage coverage: every catalog entry needs a triaged entry in the model.

An entry is triaged when a model file has it with an applicability other than `pending`. The
catalog is the reference: a technique of the catalog without a model entry, or with `pending`,
is an entry without triage. Messages are pt-BR because the person reads them.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import yaml

from .sources import catalog_index


def model_entries(domain_model: Path) -> dict[str, str]:
    """Entry id -> applicability, read from every model file of one domain."""
    found: dict[str, str] = {}
    for path in sorted(domain_model.glob("T*.yaml")) if domain_model.is_dir() else []:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            continue
        for entry in doc.get("entries", []) or []:
            if isinstance(entry, dict) and isinstance(entry.get("id"), str):
                found[entry["id"]] = str(entry.get("applicability"))
    return found


def triage_problems(catalog_dir: Path, model_dir: Path) -> list[str]:
    """Catalog entries without triage, per domain; an empty list means complete triage."""
    problems: list[str] = []
    for domain_dir in sorted(p for p in catalog_dir.iterdir() if p.is_dir()):
        triaged = model_entries(model_dir / domain_dir.name)
        for ident in sorted(catalog_index(domain_dir)):
            state = triaged.get(ident)
            if state is None:
                problems.append(f"{domain_dir.name}: {ident} sem triagem (falta no modelo)")
            elif state == "pending":
                problems.append(f"{domain_dir.name}: {ident} sem triagem (pending)")
    return problems


def triage_counts(catalog_dir: Path, model_dir: Path) -> dict[str, Counter]:
    """Domain -> count per applicability of the catalog entries (`missing` when absent)."""
    counts: dict[str, Counter] = {}
    for domain_dir in sorted(p for p in catalog_dir.iterdir() if p.is_dir()):
        triaged = model_entries(model_dir / domain_dir.name)
        counts[domain_dir.name] = Counter(
            triaged.get(ident, "missing") for ident in catalog_index(domain_dir))
    return counts
