"""Config do Sway e da Waybar: workspaces no padrão (Super+1..9, global) e barra por output."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
SWAY_CONF = ROOT / "dotfiles/home/.config/sway/redemoinho-sway.conf"
WAYBAR_CONF = ROOT / "dotfiles/home/.config/waybar/config.jsonc"


class SwayWorkspacesTests(unittest.TestCase):
    def test_conf_usa_atalhos_padrao_de_workspace(self):
        text = SWAY_CONF.read_text(encoding="utf-8")

        workspace = re.findall(
            r"^bindsym \$mod\+(\d) workspace number (\d+)$",
            text,
            re.MULTILINE,
        )
        move = re.findall(
            r"^bindsym \$mod\+Shift\+(\d) move container to workspace number (\d+)$",
            text,
            re.MULTILINE,
        )

        expected = [(str(number), str(number)) for number in range(1, 10)]
        expected += [("0", "10")]
        self.assertEqual(workspace, expected)
        self.assertEqual(move, expected)

    def test_conf_nao_tem_script_proprio_de_workspace(self):
        text = SWAY_CONF.read_text(encoding="utf-8")

        self.assertNotIn("sway-place", text)
        self.assertNotIn("workspace-map", text)

    def test_waybar_mostra_so_a_workspace_do_output(self):
        text = WAYBAR_CONF.read_text(encoding="utf-8")

        self.assertIn('"all-outputs": false', text)
