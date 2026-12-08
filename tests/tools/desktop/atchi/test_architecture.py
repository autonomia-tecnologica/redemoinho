"""O freio de arquitetura: as regras de `architecture.md`, lidas por AST.

`architecture.md` declara as camadas, a direção das dependências, o dono de cada efeito e
o que pode falar com a rede. Até aqui isso valia só por revisão; este arquivo
transforma cada promessa em prova sobre o código que viaja:

- `architecture.md` existe e tem as seções mínimas;
- nenhum módulo de `atchi/` importa `release` ou `tests`;
- a direção entre as camadas não se inverte;
- `urllib` só aparece em `core/jev.py`;
- a escrita crua de arquivo só acontece na allowlist: o espelho das dívidas.

A allowlist não é uma licença para esquecer: fechar uma dívida tira a linha de
`architecture.md` e a entrada daqui no mesmo commit.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "atchi"
PRODUCT = ROOT / "atchi"
ARCH = ROOT.parents[2] / "docs" / "tools" / "atchi" / "architecture.md"

# As seções que `architecture.md` precisa ter. O título e o nível são a interface: um
# leitor procura por eles, e o freio não adivinha um sinônimo.
SECTIONS = (
    "## Camadas",
    "## Direção de dependência",
    "## Dono único por efeito",
    "## Eventos",
    "## UI",
    "## Ciclo de vida de sessão",
    "## Adaptadores de agente",
    "## Config e estado",
    "## Idioma e contratos",
    "## Dívidas conhecidas",
    "## Manutenção",
)

# `urllib` é a porta da rede, e o Jev é o único que a atravessa.
NETWORK_OWNER = PRODUCT / "core" / "jev.py"

# As exceções de escrita crua, espelhando as dívidas de `architecture.md`.
RAW_WRITES = {
    PRODUCT / "core" / "io.py",   # a própria porta atômica
    PRODUCT / "core" / "boot.py",  # a nota de boas-vindas, antes de haver pasta
}

# A direção entre as camadas: quem não pode importar quem.
FORBIDDEN = {
    "core": ("ui", "nlu", "files"),
    "data": ("ui", "nlu", "files"),
    "i18n": ("core", "data", "ui", "nlu", "files"),
    "files": ("ui", "nlu", "data"),
    "nlu": ("ui",),
}

# As dívidas declaradas: um módulo pode importar a camada que a tabela acima
# proíbe, e o motivo está em `architecture.md`.
DEBT = {
    (PRODUCT / "core" / "assist.py", "nlu"),
    (PRODUCT / "core" / "jev.py", "nlu"),
    (PRODUCT / "core" / "search.py", "files"),
    (PRODUCT / "nlu" / "__init__.py", "core"),  # import local, `assist`
}


def modules() -> list[Path]:
    """Todo módulo de produção: a suíte não é o produto."""
    return sorted(
        path
        for path in PRODUCT.rglob("*.py")
        if "tests" not in path.parts and "__pycache__" not in path.parts
    )


def imports(path: Path) -> set[str]:
    """Os módulos `atchi.*` que `path` importa, pelo nome absoluto."""
    found: set[str] = set()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("atchi"):
                    found.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.startswith("atchi"):
                found.add(node.module)
    return found


def layer(path: Path) -> str | None:
    """A camada de um módulo de `atchi/`, ou `None` para a raiz do pacote."""
    relative = path.relative_to(PRODUCT)
    return relative.parts[0] if len(relative.parts) > 1 else None


class TheDocument(unittest.TestCase):
    def test_arch_md_exists_and_carries_the_minimum_sections(self):
        self.assertTrue(ARCH.is_file(), "architecture.md is missing")
        text = ARCH.read_text(encoding="utf-8")
        for section in SECTIONS:
            with self.subTest(section=section):
                self.assertIn(section, text)


class TheDirection(unittest.TestCase):
    def test_no_product_module_imports_release_or_tests(self):
        for path in modules():
            with self.subTest(module=path.relative_to(ROOT)):
                found = imports(path)
                self.assertNotIn("release", found)
                self.assertFalse(
                    [name for name in found if name.startswith("atchi.tests")],
                    "produto importando a suíte",
                )

    def test_a_layer_never_imports_the_forbidden_ones(self):
        for path in modules():
            current = layer(path)
            if current not in FORBIDDEN:
                continue
            for name in imports(path):
                parts = name.split(".")
                target = parts[1] if len(parts) > 1 else ""
                if target in FORBIDDEN[current] and (path, target) not in DEBT:
                    with self.subTest(module=path.relative_to(ROOT), imports=name):
                        self.fail(
                            f"{path.relative_to(ROOT)} importa {name}, e a camada "
                            f"{current} não pode importar {target}"
                        )


class TheNetwork(unittest.TestCase):
    def test_only_jev_names_urllib(self):
        for path in modules():
            if path == NETWORK_OWNER:
                continue
            source = path.read_text(encoding="utf-8")
            with self.subTest(module=path.relative_to(ROOT)):
                self.assertNotIn("urllib", source)
                self.assertNotIn("socket", source)


class TheRawWrite(unittest.TestCase):
    def test_a_raw_write_only_happens_in_the_allowlist(self):
        for path in modules():
            if path in RAW_WRITES:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                name = getattr(node.func, "attr", getattr(node.func, "id", ""))
                writes = name in ("write_text", "write_bytes")
                if name == "open":
                    mode = node.args[1] if len(node.args) > 1 else next(
                        (kw.value for kw in node.keywords if kw.arg == "mode"), None
                    )
                    writes = isinstance(mode, ast.Constant) and any(
                        flag in str(mode.value) for flag in ("w", "a", "x", "+")
                    )
                if writes:
                    with self.subTest(module=path.relative_to(ROOT), line=node.lineno):
                        self.fail(
                            f"{path.relative_to(ROOT)}:{node.lineno} escreve "
                            f"arquivo fora de `core/io.py`"
                        )


if __name__ == "__main__":
    unittest.main()
