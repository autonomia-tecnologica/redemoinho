"""The pt-BR report is rendered from state and translations, deterministic and free of English."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import yaml
from helpers import I18N, MODEL, STIX, STATE, TOOL, deps_text, sha256

from threatmodel import i18n, importer, report
from threatmodel.pins import parse_pins


class Report(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.catalog = self.base / "catalog"
        source = self.base / "src"
        source.mkdir()
        data = STIX.read_bytes()
        (source / "minimal-attack.json").write_bytes(data)
        terms = (TOOL / "attack-terms.txt").read_text(encoding="utf-8")
        importer.run(parse_pins(deps_text(sha256(data))), source, self.catalog, terms, False)
        (self.catalog / "minimal-attack").rename(self.catalog / "enterprise-attack")
        self.model = self.base / "model"
        (self.model / "enterprise-attack").mkdir(parents=True)
        doc = yaml.safe_load((MODEL / "enterprise-attack" / "T9001.yaml").read_text(encoding="utf-8"))
        # Turn the subtechnique into an applicable counting unit without a decision.
        doc["entries"][1] = {"id": "T9001.001", "applicability": "applicable"}
        (self.model / "enterprise-attack" / "T9001.yaml").write_text(
            yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
        self.sources = self.base / "sources.yaml"
        self.sources.write_text(yaml.safe_dump({"sources": [
            {"id": "cloudflare-dns", "description": "d", "status": "undefined"},
            {"id": "service-catalog", "description": "d", "status": "defined",
             "paths": ["ansible/files/desktop/services.yaml"]},
        ]}, allow_unicode=True), encoding="utf-8")
        self.translations = i18n.load(I18N)

    def tearDown(self):
        self.tmp.cleanup()

    def render(self) -> str:
        return report.render(STATE, self.catalog, self.model, self.sources, self.translations)

    def test_report_is_deterministic(self):
        self.assertEqual(self.render(), self.render())

    def test_report_is_pt_br_and_shows_the_review_queue(self):
        text = self.render()
        for expected in ("Modelo de ameaça", "Empresarial", "Acesso inicial de teste",
                         "o serviço exposto pela VPS é alcançável da internet", "a revisar",
                         "estado definido", "decisão"):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)

    def test_english_attack_content_does_not_appear(self):
        text = self.render()
        for name in ("Initial Access", "Execution", "Fixture", "Pre-compromise"):
            with self.subTest(name=name):
                self.assertNotIn(name, text)

    def test_report_is_generated_from_the_state_and_the_catalog(self):
        problems = i18n.translation_problems(self.catalog, self.model, self.translations)
        self.assertEqual(problems, [])
        self.translations["entries"].pop("T9001.001")
        problems = i18n.translation_problems(self.catalog, self.model, self.translations)
        self.assertIn("entries: T9001.001 sem tradução", problems)


if __name__ == "__main__":
    unittest.main()
