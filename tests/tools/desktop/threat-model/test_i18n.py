"""The pt-BR catalog covers every id the report needs; a missing translation fails closed."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import yaml
from helpers import TOOL

from threatmodel import i18n

REAL_I18N = TOOL / "i18n" / "pt-BR.yaml"


def write(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")


class RealCatalog(unittest.TestCase):
    def test_state_and_tactics_are_translated(self):
        translations = i18n.load(REAL_I18N)
        self.assertEqual(i18n.translation_problems(
            TOOL / "catalog", TOOL / "model", translations), [])

    def test_shape_is_valid(self):
        self.assertEqual(i18n.shape_problems(yaml.safe_load(REAL_I18N.read_text(encoding="utf-8"))), [])

    def test_catalog_covers_every_migrated_entry(self):
        translations = i18n.load(REAL_I18N)
        self.assertEqual(len(translations["tactics"]), 27)
        self.assertEqual(len(translations["mitigations"]), 44)
        self.assertEqual(len(translations["entries"]), 831)

    def test_english_catalog_name_is_not_the_translation(self):
        translations = i18n.load(REAL_I18N)
        index = yaml.safe_load(
            (TOOL / "catalog" / "enterprise-attack" / "index.yaml").read_text(encoding="utf-8"))
        english = {tactic["name"] for tactic in index["tactics"]}
        portuguese = {translations["tactics"][tactic["id"]] for tactic in index["tactics"]}
        self.assertFalse(english & portuguese)


class MissingTranslation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.catalog = base / "catalog"
        self.model = base / "model"
        write(self.catalog / "enterprise-attack" / "index.yaml", {
            "tactics": [{"id": "TA9001", "file": "01.yaml"}]})
        write(self.catalog / "enterprise-attack" / "01.yaml", {
            "techniques": [{"id": "T9001"}]})
        write(self.model / "enterprise-attack" / "T9001.yaml", {
            "technique": "T9001", "domain": "enterprise-attack", "entries": [
                {"id": "T9001", "applicability": "applicable", "mitigations": [
                    {"id": "M9001", "not_adopted": True}]}]})

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_tactic_entry_and_mitigation_fail(self):
        translations = {
            "domains": {"enterprise-attack": "Empresarial"},
            "tactics": {},
            "techniques": {},
            "mitigations": {},
            "entries": {},
        }
        problems = i18n.translation_problems(self.catalog, self.model, translations)
        for expected in ("tactics: TA9001 sem tradução", "entries: T9001 sem tradução",
                         "mitigations: M9001 sem tradução"):
            with self.subTest(expected=expected):
                self.assertIn(expected, problems)

    def test_shape_rejects_unknown_section_and_empty_text(self):
        problems = i18n.shape_problems({"tactics": {"TA9001": ""}, "outros": {}})
        self.assertIn("seção desconhecida 'outros'", " ".join(problems))
        self.assertIn("texto vazio", " ".join(problems))


if __name__ == "__main__":
    unittest.main()
