"""Tests for the generic administrative-command rule (backlog ).

The rule is a category, not a tool: the written harness never names an elevation program, and the
deterministic brake denies the category through the `admin` list in `harness/enforced.yaml`.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent.parent
HARNESS = REPO / "docs" / "harness"
RULES_PATH = HARNESS / "enforced.yaml"
BASH = "/bin/bash" if Path("/bin/bash").exists() else "bash"
TOOL_NAMES = re.compile(r"pkexec|polkit|kdialog|zenity|\bsudo\b", re.IGNORECASE)

sys.path.insert(0, str(ROOT / "security"))
import gate  # noqa: E402


def read_rules():
    document = gate.yaml_loads(RULES_PATH.read_text(encoding="utf-8"))
    return next(item for item in document["itens"] if item.get("id") == "F03"), document


def rule_files():
    docs = REPO / "docs" / "tools" / "ai-workspace"
    files = [HARNESS / "HARNESS.md", HARNESS / "README.md",
             HARNESS / "ORIGEM.md", docs / "README.md", docs / "SECURITY.md",
             ROOT / "install.sh", ROOT / "remove.sh", ROOT / "bin" / "workspace"]
    files.extend(sorted((HARNESS / "regras").glob("*.md")))
    files.extend(sorted((ROOT / "i18n").glob("*")))
    files.extend(sorted((REPO / "docs" / "tools" / "ai-workspace" / "docs" / "pt_BR").glob("*.md")))
    files.extend(sorted((ROOT / "src").rglob("*.py")))
    return [path for path in files if path.is_file()]


class AdminRuleTest(unittest.TestCase):
    def test_f03_is_a_category_without_a_tool_name(self):
        item, _document = read_rules()
        self.assertEqual(item["status"], "decidida")
        self.assertEqual(item["tipo"], "deny")
        self.assertEqual(item["alvo"], "Bash")
        self.assertEqual(item["padrao"], "@admin")
        self.assertEqual(item["falha"], "fechar")
        self.assertIsNone(TOOL_NAMES.search(item["regra"]))
        self.assertIsNone(TOOL_NAMES.search(item["acao"]))

    def test_render_resolves_admin_from_the_list_data(self):
        item, document = read_rules()
        admin = document["listas"]["admin"]
        self.assertTrue(admin)
        deny = gate.deny_entries(document)
        for pattern in admin:
            self.assertIn(gate._tool_glob("Bash", pattern), deny)
        self.assertNotIn("@admin", deny)

    def test_admin_list_is_the_only_source_of_the_category(self):
        document = {
            "itens": [{"id": "F03", "tipo": "deny", "alvo": "Bash", "padrao": "@example"}],
            "listas": {"example": ["one *", "two *"]},
        }
        self.assertEqual(gate.deny_entries(document), ["Bash(one:*)", "Bash(two:*)"])

    def test_workspace_privileged_is_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, HOME=tmp, WS_STATE=tmp)
            result = subprocess.run([BASH, str(ROOT / "bin" / "workspace"), "privileged", "true"],
                                    env=env, capture_output=True, text=True, check=False,
                                    timeout=60)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_written_rules_never_name_a_tool(self):
        for path in rule_files():
            with self.subTest(path=path.relative_to(REPO)):
                match = TOOL_NAMES.search(path.read_text(encoding="utf-8"))
                self.assertIsNone(match, f"{path.relative_to(REPO)}: {match.group(0) if match else ''}")

    def test_committed_settings_keep_the_admin_deny(self):
        settings = json.loads((ROOT / "security" / "settings.json").read_text(encoding="utf-8"))
        deny = settings["permissions"]["deny"]
        _item, document = read_rules()
        for pattern in document["listas"]["admin"]:
            self.assertIn(gate._tool_glob("Bash", pattern), deny)


if __name__ == "__main__":
    unittest.main()
