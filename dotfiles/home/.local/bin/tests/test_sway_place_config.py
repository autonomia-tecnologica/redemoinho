"""sway-place: o que o config do Sway e da Waybar declara (atalhos e saida da barra); sem regra de app para workspace."""

from __future__ import annotations

import re
import unittest

from sway_place_helpers import SWAY_CONF, WAYBAR_CONF


class ConfigTests(unittest.TestCase):
    def test_conf_declara_cinco_atalhos_por_monitor(self):
        text = SWAY_CONF.read_text(encoding="utf-8")

        workspace = re.findall(
            r"^bindsym \$mod\+([1-5]) exec ~/\.local/bin/sway-place workspace \1$",
            text,
            re.MULTILINE,
        )
        move = re.findall(
            r"^bindsym \$mod\+Shift\+([1-5]) exec ~/\.local/bin/sway-place move \1$",
            text,
            re.MULTILINE,
        )

        self.assertEqual(workspace, ["1", "2", "3", "4", "5"])
        self.assertEqual(move, ["1", "2", "3", "4", "5"])

    def test_conf_nao_tem_regra_de_app_para_workspace(self):
        text = SWAY_CONF.read_text(encoding="utf-8")

        self.assertNotIn("workspace-map", text)
        self.assertNotIn("exec --no-startup-id ~/.local/bin/sway-place", text)

    def test_waybar_mostra_so_a_workspace_do_output(self):
        text = WAYBAR_CONF.read_text(encoding="utf-8")

        self.assertIn('"all-outputs": false', text)
