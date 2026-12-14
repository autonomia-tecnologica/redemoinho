"""Guard the canonical JSONL decision records and their documented contract.

The validator is now a module of the `redemoinho` CLI package (`features/decisions/validate.py`); the
same module backs `redemoinho decisions check|summary|report|open|topic`. The tests here read the
module directly for the shape checks and run the command line once to prove the dispatch.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "decisions" / "data"
CLI_DIR = ROOT / "tools" / "desktop" / "redemoinho-cli"
CLI = CLI_DIR / "redemoinho"
PACKAGE = CLI_DIR / "redemoinho_cli" / "features" / "decisions"
VALIDATOR = PACKAGE / "validate.py"
IMPORTER = PACKAGE / "importer.py"
# The active state is split in these domains; docs/decisions/readme.md says what belongs to each.
DOMAINS = {"constitution.jsonl", "security.jsonl", "architecture.jsonl", "harness.jsonl",
           "layers.jsonl", "brand.jsonl"}

sys.path.insert(0, str(CLI_DIR))

from redemoinho_cli.features.decisions import validate as decisions_validate  # noqa: E402

ROW = {
    "topic": "um-assunto", "scope": "arch", "kind": "rule", "status": "decided",
    "strength": "hard", "text": "A mesma frase.", "quote": None,
    "source": {"file": "ARCH.md", "lines": "1-1"}, "parent": None,
    "enforced_by": None, "contradicts_hint": None,
}


class DecisionRecords(unittest.TestCase):
    def test_records_validate(self):
        _nodes, errors, _warnings = decisions_validate.load(DATA, ROOT)
        self.assertEqual(errors, [], "\n".join(errors))

    def test_cli_check_matches_the_module(self):
        result = subprocess.run(
            [sys.executable, str(CLI), "decisions", "check"],
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 erros", result.stdout)

    def test_records_are_populated_jsonl(self):
        files = sorted(DATA.glob("*.jsonl"))
        self.assertTrue(files, "docs/decisions/data/ has no JSONL files")
        nodes = 0
        for path in files:
            lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
            self.assertTrue(lines, f"{path.name} is empty")
            for line in lines:
                json.loads(line)
            nodes += len(lines)
        self.assertGreaterEqual(nodes, 300, "o estado ativo encolheu além do esperado")

    def test_duplicate_text_in_the_same_topic_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            lines = [json.dumps({**ROW, "id": f"x-00{number}"}) for number in (1, 2)]
            (data / "test.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
            _nodes, errors, _warnings = decisions_validate.load(data, ROOT)
            self.assertTrue(errors)
            self.assertIn("duplicata", " ".join(errors))

    def _load(self, files):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            for name, rows in files.items():
                body = "".join(json.dumps(row) + "\n" for row in rows)
                (data / name).write_text(body, encoding="utf-8")
            _nodes, errors, _warnings = decisions_validate.load(data, ROOT)
            return errors

    def test_parent_may_live_in_another_domain(self):
        errors = self._load({
            "constitution.jsonl": [{**ROW, "id": "x-001", "kind": "principle"}],
            "architecture.jsonl": [{**ROW, "id": "x-002", "text": "Outra.", "parent": "x-001"}],
        })
        self.assertEqual(errors, [])

    def test_missing_parent_is_refused_in_the_whole_state(self):
        errors = self._load({"architecture.jsonl": [{**ROW, "id": "x-002", "parent": "x-009"}]})
        self.assertIn("não existe no estado", " ".join(errors))

    def test_constitution_holds_only_principles(self):
        errors = self._load({"constitution.jsonl": [{**ROW, "id": "x-001"}]})
        self.assertIn("só guarda principle", " ".join(errors))

    def test_constitution_principles_are_roots(self):
        errors = self._load({"constitution.jsonl": [
            {**ROW, "id": "x-001", "kind": "principle"},
            {**ROW, "id": "x-002", "kind": "principle", "text": "Outra.", "parent": "x-001"},
        ]})
        self.assertIn("não tem pai", " ".join(errors))

    def test_the_project_never_hangs_from_the_ai_part(self):
        errors = self._load({
            "harness.jsonl": [{**ROW, "id": "x-001", "kind": "principle"}],
            "architecture.jsonl": [{**ROW, "id": "x-002", "text": "Outra.", "parent": "x-001"}],
        })
        self.assertIn("parte de IA", " ".join(errors))
        errors = self._load({
            "constitution.jsonl": [{**ROW, "id": "x-001", "kind": "principle"}],
            "harness.jsonl": [{**ROW, "id": "x-002", "text": "Outra.", "parent": "x-001"}],
        })
        self.assertEqual(errors, [])

    def test_every_active_node_is_a_decision_under_a_root_principle(self):
        nodes, _errors, _warnings = decisions_validate.load(DATA, ROOT)
        by_id = {node["id"]: node for node in nodes}
        for node in nodes:
            self.assertIn(node["kind"], ("principle", "rule", "constraint"),
                          f"{node['id']} é {node['kind']}: o que não é decisão vai para archive")
            top = node
            while top["parent"] in by_id:
                top = by_id[top["parent"]]
            where = top["_where"].split(":")[0]
            self.assertIn(where, ("constitution.jsonl", "harness.jsonl"),
                          f"{node['id']} não descende da constituição nem da parte de IA")
            self.assertEqual(top["kind"], "principle", f"{node['id']} sobe até {top['id']}")

    def test_merged_from_must_name_archived_ids(self):
        errors = self._load({"architecture.jsonl": [
            {**ROW, "id": "x-001", "merged_from": ["x-002"]},
            {**ROW, "id": "x-002", "text": "Outra."},
        ]})
        self.assertIn("ainda está ativo", " ".join(errors))
        errors = self._load({"architecture.jsonl": [{**ROW, "id": "x-001", "merged_from": "x-002"}]})
        self.assertIn("merged_from precisa", " ".join(errors))

    def test_active_domains_are_the_documented_ones(self):
        names = {path.name for path in DATA.glob("*.jsonl")}
        self.assertEqual(names, DOMAINS)
        readme = (ROOT / "docs" / "decisions" / "readme.md").read_text(encoding="utf-8")
        for name in DOMAINS:
            self.assertIn(f"`{name}`", readme)

    def test_context_leaves_out_braked_rules_and_other_folders(self):
        def render(*args):
            return subprocess.run([sys.executable, str(CLI), "decisions", "context", *args],
                                  capture_output=True, text=True, timeout=120, check=True).stdout

        nodes, _errors, _warnings = decisions_validate.load(DATA, ROOT)
        braked = next(node["id"] for node in nodes if node.get("inject") is False)
        scoped = next(node for node in nodes if node.get("paths") == ["ansible/*"])["id"]
        core, touched, everything = render(), render("--paths", "ansible/site.yml"), render("--all")
        for text, has_braked, has_scoped in ((core, False, False), (touched, False, True),
                                             (everything, True, True)):
            self.assertEqual(f"`{braked}`" in text, has_braked)
            self.assertEqual(f"`{scoped}`" in text, has_scoped)
        for node in nodes:
            if node["kind"] == "principle":
                self.assertNotIn("paths", node, node["id"])
                self.assertIsNot(node.get("inject"), False, node["id"])

    def test_active_state_stays_lean(self):
        reviewed = set()
        for reviews in (ROOT / "docs" / "decisions" / "endorsements.jsonl",
                        ROOT / "instance" / "decisions" / "reviews.jsonl"):
            if not reviews.is_file():
                continue
            for line in reviews.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    reviewed.add(json.loads(line)["decision"])
        nodes = 0
        for path in sorted(DATA.glob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                nodes += 1
                if row["kind"] in ("fact", "question") and not row["enforced_by"]:
                    self.assertIn(row["id"], reviewed,
                                  f"{row['id']} é {row['kind']} sem freio; arquive ou revise")
        self.assertLessEqual(nodes, 700, "o estado ativo passou de 700; arquive o que não é decisão")

    def test_contract_is_explained_at_repository_root(self):
        self.assertTrue((ROOT / "ARCH.md").is_file())
        self.assertTrue((ROOT / "docs" / "decisions" / "readme.md").is_file())

    def test_validator_and_importer_live_inside_the_cli_package(self):
        self.assertTrue(VALIDATOR.is_file(), "features/decisions/validate.py is missing")
        self.assertTrue(IMPORTER.is_file(), "features/decisions/importer.py is missing")
        self.assertFalse((ROOT / "tools" / "decisions").exists(),
                         "the standalone validator folder should be gone")


if __name__ == "__main__":
    unittest.main()
