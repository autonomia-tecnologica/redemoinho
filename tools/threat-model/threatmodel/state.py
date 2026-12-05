"""State of the threat model: YAML files under `model/<domain>/T1234.yaml`.

The state carries ids, enums, rules and the architect decision, never the pt-BR analysis text:
the text the architect reads lives in `i18n/<language>.yaml`, keyed by the ATT&CK id, and the
report is rendered by `report.py`. One file per parent technique, as the validator expects.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterator

import yaml


def load_doc(path: Path) -> dict[str, Any]:
    """YAML mapping of one state file (an empty mapping for a non-mapping file)."""
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    return doc if isinstance(doc, dict) else {}


def domain_dirs(model_dir: Path) -> list[Path]:
    """Representation directories of the model, sorted by name."""
    return sorted(path for path in model_dir.iterdir() if path.is_dir()) if model_dir.is_dir() else []


def state_files(model_dir: Path, domain: str | None = None) -> list[Path]:
    """State files of one domain, or of every domain, sorted by path."""
    base = model_dir / domain if domain else model_dir
    pattern = "T*.yaml" if domain else "*/T*.yaml"
    return sorted(base.glob(pattern)) if base.is_dir() else []


def iter_entries(model_dir: Path, domain: str | None = None) -> Iterator[tuple[str, dict[str, Any]]]:
    """`(domain, entry)` for every entry, in file and file order."""
    for path in state_files(model_dir, domain):
        doc = load_doc(path)
        for entry in doc.get("entries", []) or []:
            if isinstance(entry, dict) and isinstance(entry.get("id"), str):
                yield path.parent.name, entry


def load_domain(model_dir: Path, domain: str) -> dict[str, dict[str, Any]]:
    """Entry id -> entry of one domain."""
    found: dict[str, dict[str, Any]] = {}
    for path in state_files(model_dir, domain):
        for entry in load_doc(path).get("entries", []) or []:
            if isinstance(entry, dict) and isinstance(entry.get("id"), str):
                found[entry["id"]] = entry
    return found


def load_state(model_dir: Path) -> dict[str, dict[str, dict[str, Any]]]:
    """Domain -> (entry id -> entry) of the whole model."""
    return {path.name: load_domain(model_dir, path.name) for path in domain_dirs(model_dir)}


def decisions(entries: dict[str, dict[str, Any]]) -> dict[str, str]:
    """Entry id -> architect decision (`mitigated`, `risk_accepted` or `to_review`)."""
    found: dict[str, str] = {}
    for ident, entry in entries.items():
        decision = entry.get("decision")
        found[ident] = decision if decision in {"mitigated", "risk_accepted"} else "to_review"
    return found
