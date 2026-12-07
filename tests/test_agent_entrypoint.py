"""Freio: o entrypoint dos agentes mora no AGENTS.md e o CLAUDE.md só aponta para ele.

Claude Code e Codex precisam chegar no mesmo lugar. O AGENTS.md é esse lugar e só
direciona (README e HARNESS.md instalado); o CLAUDE.md existe porque o Claude Code o exige e não
carrega instrução própria.
"""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = "docs/decisions/data"


class AgentEntrypoint(unittest.TestCase):
    def test_agents_md_direciona_para_readme_e_harness(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("README.md", text)
        self.assertIn(DECISIONS, text)
        self.assertIn("validate.py --check", text)

    def test_claude_md_aponta_apenas_para_agents_md(self):
        text = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("AGENTS.md", text)
        self.assertNotIn("HARNESS.md", text)


if __name__ == "__main__":
    unittest.main()
