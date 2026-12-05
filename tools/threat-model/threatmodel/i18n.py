"""pt-BR translation catalog keyed by ATT&CK id.

The state never carries the text the architect reads; the report joins the state with this
catalog. A state or catalog id without a translation is a problem (the report would have to show
English ATT&CK content), so the test suite and the report command fail closed on it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .state import load_domain

SECTIONS = ("domains", "tactics", "techniques", "mitigations", "entries")


def load(path: Path) -> dict[str, dict[str, str]]:
    """Section -> (id -> pt-BR text); an absent section is empty."""
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        return {}
    loaded: dict[str, dict[str, str]] = {}
    for section in SECTIONS:
        values = doc.get(section, {}) or {}
        if isinstance(values, dict):
            loaded[section] = {
                str(ident): text for ident, text in values.items() if isinstance(text, str)
            }
    return loaded


def text(translations: dict[str, dict[str, str]], section: str, ident: str) -> str | None:
    """pt-BR text of an id, or `None` when it is not translated."""
    return translations.get(section, {}).get(ident)


def tactic_ids(catalog_dir: Path, domain: str) -> list[str]:
    """Tactic ids of one domain, in matrix order."""
    index = yaml.safe_load((catalog_dir / domain / "index.yaml").read_text(encoding="utf-8"))
    return [tactic["id"] for tactic in index.get("tactics", [])]


def required_ids(catalog_dir: Path, model_dir: Path) -> dict[str, set[str]]:
    """Ids the report needs translated, by section."""
    required: dict[str, set[str]] = {section: set() for section in SECTIONS}
    for domain_dir in sorted(p for p in catalog_dir.iterdir() if p.is_dir()):
        domain = domain_dir.name
        required["domains"].add(domain)
        required["tactics"].update(tactic_ids(catalog_dir, domain))
        for entry in load_domain(model_dir, domain).values():
            ident = entry.get("id")
            if isinstance(ident, str):
                required["entries"].add(ident)
            for mitigation in entry.get("mitigations", []) or []:
                if isinstance(mitigation, dict) and isinstance(mitigation.get("id"), str):
                    required["mitigations"].add(mitigation["id"])
    return required


def translation_problems(catalog_dir: Path, model_dir: Path, translations: dict[str, dict[str, str]]) -> list[str]:
    """Ids without a translation, in a stable order; empty means the catalog covers the state."""
    problems: list[str] = []
    for section, ids in required_ids(catalog_dir, model_dir).items():
        for ident in sorted(ids):
            if text(translations, section, ident) is None:
                problems.append(f"{section}: {ident} sem tradução")
    return problems


def shape_problems(doc: Any) -> list[str]:
    """Problems of the catalog shape (sections of id -> non-empty text)."""
    if not isinstance(doc, dict):
        return ["i18n: mapa com as seções de tradução"]
    problems: list[str] = []
    for key in sorted(set(doc) - set(SECTIONS)):
        problems.append(f"i18n: seção desconhecida {key!r}")
    for section in SECTIONS:
        values = doc.get(section, {})
        if not isinstance(values, dict):
            problems.append(f"i18n.{section}: mapa de id para texto")
            continue
        for ident, value in values.items():
            if not isinstance(value, str) or not value.strip():
                problems.append(f"i18n.{section}.{ident}: texto vazio")
    return problems
