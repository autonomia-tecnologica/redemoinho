"""Freio de arquitetura da quebra do `make_theme.py`.

Cobra a direção das dependências: a entrada é fina, cada plataforma tem um
módulo que só devolve texto/bytes e nenhum gerador importa outro gerador, só o
núcleo. Os módulos de plataforma não escrevem arquivo.
"""
from __future__ import annotations

import ast
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BRAND = ROOT / "apps" / "brand-generator"
sys.path.insert(0, str(BRAND))

from theme import core  # noqa: E402

ENTRY = BRAND / "theme" / "make_theme.py"
THEME = BRAND / "theme"

# Um módulo por plataforma da lista do aceite.
PLATFORMS = (
    "sway", "swaylock", "waybar", "ghostty", "gtk", "kde", "qt", "vlc", "firefox",
    "rofi", "wofi", "yazi", "dunst", "claude", "web", "android",
    "wallpaper", "preview",
)

# Partes privadas de uma plataforma: módulos que só ela importa para dividir um
# gerador grande. Não são plataformas (não entram em PLATFORMS) e não podem ser
# usados por outra plataforma.
PLATFORM_PARTS = {
    "gtk": {".gtk3", ".gtk4", ".gtk_base"},
}

# Biblioteca padrão permitida nos geradores (nenhuma dependência nova).
STDLIB = {"__future__", "json"}

# Escritas proibidas no gerador: ele devolve texto/bytes; quem escreve é o núcleo.
WRITE_CALLS = {"open", "write_text", "write_bytes", "write_files", "mkdir"}


def tree_of(path: pathlib.Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def imported_modules(tree: ast.Module) -> list[str]:
    """Módulos importados, com o prefixo relativo quando houver."""
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            prefix = "." * node.level
            modules.append(prefix + (node.module or ""))
    return modules


def called_names(tree: ast.Module) -> set[str]:
    """Nomes de função chamados, como `write_text` em `path.write_text(...)`."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                names.add(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                names.add(node.func.attr)
    return names


class EntryPointTests(unittest.TestCase):
    def test_entry_point_has_only_the_cli(self):
        functions = {
            node.name for node in ast.walk(tree_of(ENTRY))
            if isinstance(node, ast.FunctionDef)
        }
        self.assertEqual(functions, {"main"})
        self.assertLessEqual(len(ENTRY.read_text(encoding="utf-8").splitlines()), 130)


class PlatformTests(unittest.TestCase):
    def test_every_platform_has_its_module(self):
        for name in PLATFORMS:
            with self.subTest(module=name):
                self.assertTrue((THEME / f"{name}.py").is_file())

    def test_no_platform_imports_another_platform(self):
        for name in PLATFORMS:
            path = THEME / f"{name}.py"
            modules = imported_modules(tree_of(path))
            with self.subTest(module=name):
                for imported in modules:
                    target = imported.lstrip(".")
                    self.assertNotIn(target, PLATFORMS,
                                     f"{path.name} importa o gerador `{target}`")

    def test_platform_depends_only_on_core(self):
        for name in PLATFORMS:
            path = THEME / f"{name}.py"
            modules = imported_modules(tree_of(path))
            allowed = {".core"} | PLATFORM_PARTS.get(name, set())
            with self.subTest(module=name):
                self.assertIn(".core", modules, f"{path.name} não importa o núcleo")
                for imported in modules:
                    if imported in STDLIB:
                        continue
                    self.assertIn(imported, allowed,
                                  f"{path.name} importa `{imported}` fora do núcleo")

    def test_platform_parts_depend_only_on_core(self):
        for parts in PLATFORM_PARTS.values():
            for part in parts:
                path = THEME / f"{part.lstrip('.')}.py"
                with self.subTest(module=part):
                    for imported in imported_modules(tree_of(path)):
                        if imported in STDLIB:
                            continue
                        self.assertEqual(imported, ".core",
                                         f"{path.name} importa `{imported}` fora do núcleo")

    def test_platform_does_not_write_files(self):
        paths = [THEME / f"{name}.py" for name in PLATFORMS]
        paths += [
            THEME / f"{part.lstrip('.')}.py"
            for parts in PLATFORM_PARTS.values()
            for part in parts
        ]
        for path in paths:
            calls = called_names(tree_of(path))
            with self.subTest(module=path.name):
                self.assertEqual(calls & WRITE_CALLS, set(),
                                 f"{path.name} escreve arquivo; só devolve texto/bytes")


class CoreTests(unittest.TestCase):
    def test_core_does_not_import_a_platform(self):
        modules = imported_modules(tree_of(THEME / "core.py"))
        self.assertFalse({module.lstrip(".") for module in modules} & set(PLATFORMS))

    def test_highlight_is_a_canonical_name(self):
        tokens = core.load_tokens(ROOT / "brand" / "tokens.json")
        self.assertIn("highlight", core.CANONICAL_NAMES)
        self.assertEqual(core.canonical(tokens, "highlight"),
                         tokens["theme"]["dark"]["accent"])

    def test_tokens_are_validated(self):
        with self.assertRaises(ValueError):
            core.validate_tokens({"version": 2})


if __name__ == "__main__":
    unittest.main()
