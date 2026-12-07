"""The state evaluator reads only versioned files, reports evidence and never marks mitigated."""

from __future__ import annotations

import json
import unittest

import yaml
from helpers import STATE

from threatmodel.evaluator import evaluate_domain, evaluate_entry, evaluate_rule
from threatmodel.indicators import summary

SOURCES = {"cloudflare-dns": "undefined", "service-catalog": "defined"}
MODEL = yaml.safe_load((STATE / "T9002.yaml").read_text(encoding="utf-8"))
ENTRIES = {entry["id"]: entry for entry in MODEL["entries"]}
CATALOG = {
    "T9002": {"id": "T9002"},
    "T9002.001": {"id": "T9002.001", "parent": "T9002"},
    "T9002.002": {"id": "T9002.002", "parent": "T9002"},
}


class Evaluator(unittest.TestCase):
    def test_all_checks_pass_with_evidence(self):
        result = evaluate_entry(ENTRIES["T9002"], STATE, SOURCES)
        self.assertTrue(result["defined"])
        self.assertTrue(result["detectable"])
        self.assertEqual(result["mitigation_evidence"], ["M9001"])
        self.assertEqual(result["gaps"], [])
        self.assertTrue(result["evidence"])

    def test_missing_key_is_a_gap_and_does_not_define_state(self):
        result = evaluate_entry(ENTRIES["T9002.001"], STATE, SOURCES)
        self.assertFalse(result["defined"])
        self.assertEqual(result["mitigation_evidence"], [])
        gaps = result["gaps"]
        self.assertEqual(gaps[0]["file"], "ansible/files/desktop/services.yaml")
        self.assertEqual(gaps[0]["key"], "services[*].missing")

    def test_undefined_source_does_not_define_state(self):
        result = evaluate_entry(ENTRIES["T9002.002"], STATE, SOURCES)
        self.assertFalse(result["defined"])
        self.assertFalse(result["detectable"])
        self.assertEqual(result["gaps"][0]["source"], "undefined-source")

    def test_undefined_source_in_inventory_is_not_evaluable(self):
        rule = {"check": "source", "id": "cloudflare-dns"}
        result = evaluate_rule(rule, STATE, SOURCES)
        self.assertFalse(result.evaluable)
        self.assertEqual(result.gaps[0]["source"], "cloudflare-dns")

    def test_entry_without_rule_is_a_gap_and_never_mitigated(self):
        result = evaluate_entry({"id": "T9002", "applicability": "applicable"}, STATE, SOURCES)
        self.assertFalse(result["defined"])
        self.assertEqual(result["gaps"][0]["kind"], "analysis")
        self.assertNotIn("mitigated", result)
        self.assertEqual(result["decision"], "to_review")

    def test_architect_decision_is_only_echoed(self):
        entry = {"id": "T9002", "applicability": "applicable",
                 "decision": "mitigated", "decision_reason": "suficiente"}
        result = evaluate_entry(entry, STATE, SOURCES)
        self.assertEqual(result["decision"], "mitigated")
        self.assertNotIn("mitigated", result)

    def test_json_output_is_identical_in_two_runs(self):
        first = json.dumps(evaluate_domain(ENTRIES, STATE, SOURCES), ensure_ascii=False,
                           indent=2, sort_keys=True)
        second = json.dumps(evaluate_domain(ENTRIES, STATE, SOURCES), ensure_ascii=False,
                            indent=2, sort_keys=True)
        self.assertEqual(first, second)

    def test_percentages_follow_the_subtechnique_count(self):
        evaluation = evaluate_domain(ENTRIES, STATE, SOURCES)
        counts = summary(CATALOG, ENTRIES, evaluation)
        self.assertEqual(counts["units"], 2)
        self.assertEqual(counts["applicable"], 2)
        self.assertEqual(counts["defined"], 0)
        self.assertEqual(counts["mitigated"], 0)
        self.assertEqual(counts["to_review"], 2)
        self.assertEqual(counts["defined_percent"], 0.0)
        self.assertEqual(counts["mitigated_percent"], 0.0)


if __name__ == "__main__":
    unittest.main()
