"""Counting by subtechnique and the two indicators (architect decisions 428/430)."""

from __future__ import annotations

import unittest

from threatmodel.indicators import counting_units, is_counted, summary, total


def catalog():
    return {
        "T1001": {"id": "T1001", "mitigations": [], "data_components": []},
        "T1001.001": {"id": "T1001.001", "parent": "T1001"},
        "T1001.002": {"id": "T1001.002", "parent": "T1001"},
        "T1002": {"id": "T1002"},
    }


def entries():
    return {
        "T1001": {"id": "T1001", "applicability": "applicable"},
        "T1001.001": {"id": "T1001.001", "applicability": "applicable",
                      "decision": "mitigated", "decision_reason": "suficiente"},
        "T1001.002": {"id": "T1001.002", "applicability": "applicable"},
        "T1002": {"id": "T1002", "applicability": "applicable",
                  "decision": "risk_accepted", "decision_reason": "aceito"},
    }


class Counting(unittest.TestCase):
    def test_parent_counts_only_without_subtechnique(self):
        self.assertEqual(counting_units(catalog()),
                         ["T1001.001", "T1001.002", "T1002"])
        self.assertFalse(is_counted("T1001", catalog()))
        self.assertTrue(is_counted("T1002", catalog()))


class Indicators(unittest.TestCase):
    def test_mitigated_comes_only_from_the_architect_decision(self):
        counts = summary(catalog(), entries(), {"T1001.001": {"defined": True}})
        self.assertEqual(counts["units"], 3)
        self.assertEqual(counts["applicable"], 3)
        self.assertEqual(counts["defined"], 1)
        self.assertEqual(counts["mitigated"], 1)
        self.assertEqual(counts["risk_accepted"], 1)
        self.assertEqual(counts["to_review"], 1)
        self.assertEqual(counts["defined_percent"], 33.3)
        self.assertEqual(counts["mitigated_percent"], 33.3)

    def test_pending_triage_hides_the_percentages(self):
        state = entries()
        state["T1001.002"]["applicability"] = "pending"
        counts = summary(catalog(), state, {"T1001.001": True})
        self.assertEqual(counts["pending"], 1)
        self.assertIsNone(counts["defined_percent"])
        self.assertIsNone(counts["mitigated_percent"])

    def test_missing_entry_counts_as_pending(self):
        state = entries()
        del state["T1002"]
        counts = summary(catalog(), state, {"T1001.001": True})
        self.assertEqual(counts["missing"], 1)
        self.assertIsNone(counts["defined_percent"])

    def test_total_sums_domains_and_keeps_percentages(self):
        first = summary(catalog(), entries(), {"T1001.001": True})
        second = {
            "units": 1, "applicable": 1, "pending": 0, "missing": 0, "defined": 1,
            "mitigated": 1, "risk_accepted": 0, "to_review": 0, "uncontrollable": 0,
            "not_applicable": 0, "defined_percent": 100.0, "mitigated_percent": 100.0,
        }
        combined = total({"a": first, "b": second})
        self.assertEqual(combined["applicable"], 4)
        self.assertEqual(combined["defined"], 2)
        self.assertEqual(combined["defined_percent"], 50.0)
        self.assertEqual(combined["mitigated_percent"], 50.0)


if __name__ == "__main__":
    unittest.main()
