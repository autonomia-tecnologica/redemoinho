"""Guard the canonical JSONL decision records and their documented contract."""

from __future__ import annotations

import json
import subprocess
import sys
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
        self.assertGreaterEqual(nodes, 1000, "decision extraction shrank unexpectedly")

    def test_only_the_contract_node_cites_the_old_markdown_file(self):
        for path in sorted(DATA.glob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                if row["id"] == "arq-001":
                    continue
                for field in ("text", "quote", "contradicts_hint"):
                    self.assertNotIn("ARCH.md", row.get(field) or "",
                                     f"{row['id']} cita ARCH.md em {field}")

    def test_contract_is_explained_at_repository_root(self):
        self.assertTrue((ROOT / "ARCH.md").is_file())
        self.assertTrue((ROOT / "docs" / "decisions" / "readme.md").is_file())


if __name__ == "__main__":
    unittest.main()
