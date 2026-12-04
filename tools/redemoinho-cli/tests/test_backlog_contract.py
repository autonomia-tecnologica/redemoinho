"""The session-person contract is tool-agnostic: files and the command line only.

`docs/harness/regras/pendencias.md` and `regras/backlog.md` may name a session tool only inside their
`## Por ferramenta` section; anywhere else the rule would only work for one tool.
"""
import re
import unittest
from pathlib import Path

RULES = Path(__file__).resolve().parents[3] / "docs" / "harness" / "regras"
CONTRACT = (RULES / "pendencias.md", RULES / "backlog.md")
TOOLS = re.compile(r"\b(?:Claude|OpenCode|Codex|SendMessage|Monitor|slash[- ]command)\b", re.I)
SECTION = "## Por ferramenta"


def outside_tool_section(text):
    """The lines of `text` that are not under the `## Por ferramenta` heading."""
    out, inside = [], False
    for number, line in enumerate(text.splitlines(), start=1):
        if line.startswith("## "):
            inside = line.strip() == SECTION
        if not inside:
            out.append((number, line))
    return out


class ContractTest(unittest.TestCase):
    def test_no_tool_name_outside_the_per_tool_section(self):
        for path in CONTRACT:
            bad = [f"{path.name}:{n}: {line}" for n, line in outside_tool_section(path.read_text(encoding="utf-8"))
                   if TOOLS.search(line)]
            self.assertEqual(bad, [], "the contract must not depend on one session tool")

    def test_pending_rules_say_how_each_tool_waits(self):
        text = (RULES / "pendencias.md").read_text(encoding="utf-8")
        section = text[text.index(SECTION):]
        for tool in ("Claude Code", "OpenCode", "Codex"):
            self.assertIn(tool, section)

    def test_planted_tool_name_is_caught(self):
        planted = "## Gatilho\n- a sessão usa o Monitor do Claude\n## Por ferramenta\n- Claude Code: ok\n"
        self.assertEqual([n for n, line in outside_tool_section(planted) if TOOLS.search(line)], [2])


if __name__ == "__main__":
    unittest.main()
