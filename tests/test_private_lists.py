"""Freio: lista de falso positivo do corretor não vai ao repo público.

`hiddenFalsePositives` guarda frases de textos da pessoa. Ele mora na instância
(`instance/`, fora do git público); o `dotfiles/` não pode trazer nenhuma linha dele,
e o nvim tem de ler a lista de lá.
"""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LTEX_DIR = ROOT / "dotfiles" / "home" / ".config" / "nvim" / "ltex"
NVIM_INIT = ROOT / "dotfiles" / "home" / ".config" / "nvim" / "init.lua"
PRIVATE_MARK = "instance/dotfiles/home/.config/nvim/ltex"


class PublicFalsePositives(unittest.TestCase):
    """Lista de falso positivo fica na instância, não no público."""

    def test_public_tree_has_no_hidden_false_positives_content(self):
        leaks = [
            p.name
            for p in sorted(LTEX_DIR.glob("hiddenFalsePositives*"))
            if p.read_text(encoding="utf-8").strip()
        ]
        self.assertEqual(
            leaks, [], "hiddenFalsePositives com conteúdo no repo público; mover para instance/"
        )

    def test_nvim_reads_hidden_false_positives_from_instance(self):
        source = NVIM_INIT.read_text(encoding="utf-8")
        self.assertIn(PRIVATE_MARK, source, "init.lua deve ler hiddenFalsePositives da instância")


if __name__ == "__main__":
    unittest.main()
