"""Freio leve do padrão de desenvolvimento.

Não roda as ferramentas: confere que a configuração e os alvos existem, para o
`make lint` não sumir numa refatoração. O lint de verdade é o próprio `make lint`;
o detalhe do padrão está em `docs/development.md`.
"""

from __future__ import annotations

import re
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANGUAGES = (
    "Python",
    "Shell",
    "Java (legado)",
    "JavaScript",
    "Lua",
    "Kotlin",
    "Rust",
    "Markdown",
    "Config (JSON, YAML, TOML, INI, XML)",
)


class DevelopmentStandard(unittest.TestCase):
    def test_config_files_exist(self):
        for name in (".editorconfig", "ruff.toml", ".shellcheckrc", "docs/development.md"):
            with self.subTest(name=name):
                self.assertTrue((ROOT / name).is_file(), name)

    def test_ruff_has_line_length_and_target(self):
        config = tomllib.loads((ROOT / "ruff.toml").read_text(encoding="utf-8"))
        self.assertEqual(config["line-length"], 100)
        self.assertTrue(str(config["target-version"]).startswith("py"))

    def test_shellcheck_defaults_to_bash_with_severity(self):
        text = (ROOT / ".shellcheckrc").read_text(encoding="utf-8")
        self.assertIn("shell=bash", text)
        self.assertIn("severity=warning", text)

    def test_dev_dependencies_are_listed(self):
        lines = (ROOT / "deps/arch/dev.txt").read_text(encoding="utf-8").splitlines()
        tools = {
            line.strip()
            for line in lines
            if line.strip() and not line.lstrip().startswith("#")
        }
        self.assertEqual(tools, {"ruff", "mypy", "shellcheck", "aspell", "aspell-en"})

    def test_dependency_files_are_per_ecosystem(self):
        expected = {
            "arch/android.txt",
            "arch/core.txt",
            "arch/dev.txt",
            "arch/lab.txt",
            "arch/security.txt",
            "arch/vm.txt",
            "pins/lab-images.txt",
            "pins/mitre-attack.txt",
            "pins/ohmyzsh.txt",
            "pins/quickget.txt",
            "python/cad.txt",
        }
        found = {
            path.relative_to(ROOT / "deps").as_posix()
            for path in (ROOT / "deps").rglob("*.txt")
        }
        self.assertEqual(found, expected)

    def test_every_dependency_says_what_it_is_for(self):
        """Owner's rule: external code enters only approved and declared with its purpose, so every
        package line in deps/ has a comment line right above it."""
        missing = []
        for path in sorted((ROOT / "deps").rglob("*.txt")):
            previous = ""
            for line in path.read_text(encoding="utf-8").splitlines():
                text = line.strip()
                if text and not text.startswith("#") and not previous.startswith("#"):
                    missing.append(f"{path.relative_to(ROOT / 'deps')}: {text}")
                previous = text
        self.assertEqual(missing, [], "package without a purpose comment above it")

    def test_each_dependency_appears_only_once(self):
        """deps/ is by ecosystem: a package (or pin) is declared in exactly one file."""
        seen = {}
        duplicated = []
        for path in sorted((ROOT / "deps").rglob("*.txt")):
            for line in path.read_text(encoding="utf-8").splitlines():
                item = line.strip()
                if not item or item.startswith("#"):
                    continue
                if item in seen:
                    duplicated.append(f"{item}: {seen[item]} e {path}")
                else:
                    seen[item] = path
        self.assertEqual(duplicated, [], "dependency declared in more than one file")

    def test_make_has_lint_target(self):
        makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
        self.assertRegex(makefile, r"(?m)^lint:")
        self.assertRegex(makefile, r"(?m)^\.PHONY:.*\blint\b")
        for tool in ("ruff", "shellcheck", "mypy"):
            self.assertIn(tool, makefile)

    def test_make_deps_reads_the_core_file(self):
        makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
        self.assertIn("DEPS_FILE ?= deps/arch/core.txt", makefile)

    def test_ci_runs_lint_before_tests(self):
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertIn("make lint", ci)
        self.assertIn("make test-", ci)
        self.assertIn("deps/arch/dev.txt", ci)
        self.assertRegex(ci, r"(?m)^\s+needs: lint$")

    def test_every_language_has_a_row(self):
        text = (ROOT / "docs/development.md").read_text(encoding="utf-8")
        for language in LANGUAGES:
            with self.subTest(language=language):
                self.assertIn(f"| {language} |", text)

    def test_docs_index_points_to_development(self):
        text = (ROOT / "docs/index.md").read_text(encoding="utf-8")
        self.assertIn("(development.md)", text)

    def test_editorconfig_covers_code_and_docs(self):
        text = (ROOT / ".editorconfig").read_text(encoding="utf-8")
        self.assertIn("root = true", text)
        for pattern in ("*.{py,pyi}", "*.{sh,bash}", "*.{md,markdown}", "*.xml"):
            with self.subTest(pattern=pattern):
                self.assertIn(pattern, text)
        self.assertGreaterEqual(len(re.findall(r"max_line_length = 100", text)), 8)


if __name__ == "__main__":
    unittest.main()
