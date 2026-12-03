"""sway-place: o que o config do Sway e da Waybar declara (atalhos, mapa de apps, saida da barra)."""

from __future__ import annotations

import re
import unittest

from sway_place_helpers import SWAY_CONF, WAYBAR_CONF, mod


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

    def test_mapa_app_para_workspace_esta_no_config(self):
        apps, slot = mod.parse_layout(SWAY_CONF.read_text(encoding="utf-8"))

        self.assertEqual(slot, 1)
        self.assertEqual(apps["firefox"], ("right", 1))
        self.assertEqual(apps["com.mitchellh.ghostty"], ("left", 1))
        self.assertEqual(apps["remote-viewer"], ("right", 2))
        self.assertEqual(apps["org.mozilla.thunderbird"], ("right", 3))

    def test_waybar_mostra_so_a_workspace_do_output(self):
        text = WAYBAR_CONF.read_text(encoding="utf-8")

        self.assertIn('"all-outputs": false', text)
