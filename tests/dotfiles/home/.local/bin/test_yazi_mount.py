"""Testes da config de plugins do yazi (package.toml e keymap.toml).

Lê os dois TOML com a stdlib: nada de rede, hardware ou TUI. Rode com:
python3 -m unittest discover -s tests/dotfiles/home/.local/bin
"""

from __future__ import annotations

import tomllib
import unittest
from pathlib import Path

YAZI = Path(__file__).resolve().parents[5] / "dotfiles/home/.config/yazi"
PACKAGE = YAZI / "package.toml"
KEYMAP = YAZI / "keymap.toml"


def load(path: Path) -> dict:
    with path.open("rb") as handle:
        return tomllib.load(handle)


def runs(node):
    """Todo valor de chave `run` na árvore do TOML, na ordem em que aparece."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "run":
                yield value
            else:
                yield from runs(value)
    elif isinstance(node, list):
        for item in node:
            yield from runs(item)


class YaziPackageTest(unittest.TestCase):
    """O package.toml fixa a versão do plugin mount que o clone novo baixa."""

    def setUp(self):
        if not PACKAGE.is_file():
            self.fail(f"package.toml ausente em {YAZI}")
        self.data = load(PACKAGE)

    def test_declara_o_plugin_mount(self):
        uses = [dep.get("use") for dep in self.data.get("plugin", {}).get("deps", [])]
        self.assertIn("yazi-rs/plugins:mount", uses)

    def test_rev_e_hash_nao_vazios(self):
        deps = [
            dep
            for dep in self.data.get("plugin", {}).get("deps", [])
            if dep.get("use") == "yazi-rs/plugins:mount"
        ]
        self.assertEqual(len(deps), 1)
        dep = deps[0]
        self.assertTrue(dep.get("rev", "").strip(), "rev vazio")
        self.assertTrue(dep.get("hash", "").strip(), "hash vazio")

    def test_hash_e_hexadecimal(self):
        deps = self.data.get("plugin", {}).get("deps", [])
        for dep in deps:
            with self.subTest(use=dep.get("use")):
                self.assertRegex(dep.get("hash", ""), r"^[0-9a-f]+$")


class YaziKeymapTest(unittest.TestCase):
    """O keymap acrescenta `M` para o plugin mount sem tocar no padrão."""

    def setUp(self):
        if not KEYMAP.is_file():
            self.fail(f"keymap.toml ausente em {YAZI}")
        self.data = load(KEYMAP)

    def test_m_abre_o_plugin_mount(self):
        entries = [
            entry
            for entry in self.data.get("mgr", {}).get("prepend_keymap", [])
            if entry.get("on") == "M"
        ]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].get("run"), "plugin mount")

    def test_nenhum_run_vazio(self):
        for run in runs(self.data):
            self.assertTrue(str(run).strip(), "run vazio no keymap.toml")


class YaziOpenTest(unittest.TestCase):
    """Enter abre texto no micro (com block) e o plugin smart-enter roda sincrono."""

    def test_texto_abre_no_micro_com_block(self):
        data = load(YAZI / "yazi.toml")
        rules = data["open"]["prepend_rules"]
        rule = next(r for r in rules if r.get("mime") == "text/*")
        self.assertEqual(rule["use"][0], "micro")
        opener = data["opener"]["micro"][0]
        self.assertTrue(opener.get("block"))
        self.assertIn("%s", opener["run"])

    def test_smart_enter_e_sync_na_primeira_linha(self):
        # Fora da primeira linha a anotacao e ignorada, `cx` some e o Enter nao faz nada.
        lua = (YAZI / "plugins/smart-enter.yazi/main.lua").read_text().splitlines()
        self.assertEqual(lua[0].strip(), "--- @sync entry")


if __name__ == "__main__":
    unittest.main()
