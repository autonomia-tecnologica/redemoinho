"""Paridade entre as suítes do Makefile e a matriz da CI (só stdlib, sem PyYAML).

`SUITES` e `SUITE_<nome>` no Makefile dizem quais suítes existem e em qual pasta
cada uma roda. A `matrix.suite` de `.github/workflows/ci.yml` tem que listar as
mesmas suítes, com o mesmo `dir:`. A leitura é por texto: o ci.yml é simples o
bastante para isso, e o teste não puxa dependência.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAKEFILE = ROOT / "Makefile"
CI_WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"

SUITES_HEAD = re.compile(r"^SUITES\s*:=\s*\\\s*$")
SUITE_DIR = re.compile(r"^SUITE_([^\s:]+)\s*:=\s*(.*?)\s*$")
TRAILING_COMMENT = re.compile(r"\s+#.*$")
CI_MATRIX_START = re.compile(r"^\s*matrix:\s*$")
CI_STEPS_START = re.compile(r"^\s*steps:\s*$")
CI_NAME = re.compile(r"^\s*-\s*name:\s*(\S+)\s*$")
CI_DIR = re.compile(r"^\s*dir:\s*(\S+)\s*$")


def makefile_suites(text: str) -> dict[str, str | None]:
    """Nome de cada suíte do bloco `SUITES`, com a pasta de `SUITE_<nome>` (None se faltar)."""
    lines = text.splitlines()
    head = next((i for i, line in enumerate(lines) if SUITES_HEAD.match(line)), None)
    if head is None:
        raise ValueError("bloco `SUITES := \\` ausente no Makefile")
    names: list[str] = []
    for line in lines[head + 1 :]:
        stripped = line.strip()
        continued = stripped.endswith("\\")
        token = stripped.rstrip("\\").strip()
        if token:
            names.append(token)
        if not continued:
            break
    dirs: dict[str, str] = {}
    for line in lines:
        match = SUITE_DIR.match(line)
        if match:
            dirs[match.group(1)] = TRAILING_COMMENT.sub("", match.group(2)).strip()
    return {name: dirs.get(name) for name in names}


def ci_matrix(text: str) -> list[tuple[str, str | None]]:
    """Pares (name, dir) da `matrix:` do job de testes, na ordem do arquivo."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if CI_MATRIX_START.match(line)), None)
    if start is None:
        raise ValueError("bloco `matrix:` ausente em ci.yml")
    end = next(
        (i for i in range(start + 1, len(lines)) if CI_STEPS_START.match(lines[i])),
        len(lines),
    )
    pairs: list[list[str | None]] = []
    for line in lines[start + 1 : end]:
        name = CI_NAME.match(line)
        if name:
            pairs.append([name.group(1), None])
            continue
        dir_ = CI_DIR.match(line)
        if dir_ and pairs:
            pairs[-1][1] = dir_.group(1)
    return [(str(name), dir_) for name, dir_ in pairs]


def parity_problems(
    suites: dict[str, str | None], matrix: list[tuple[str, str | None]]
) -> list[str]:
    """Diferença de nomes e de pastas entre o Makefile e a matriz da CI."""
    problems: list[str] = []
    names = [name for name, _ in matrix]
    for name in sorted({n for n in names if names.count(n) > 1}):
        problems.append(f"{name}: duplicada na matriz do CI")
    ci: dict[str, str | None] = {}
    for name, dir_ in matrix:
        ci.setdefault(name, dir_)
    for name in suites:
        if name not in ci:
            problems.append(f"{name}: está em SUITES do Makefile e falta na matriz do CI")
    for name in ci:
        if name not in suites:
            problems.append(f"{name}: está na matriz do CI e falta em SUITES do Makefile")
    for name, make_dir in suites.items():
        if name not in ci:
            continue
        if make_dir is None:
            problems.append(f"{name}: falta SUITE_{name} no Makefile (CI dir={ci[name]!r})")
        elif make_dir != ci[name]:
            problems.append(
                f"{name}: Makefile SUITE_{name}={make_dir!r} diverge da CI dir={ci[name]!r}"
            )
    return problems


