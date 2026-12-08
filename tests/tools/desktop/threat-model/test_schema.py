"""Model file schema and rule grammar, with the fictional example technique T9001."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

import yaml
from helpers import MODEL, STIX, TOOL, deps_text, sha256

from threatmodel import importer
from threatmodel.pins import parse_pins
from threatmodel.rules import referenced_sources, rule_problems
from threatmodel.schema import model_problems, sources_used
from threatmodel.sources import catalog_index
from threatmodel.stix import build_catalog

EXAMPLE = yaml.safe_load((MODEL / "enterprise-attack" / "T9001.yaml").read_text(encoding="utf-8"))
CATALOG = {t["id"]: t for t in build_catalog(json.loads(STIX.read_bytes()), "v20.1")["techniques"]}


def with_entry(index: int, **changes):
    doc = copy.deepcopy(EXAMPLE)
    doc["entries"][index].update(changes)
    return doc


class ModelSchema(unittest.TestCase):
    def test_example_is_valid_against_the_catalog(self):
        self.assertEqual(model_problems(EXAMPLE, CATALOG), [])

    def test_example_is_valid_against_the_written_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            src.mkdir()
            data = STIX.read_bytes()
            (src / "minimal-attack.json").write_bytes(data)
            terms = (TOOL / "attack-terms.txt").read_text(encoding="utf-8")
            importer.run(parse_pins(deps_text(sha256(data))), src, Path(tmp), terms, False)
            index = catalog_index(Path(tmp) / "minimal-attack")
        self.assertEqual(model_problems(EXAMPLE, index), [])

    def test_sources_used(self):
        self.assertEqual(sources_used(EXAMPLE), {"cloudflare-dns"})

    def test_mitigation_must_belong_to_the_technique(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["entries"][0]["mitigations"][0]["id"] = "M9999"
        self.assertIn("M9999 não é mitigação", " ".join(model_problems(doc, CATALOG)))

    def test_data_component_must_detect_the_technique(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["entries"][0]["detection"]["data_components"] = ["DC0001"]
        self.assertIn("não detecta", " ".join(model_problems(doc, CATALOG)))

    def test_every_subtechnique_needs_an_entry(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["entries"].pop()
        self.assertIn("falta T9001.001", " ".join(model_problems(doc, CATALOG)))

    def test_reason_is_state_of_the_translation_catalog(self):
        problems = model_problems(with_entry(0, reason="texto em prosa"), CATALOG)
        self.assertIn("campo desconhecido 'reason'", " ".join(problems))

    def test_pending_takes_no_analysis(self):
        pending = {"id": "T9001.001", "applicability": "pending"}
        doc = copy.deepcopy(EXAMPLE)
        doc["entries"][1] = pending
        self.assertEqual(model_problems(doc, CATALOG), [])
        doc["entries"][1] = {**pending, "mitigations": []}
        self.assertIn("não leva análise", " ".join(model_problems(doc, CATALOG)))

    def test_uncontrollable_stays_out_of_the_count(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["entries"][1]["mitigations"] = EXAMPLE["entries"][0]["mitigations"]
        self.assertIn("não entra na conta", " ".join(model_problems(doc, CATALOG)))

    def test_reduce_only_for_uncontrollable(self):
        doc = with_entry(0, reduce=EXAMPLE["entries"][1]["reduce"])
        self.assertIn("só para uncontrollable", " ".join(model_problems(doc, CATALOG)))

    def test_not_adopted_mitigation_is_boolean_and_has_no_rule(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["entries"][0]["mitigations"][0]["not_adopted"] = True
        self.assertIn("não adotada não tem regra", " ".join(model_problems(doc, CATALOG)))
        doc = copy.deepcopy(EXAMPLE)
        doc["entries"][0]["mitigations"][0] = {"id": "M9001", "not_adopted": "custo alto"}
        self.assertIn("not_adopted: true", " ".join(model_problems(doc, CATALOG)))

    def test_gap_points_to_a_backlog_item(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["entries"][1]["gaps"][0]["backlog"] = "depois"
        self.assertIn("número do item", " ".join(model_problems(doc, CATALOG)))

    def test_decision_is_architect_state_with_reason(self):
        doc = with_entry(0, decision="mitigated", decision_reason="mitigação suficiente")
        self.assertEqual(model_problems(doc), [])
        doc = with_entry(0, decision="talvez", decision_reason="x")
        self.assertIn("decision", " ".join(model_problems(doc)))
        doc = with_entry(0, decision="mitigated", decision_reason="")
        self.assertIn("decision_reason: texto vazio", " ".join(model_problems(doc)))
        doc = with_entry(0, decision_reason="sem decisão")
        self.assertIn("sem 'decision'", " ".join(model_problems(doc)))

    def test_decision_only_on_counted_applicable_entry(self):
        doc = with_entry(0, decision="mitigated", decision_reason="x")
        self.assertIn("decisão é da subtécnica", " ".join(model_problems(doc, CATALOG)))
        doc = with_entry(1, decision="mitigated", decision_reason="x")
        self.assertIn("só de entrada aplicável", " ".join(model_problems(doc, CATALOG)))

    def test_unknown_field_and_foreign_id(self):
        doc = with_entry(0, severity="alta")
        doc["entries"].append({"id": "T9002", "applicability": "pending"})
        text = " ".join(model_problems(doc, CATALOG))
        self.assertIn("campo desconhecido 'severity'", text)
        self.assertIn("T9002 não pertence a T9001", text)

    def test_shape_only_without_catalog(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["entries"][0]["mitigations"][0]["id"] = "M9999"
        self.assertEqual(model_problems(doc), [])


class RuleGrammar(unittest.TestCase):
    def test_reads_only_relative_repo_paths(self):
        for path in ("/etc/passwd", "~/x", "a/../b", "instance/x.yaml",
                     "frameworks/mitre-attack/v20.1/x.json", "tools/desktop/threat-model/catalog/x"):
            with self.subTest(path=path):
                self.assertTrue(rule_problems({"check": "file_exists", "path": path}))

    def test_combinators_and_checks(self):
        rule = {"any": [{"not": {"check": "text_match", "file": "a.conf", "pattern": "x",
                                 "expect": "absent"}},
                        {"check": "required_var", "role": "firewall", "var": "firewall_lan"}]}
        self.assertEqual(rule_problems(rule), [])

    def test_rejects_unknown_check_bad_op_and_regex(self):
        self.assertTrue(rule_problems({"check": "shell", "cmd": "id"}))
        self.assertTrue(rule_problems({"check": "yaml_value", "file": "a.yaml", "key": "a",
                                       "op": "equals"}))
        self.assertTrue(rule_problems({"check": "text_match", "file": "a", "pattern": "(",
                                       "expect": "present"}))
        self.assertTrue(rule_problems({"all": []}))
        self.assertTrue(rule_problems({"all": [{"check": "source", "id": "x"}], "note": "n"}))

    def test_referenced_sources(self):
        rule = {"all": [{"check": "source", "id": "a"},
                        {"not": {"check": "source", "id": "b"}}]}
        self.assertEqual(referenced_sources(rule), {"a", "b"})


if __name__ == "__main__":
    unittest.main()
