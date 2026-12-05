"""Inventory of state sources (`state-sources.yaml`) and the catalog index for validation.

A state source is a place in the repository where the defined state of the network lives
(an Ansible role, the service catalog, the tailnet ACL...). `defined` and `partial` sources point
to versioned paths that must exist; `undefined` ones name state the repo does not define yet,
which is a gap: a rule that depends on it cannot count as defined state.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from .rules import SOURCE_ID, path_problems
from .schema import CatalogIndex

STATUS = {"defined", "partial", "undefined"}
SOURCE_KEYS = {"id", "description", "status", "paths", "backlog", "note"}
TACTIC_FILE = re.compile(r"^\d{2}-[a-z-]+\.yaml$")


def sources_problems(doc: Any, root: Path | None = None) -> list[str]:
    """Problems of the inventory; with `root`, also checks that every path exists."""
    if not isinstance(doc, dict) or not isinstance(doc.get("sources"), list):
        return ["state-sources: mapa com a lista 'sources'"]
    problems: list[str] = []
    seen: set[str] = set()
    for index, item in enumerate(doc["sources"]):
        where = f"sources[{index}]"
        if not isinstance(item, dict):
            problems.append(f"{where}: mapa")
            continue
        problems += [f"{where}: campo desconhecido {k!r}" for k in sorted(set(item) - SOURCE_KEYS)]
        ident = str(item.get("id", ""))
        if not SOURCE_ID.match(ident):
            problems.append(f"{where}.id: kebab-case")
        elif ident in seen:
            problems.append(f"{where}.id: {ident} repetido")
        seen.add(ident)
        if not (isinstance(item.get("description"), str) and item["description"].strip()):
            problems.append(f"{where}.description: texto vazio")
        status = item.get("status")
        if status not in STATUS:
            problems.append(f"{where}.status: {', '.join(sorted(STATUS))}")
            continue
        paths = item.get("paths", [])
        if status == "undefined":
            if paths:
                problems.append(f"{where}: estado indefinido não tem caminho")
            backlog = item.get("backlog")
            if backlog is not None and not (isinstance(backlog, int) and backlog > 0):
                problems.append(f"{where}.backlog: número do item ou ausente (a criar)")
            continue
        if not isinstance(paths, list) or not paths:
            problems.append(f"{where}.paths: lista não vazia")
            continue
        for path in paths:
            found = path_problems(f"{where}.paths", path)
            if not found and root is not None and not any(root.glob(path)):
                found = [f"{where}.paths: {path} não existe no repo"]
            problems += found
    return problems


def source_ids(doc: dict) -> dict[str, str]:
    """Source id -> status."""
    return {str(item["id"]): str(item["status"]) for item in doc.get("sources", [])}


def catalog_index(domain_dir: Path) -> CatalogIndex:
    """Entry id -> catalog entry, read from the tactic files of one domain."""
    index: CatalogIndex = {}
    for path in sorted(domain_dir.glob("*.yaml")):
        if not TACTIC_FILE.match(path.name):
            continue
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        for entry in data.get("techniques", []):
            index[entry["id"]] = entry
    return index
