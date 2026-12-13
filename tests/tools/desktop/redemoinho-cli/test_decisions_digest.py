"""`decisions.harness_digest` (redemoinho_cli/features/decisions/records.py), used by the installer, and the gone subcommand.

The digest is the generated HARNESS.md: only decided harness principles, rules and constraints,
one topic heading and one line per node with its id. Every test reads a temporary state, so the
real `docs/decisions/data/` is only read by the budget test against the current repository.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
sys.path.insert(0, str(ROOT))

from redemoinho_cli.features.decisions import records as decisions  # noqa: E402
from redemoinho_cli.base.i18n import t  # noqa: E402

REDEMOINHO = ROOT / "redemoinho"


def row(identifier, topic, kind, status, text, scope="harness", strength="hard", parent=None):
    return {
        "id": identifier, "topic": topic, "scope": scope, "kind": kind, "status": status,
        "strength": strength, "text": text, "quote": None, "parent": parent,
        "enforced_by": None, "contradicts_hint": None,
    }


class HarnessDigestTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        files = {
            "harness.jsonl": [
                row("har-901", "alpha", "principle", "decided", "Princípio alfa."),
                row("har-902", "alpha", "rule", "decided", "Regra alfa detalhada.",
                    parent="har-901"),
                row("har-903", "fato", "fact", "decided", "Fato fora do digest.",
                    strength=None),
                row("har-904", "pergunta", "question", "open", "Pergunta fora do digest.",
                    strength=None),
                row("har-905", "outro", "rule", "decided", "Regra de outra camada.",
                    scope="arch"),
            ],
            "rules.jsonl": [
                row("rule-901", "beta", "constraint", "decided", "Restrição beta."),
            ],
            "documentation.jsonl": [
                row("doc-901", "gama", "principle", "decided", "Princípio gama."),
            ],
        }
        for name, rows in files.items():
            lines = []
            for number, item in enumerate(rows, 1):
                item["source"] = {"file": name, "lines": f"{number}-{number}"}
                lines.append(json.dumps(item, ensure_ascii=False))
            (self.base / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.decisions = decisions.load_decisions(self.base, root=self.base)

    def test_selects_only_decided_harness_principles_rules_and_constraints(self):
        selected = decisions.harness_decisions(self.decisions)
        self.assertEqual([item.id for item in selected],
                         ["har-901", "har-902", "rule-901", "doc-901"])

    def test_renders_topics_and_one_line_per_node_with_the_id(self):
        text = decisions.render_harness(self.decisions)
        self.assertTrue(text.startswith(t("decisions.digest.title")))
        self.assertIn(t("decisions.digest.notice"), text)
        self.assertIn("docs/decisions/data/", text)
        for topic in ("## alpha", "## beta", "## gama"):
            self.assertIn(topic, text)
        self.assertIn("- `har-901` Princípio alfa.", text)
        self.assertIn("- `har-902` Regra alfa detalhada.", text)
        self.assertIn("- `rule-901` Restrição beta.", text)
        self.assertNotIn("har-903", text)
        self.assertNotIn("har-904", text)
        self.assertNotIn("har-905", text)

    def test_line_breaks_in_the_text_stay_on_one_line(self):
        target = next(item for item in self.decisions if item.id == "har-901")
        target.text = "Primeira linha\nsegunda linha"
        text = decisions.render_harness(self.decisions)
        self.assertIn("- `har-901` Primeira linha segunda linha", text)

    def test_budget_is_respected_with_every_id_kept(self):
        all_decisions = decisions.load_decisions()
        selected = decisions.harness_decisions(all_decisions)
        text = decisions.render_harness(all_decisions, max_bytes=10000)
        self.assertLessEqual(len(text.encode("utf-8")), 10000)
        for item in selected:
            self.assertIn(f"`{item.id}`", text)

    def test_impossible_budget_raises(self):
        with self.assertRaises(decisions.ReviewError) as caught:
            decisions.render_harness(self.decisions, max_bytes=10)
        self.assertEqual(caught.exception.key, "decisions.digest.too_large")

    def test_current_state_is_under_the_public_budget(self):
        text = decisions.harness_digest()
        self.assertLessEqual(len(text.encode("utf-8")), 25_000)
        self.assertIn("# HARNESS.md", text)


class DigestCommandTests(unittest.TestCase):
    def run_cli(self, *args):
        env = dict(os.environ, NO_COLOR="1")
        return subprocess.run([sys.executable, str(REDEMOINHO), "decisions", *args],
                              capture_output=True, text=True, env=env, timeout=60)

    def test_the_digest_subcommand_is_gone_and_context_is_the_agent_reading(self):
        result = self.run_cli("digest")
        self.assertEqual(result.returncode, 2)
        self.assertIn("decisions", result.stderr)
        self.assertNotIn("decisions digest", result.stderr)
        result = self.run_cli("context")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.strip())


if __name__ == "__main__":
    unittest.main()
