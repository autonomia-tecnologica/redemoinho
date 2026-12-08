"""Freio: o entrypoint dos agentes e a entrada de arquitetura da raiz.

Claude Code, Codex e OpenCode precisam chegar no mesmo lugar. O AGENTS.md é esse lugar e manda ler
MANIFESTO.md e ARCH.md, com o trabalho estruturado pelo `redemoinho backlog`. O CLAUDE.md existe
porque o Claude Code o exige e não carrega instrução própria.
"""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = "docs/decisions/data"


class AgentEntrypoint(unittest.TestCase):
    def test_agents_md_manda_ler_manifesto_e_arch(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("MANIFESTO.md", text)
        self.assertIn("ARCH.md", text)
        self.assertIn("README.md", text)
        self.assertLess(text.index("MANIFESTO.md"), text.index("ARCH.md"))

    def test_agents_md_estrutura_o_trabalho_pelo_backlog_e_decisoes(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("redemoinho backlog", text)
        self.assertIn(DECISIONS, text)
        self.assertIn("redemoinho decisions summary", text)
        self.assertIn("redemoinho decisions check", text)

    def test_claude_md_aponta_apenas_para_agents_md(self):
        text = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("AGENTS.md", text)
        self.assertNotIn("HARNESS.md", text)


class ArchitectureEntry(unittest.TestCase):
    def test_arch_md_resume_arquitetura_e_seguranca(self):
        text = (ROOT / "ARCH.md").read_text(encoding="utf-8")
        for section in ("## Camadas", "## Segurança", "## Sessão de IA e harness"):
            self.assertIn(section, text)
        self.assertIn("redemoinho backlog", text)

    def test_arch_md_manda_o_detalhe_para_docs(self):
        text = (ROOT / "ARCH.md").read_text(encoding="utf-8")
        self.assertIn("docs/architecture.md", text)


if __name__ == "__main__":
    unittest.main()
