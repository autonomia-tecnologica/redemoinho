"""Freio de arquitetura do Redemoinho (dívida declarada no `ARCH.md`).

Reprova o que o `arch-format.md` exige: as seções mínimas do `ARCH.md` na ordem,
toda pasta de código citada na seção Camadas e nenhum import de módulo entre
camadas na direção proibida. Também cobra a ficha `ARCH.md` de cada camada, para
o detalhe que saiu da raiz não sumir (). Só `unittest` e stdlib: sem
dependência nova.

Leitura e escrita de arquivo continuam permitidas; o freio olha o import de
módulo, não o caminho. A exceção do `tools/secrets` (ler e escrever
`dotfiles/secrets.enc.yaml`) é acesso por caminho, então não precisa de
allowlist de import.
"""

from __future__ import annotations

import ast
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCH = ROOT / "ARCH.md"

# Títulos exatos, nesta ordem (`~/.local/share/ai-workspace/harness/arch-format.md`).
REQUIRED_SECTIONS = (
    "## Camadas",
    "## Direção de dependência",
    "## Dono único por efeito",
    "## Eventos",
    "## Ciclo de vida do agente",
    "## Adaptadores de agente",
    "## Integração externa",
    "## Config e estado",
    "## Idioma e contratos",
    "## Dívidas conhecidas",
    "## Manutenção",
)

# Pastas de código de topo que precisam aparecer na seção Camadas.
CODE_DIRS = ("apps", "brand", "deps", "dotfiles", "hosts", "services", "tools")

# Fichas de camada: a raiz aponta e o detalhe mora na pasta ().
LAYER_DOCS = ("apps", "brand", "dotfiles", "hosts", "services", "tools")

# Núcleo que toda ficha de camada declara, além das seções próprias.
LAYER_DOC_SECTIONS = (
    "## Responsabilidade",
    "## Proibido",
    "## Donos de efeito",
    "## Caminhos-chave",
)

# Import de módulo proibido por camada, na direção declarada no `ARCH.md`.
FORBIDDEN_IMPORTS = {
    "brand": {"apps", "dotfiles", "hosts", "services", "tools"},
    "apps": {"dotfiles", "tools"},
    "dotfiles": {"apps"},
    "services": {"hosts"},
    "tools": {"apps", "brand", "dotfiles", "services"},
}

# Pasta gerada, ambiente local ou cache: não é código-fonte da camada.
IGNORED_PARTS = {".git", ".venv", "venv", "__pycache__", "build", "dist", "node_modules"}


def section_titles(text: str) -> list[str]:
    """Títulos de nível 2 na ordem em que aparecem."""
    return [line.strip() for line in text.splitlines() if line.startswith("## ")]


def section_body(text: str, title: str) -> str:
    """Corpo de uma seção, até o próximo título de nível 2."""
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == title)
    except StopIteration:
        return ""
    body: list[str] = []
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        body.append(line)
    return "\n".join(body)


def section_problems(text: str) -> list[str]:
    """Seções mínimas ausentes ou fora da ordem."""
    titles = section_titles(text)
    problems = [f"seção ausente: {title}" for title in REQUIRED_SECTIONS if title not in titles]
    present = [title for title in titles if title in REQUIRED_SECTIONS]
    if not problems and present != list(REQUIRED_SECTIONS):
        problems.append(
            "seções fora da ordem: " + " -> ".join(present)
        )
    return problems


def unlisted_code_dirs(text: str) -> list[str]:
    """Pastas de código de topo que não aparecem na seção Camadas."""
    body = section_body(text, "## Camadas")
    return [
        name
        for name in CODE_DIRS
        if not re.search(rf"(?<![\w-]){re.escape(name)}/", body)
    ]


def imported_roots(tree: ast.AST) -> list[tuple[str, int]]:
    """(módulo de topo, linha) dos imports absolutos do arquivo."""
    roots: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.extend((alias.name.split(".")[0], node.lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.append((node.module.split(".")[0], node.lineno))
    return roots


def python_files(folder: Path) -> list[Path]:
    """Arquivos .py da pasta, sem pasta gerada, cache ou ambiente local."""
    if not folder.is_dir():
        return []
    files: list[Path] = []
    for path in sorted(folder.rglob("*.py")):
        relative = path.relative_to(folder)
        if any(part in IGNORED_PARTS for part in relative.parts):
            continue
        files.append(path)
    return files


def import_problems(base: Path) -> list[str]:
    """Imports de módulo na direção proibida entre camadas."""
    problems: list[str] = []
    for layer, forbidden in FORBIDDEN_IMPORTS.items():
        for path in python_files(base / layer):
            relative = path.relative_to(base)
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (OSError, SyntaxError) as exc:
                problems.append(f"{relative}: não parseia ({exc})")
                continue
            for root, line in imported_roots(tree):
                if root in forbidden:
                    problems.append(
                        f"{relative}:{line}: importa `{root}` (proibido em `{layer}/`)"
                    )
    return problems


class ArchitectureDocument(unittest.TestCase):
    """O `ARCH.md` existe, tem as seções mínimas e cobre as pastas de código."""

    def setUp(self):
        if not ARCH.is_file():
            self.fail(f"ARCH.md ausente em {ROOT}")
        self.text = ARCH.read_text(encoding="utf-8")

    def test_required_sections_in_order(self):
        problems = section_problems(self.text)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_code_dirs_listed_in_layers(self):
        missing = unlisted_code_dirs(self.text)
        self.assertEqual(
            missing,
            [],
            "pasta de código fora da seção Camadas: " + ", ".join(missing),
        )


class LayerDocs(unittest.TestCase):
    """Cada camada de código tem a ficha própria com o detalhe que saiu da raiz."""

    def test_layer_docs_exist_with_core_sections(self):
        for layer in LAYER_DOCS:
            path = ROOT / layer / "ARCH.md"
            with self.subTest(layer=layer):
                self.assertTrue(path.is_file(), f"{layer}/ARCH.md ausente")
                text = path.read_text(encoding="utf-8")
                for title in LAYER_DOC_SECTIONS:
                    self.assertIn(title, text, f"{layer}/ARCH.md sem `{title}`")


class LayerImports(unittest.TestCase):
    """Nenhum módulo de camada importa outra na direção proibida."""

    def test_no_forbidden_cross_layer_imports(self):
        problems = import_problems(ROOT)
        self.assertEqual(problems, [], "\n".join(problems))


class BrakeSelfTests(unittest.TestCase):
    """O freio reprova o defeito de propósito: vermelho antes de verde."""

    def test_missing_section_fails(self):
        text = "\n".join(REQUIRED_SECTIONS[1:])
        self.assertTrue(section_problems(text))

    def test_wrong_section_order_fails(self):
        titles = list(REQUIRED_SECTIONS)
        titles[1], titles[2] = titles[2], titles[1]
        self.assertTrue(section_problems("\n".join(titles)))

    def test_unlisted_code_dir_fails(self):
        text = "## Camadas\n\n`apps/` e `deps/arch.txt`\n"
        self.assertIn("brand", unlisted_code_dirs(text))

    def test_cross_layer_import_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "brand").mkdir()
            (base / "brand" / "leak.py").write_text("import tools.cli\n", encoding="utf-8")
            self.assertTrue(import_problems(base))

    def test_allowed_import_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "apps").mkdir()
            (base / "apps" / "ok.py").write_text("import brand\n", encoding="utf-8")
            self.assertEqual(import_problems(base), [])


if __name__ == "__main__":
    unittest.main()
