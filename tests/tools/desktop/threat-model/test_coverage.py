"""Triage coverage: a catalog entry without triage fails, in the fixture and in the repo."""

from __future__ import annotations

import tempfile
import unittest
from collections import Counter
from pathlib import Path

import yaml
from helpers import TOOL

from threatmodel.coverage import triage_counts, triage_problems

CATALOG_FILE = {"techniques": [
    {"id": "T9001", "name": "a"},
    {"id": "T9001.001", "name": "b", "parent": "T9001"},
    {"id": "T9004", "name": "c"},
]}


def write(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")


class Coverage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.catalog, self.model = base / "catalog", base / "model"
        write(self.catalog / "enterprise-attack" / "01-initial-access.yaml", CATALOG_FILE)
        write(self.catalog / "enterprise-attack" / "index.yaml", {"techniques": []})
        write(self.model / "enterprise-attack" / "T9001.yaml", {
            "technique": "T9001", "domain": "enterprise-attack", "entries": [
                {"id": "T9001", "applicability": "applicable", "reason": "r"},
                {"id": "T9001.001", "applicability": "pending"},
            ]})

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_and_pending_entries_fail(self):
        self.assertEqual(triage_problems(self.catalog, self.model), [
            "enterprise-attack: T9001.001 sem triagem (pending)",
            "enterprise-attack: T9004 sem triagem (falta no modelo)",
        ])

    def test_complete_triage_passes_and_counts(self):
        doc = yaml.safe_load((self.model / "enterprise-attack" / "T9001.yaml").read_text())
        doc["entries"][1] = {"id": "T9001.001", "applicability": "uncontrollable", "reason": "r"}
        write(self.model / "enterprise-attack" / "T9001.yaml", doc)
        write(self.model / "enterprise-attack" / "T9004.yaml", {
            "technique": "T9004", "domain": "enterprise-attack",
            "entries": [{"id": "T9004", "applicability": "not_applicable", "reason": "r"}]})
        self.assertEqual(triage_problems(self.catalog, self.model), [])
        counts = triage_counts(self.catalog, self.model)["enterprise-attack"]
        self.assertEqual(dict(counts), {"applicable": 1, "uncontrollable": 1, "not_applicable": 1})


class RepoTriage(unittest.TestCase):
    """The versioned model triages every entry of the versioned catalog."""

    def test_every_catalog_entry_is_triaged(self):
        catalog, model = TOOL / "catalog", TOOL / "model"
        if not catalog.is_dir():
            self.skipTest("catálogo ainda não importado")
        problems = triage_problems(catalog, model)
        self.assertFalse(problems, f"{len(problems)} entradas sem triagem: {problems[:5]}")

    def test_triage_counts_are_preserved_after_the_state_migration(self):
        catalog, model = TOOL / "catalog", TOOL / "model"
        if not catalog.is_dir():
            self.skipTest("catálogo ainda não importado")
        counts = triage_counts(catalog, model)
        combined = Counter()
        for domain in counts.values():
            combined.update(domain)
        self.assertEqual(
            {state: combined[state] for state in ("applicable", "not_applicable", "uncontrollable")},
            {"applicable": 529, "not_applicable": 202, "uncontrollable": 100},
        )
        self.assertEqual(sum(combined.values()), 831)


if __name__ == "__main__":
    unittest.main()
