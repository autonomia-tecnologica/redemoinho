"""Guard the canonical JSONL decision records and their documented contract."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "decisions" / "data"
VALIDATOR = ROOT / "tools" / "decisions" / "validate.py"


class DecisionRecords(unittest.TestCase):
    def test_records_validate(self):
        self.assertTrue(VALIDATOR.is_file(), "tools/decisions/validate.py is missing")
        result = subprocess.run(
            [sys.executable, "-I", str(VALIDATOR), "--check", str(DATA)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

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
        self.assertGreaterEqual(nodes, 400, "o estado ativo encolheu além do esperado")

    def test_duplicate_text_in_the_same_topic_is_refused(self):
        row = {
            "topic": "um-assunto", "scope": "arch", "kind": "rule", "status": "decided",
            "strength": "hard", "text": "A mesma frase.", "quote": None,
            "source": {"file": "ARCH.md", "lines": "1-1"}, "parent": None,
            "enforced_by": None, "contradicts_hint": None,
        }
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            lines = [json.dumps({**row, "id": f"x-00{number}"}) for number in (1, 2)]
            (data / "test.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-I", str(VALIDATOR), "--check", str(data)],
                capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("duplicata", result.stdout + result.stderr)

    def test_active_state_stays_lean(self):
        reviews = ROOT / "docs" / "decisions" / "reviews.jsonl"
        reviewed = set()
        if reviews.is_file():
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

    def test_only_the_contract_node_cites_the_old_markdown_file(self):
        for path in sorted(DATA.glob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                if row["id"] == "arch-001":
                    continue
                for field in ("text", "quote", "contradicts_hint"):
                    self.assertNotIn("ARCH.md", row.get(field) or "",
                                     f"{row['id']} cita ARCH.md em {field}")

    def test_contract_is_explained_at_repository_root(self):
        self.assertTrue((ROOT / "ARCH.md").is_file())
        self.assertTrue((ROOT / "docs" / "decisions" / "readme.md").is_file())


if __name__ == "__main__":
    unittest.main()
