"""Freio leve do padrão de desenvolvimento.

Não roda as ferramentas: confere que a configuração e os alvos existem, para o
`make lint` não sumir numa refatoração. O lint de verdade é o próprio `make lint`;
o detalhe do padrão está em `docs/development.md`.
"""

from __future__ import annotations

import ast
import re
import sys
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEACH = ROOT / "tools" / "desktop" / "redemoinho-cli" / "teach"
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
            "arch/security.txt",
            "arch/teach.txt",
            "arch/vm.txt",
            "pins/circuitpython.txt",
            "pins/lab-images.txt",
            "arch/lab.txt",
            "pins/mitre-attack.txt",
            "pins/ohmyzsh.txt",
            "pins/quickget.txt",
            "python/cad.txt",
            "python/teach.txt",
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

    def test_each_python_dependency_has_an_exact_version(self):
        for path in sorted((ROOT / "deps" / "python").glob("*.txt")):
            for line in path.read_text(encoding="utf-8").splitlines():
                item = line.strip()
                if not item or item.startswith("#"):
                    continue
                with self.subTest(file=path.name, item=item):
                    self.assertRegex(item, r"^[A-Za-z0-9_.-]+==[A-Za-z0-9_.+-]+$")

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


# Distribution names whose import name differs from the package name.
PACKAGE_MODULES = {
    "pillow": "PIL",
    "pyyaml": "yaml",
}


def _module_key(name: str) -> str:
    return re.sub(r"[-_.]+", "", name).lower()


def declared_python_modules() -> set[str]:
    """Import names covered by the Python packages declared under deps/."""
    declared: set[str] = set()
    for path in sorted((ROOT / "deps").rglob("*.txt")):
        ecosystem = path.parent.name
        for line in path.read_text(encoding="utf-8").splitlines():
            item = line.strip()
            if not item or item.startswith("#"):
                continue
            if ecosystem == "arch":
                if item == "python" or not item.startswith("python-"):
                    continue
                distribution = item.removeprefix("python-")
            elif ecosystem == "python":
                distribution = re.split(r"[<>=!~\[;\s]", item, maxsplit=1)[0]
            else:
                continue
            module = PACKAGE_MODULES.get(_module_key(distribution), distribution)
            declared.add(_module_key(module))
    return declared


def python_imports(text: str) -> set[str]:
    """Top-level modules imported by Python source, including embedded Python scripts."""
    tree = ast.parse(text)
    roots: set[str] = set()
    scripts: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and "import " in node.value
        ):
            scripts.append(node.value)
    for script in scripts:
        try:
            embedded = ast.parse(script)
        except SyntaxError:
            continue
        for node in ast.walk(embedded):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                roots.add(node.module.split(".")[0])
    return roots


def teach_local_modules() -> set[str]:
    names = {path.stem for path in TEACH.rglob("*.py")}
    names.update(path.parent.name for path in TEACH.rglob("*.py"))
    return names


def undeclared_imports(
    sources: dict[str, str],
    declared: set[str],
    local: set[str],
) -> list[str]:
    """Third-party imports in Python sources that deps/ does not declare."""
    problems: list[str] = []
    for name, text in sorted(sources.items()):
        for module in sorted(python_imports(text)):
            if module in sys.stdlib_module_names or module in local:
                continue
            if _module_key(module) in declared:
                continue
            problems.append(f"{name}: importa `{module}` sem declarar em deps/")
    return problems


class DependencyUse(unittest.TestCase):
    """Third-party Python imports in teach are declared under deps/."""

    def test_teach_uses_only_declared_python_dependencies(self):
        sources = {
            path.relative_to(ROOT).as_posix(): path.read_text(encoding="utf-8")
            for path in sorted(TEACH.rglob("*.py"))
            if "__pycache__" not in path.parts
        }
        problems = undeclared_imports(sources, declared_python_modules(), teach_local_modules())
        self.assertEqual(problems, [], "\n".join(problems))

    def test_faster_whisper_is_declared(self):
        self.assertIn(_module_key("faster_whisper"), declared_python_modules())

    def test_undeclared_import_is_reproved(self):
        problems = undeclared_imports({"x.py": "import faster_whisper\n"}, set(), set())
        self.assertEqual(len(problems), 1, "\n".join(problems))
        self.assertIn("faster_whisper", problems[0])
        declared = {_module_key("faster_whisper")}
        self.assertEqual(
            undeclared_imports({"x.py": "import faster_whisper\n"}, declared, set()),
            [],
        )

    def test_import_in_embedded_script_is_reproved(self):
        source = 'SCRIPT = """\nfrom faster_whisper import WhisperModel\n"""\n'
        problems = undeclared_imports({"x.py": source}, set(), set())
        self.assertEqual(len(problems), 1, "\n".join(problems))
        self.assertIn("faster_whisper", problems[0])


if __name__ == "__main__":
    unittest.main()