FAKE_MAKEFILE = (
    "SUITES := \\\n"
    "\troot \\\n"
    "\tbrand \\\n"
    "\ttools/desktop/redemoinho-cli/web-helper\n"
    "\n"
    "SUITE_root := .\n"
    "SUITE_brand := brand\n"
    "SUITE_tools/desktop/redemoinho-cli/web-helper := tools/desktop/redemoinho-cli/web-helper\n"
)

FAKE_CI = """\
jobs:
  lint:
    steps:
      - name: Lint
        run: make lint
  test:
    name: ${{ matrix.suite.name }}
    strategy:
      matrix:
        suite:
          - name: root
            dir: .
          - name: brand
            dir: brand
          - name: tools/desktop/redemoinho-cli/web-helper
            dir: tools/desktop/redemoinho-cli/web-helper
    steps:
      - name: Unit tests
        run: make test-${{ matrix.suite.name }}
"""


class CiParity(unittest.TestCase):
    """Makefile e matriz da CI listam as mesmas suítes, com as mesmas pastas."""

    def test_makefile_suites_match_ci_matrix(self):
        suites = makefile_suites(MAKEFILE.read_text(encoding="utf-8"))
        matrix = ci_matrix(CI_WORKFLOW.read_text(encoding="utf-8"))
        self.assertTrue(suites, "nenhuma suíte lida do Makefile")
        self.assertTrue(matrix, "nenhuma entrada lida da matriz do CI")
        problems = parity_problems(suites, matrix)
        self.assertEqual(problems, [], "\n".join(problems))


class ParitySelfTests(unittest.TestCase):
    """O teste reprova a divergência de propósito: vermelho antes de verde."""

    def setUp(self):
        self.suites = makefile_suites(FAKE_MAKEFILE)
        self.matrix = ci_matrix(FAKE_CI)

    def test_parsers_read_fake_pair(self):
        self.assertEqual(
            self.suites,
            {"root": ".", "brand": "brand", "tools/desktop/redemoinho-cli/web-helper": "tools/desktop/redemoinho-cli/web-helper"},
        )
        self.assertEqual(
            self.matrix,
            [("root", "."), ("brand", "brand"), ("tools/desktop/redemoinho-cli/web-helper", "tools/desktop/redemoinho-cli/web-helper")],
        )

    def test_clean_pair_passes(self):
        self.assertEqual(parity_problems(self.suites, self.matrix), [])

    def test_suite_missing_in_ci_fails(self):
        matrix = [pair for pair in self.matrix if pair[0] != "tools/desktop/redemoinho-cli/web-helper"]
        problems = parity_problems(self.suites, matrix)
        self.assertEqual(len(problems), 1, "\n".join(problems))
        self.assertIn("tools/desktop/redemoinho-cli/web-helper", problems[0])
        self.assertIn("falta na matriz do CI", problems[0])

    def test_extra_suite_in_ci_fails(self):
        matrix = self.matrix + [("desktop", "desktop")]
        problems = parity_problems(self.suites, matrix)
        self.assertEqual(len(problems), 1, "\n".join(problems))
        self.assertIn("desktop", problems[0])

    def test_dir_mismatch_fails(self):
        matrix = [("root", "."), ("brand", "brand/x"), ("tools/desktop/redemoinho-cli/web-helper", "tools/desktop/redemoinho-cli/web-helper")]
        problems = parity_problems(self.suites, matrix)
        self.assertEqual(len(problems), 1, "\n".join(problems))
        self.assertIn("SUITE_brand", problems[0])
        self.assertIn("brand/x", problems[0])

    def test_missing_suite_dir_in_makefile_fails(self):
        suites = dict(self.suites, brand=None)
        problems = parity_problems(suites, self.matrix)
        self.assertEqual(len(problems), 1, "\n".join(problems))
        self.assertIn("falta SUITE_brand", problems[0])

    def test_duplicate_ci_entry_fails(self):
        matrix = self.matrix + [("root", ".")]
        problems = parity_problems(self.suites, matrix)
        self.assertTrue(any("duplicada" in problem for problem in problems))


if __name__ == "__main__":
    unittest.main()
