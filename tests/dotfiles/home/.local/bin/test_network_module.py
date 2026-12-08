"""Testes do estado de rede na barra, sem instalar nem abrir nada.

Os testes leem a config do Sway, a config e o estilo da Waybar, o alvo de
pacotes e a documentação; não consultam o pacman, o NetworkManager nem a
sessão gráfica.

Rode com: python3 -m unittest discover -s tests/dotfiles/home/.local/bin
"""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
SWAY_CONF = ROOT / "dotfiles/home/.config/sway/redemoinho-sway.conf"
WAYBAR_CONF = ROOT / "dotfiles/home/.config/waybar/config.jsonc"
WAYBAR_STYLE = ROOT / "dotfiles/home/.config/waybar/style.css"
ARCH_BASE = ROOT / "dotfiles/pkg/arch-base.txt"
APPS = ROOT / "docs/dotfiles/pkg/recommended-apps.md"
README = ROOT / "docs/dotfiles/dotfiles.md"


class SwayAutostartTests(unittest.TestCase):
    def test_nm_applet_left_the_autostart(self):
        text = SWAY_CONF.read_text(encoding="utf-8")

        self.assertNotIn("exec --no-startup-id nm-applet", text)
        self.assertNotIn("--indicator", text)

    def test_waybar_has_network_module(self):
        text = WAYBAR_CONF.read_text(encoding="utf-8")

        self.assertIn('"network"', text)
        self.assertIn('"network": {', text)
        self.assertIn('"format-disconnected": "󰖪"', text)
        self.assertIn('"on-click": "ghostty -e nmtui"', text)

    def test_waybar_paints_network_with_icon_font(self):
        text = WAYBAR_STYLE.read_text(encoding="utf-8")

        self.assertIn("#network", text)
        self.assertIn("#custom-files, #custom-power, #network", text)


class PackagesTests(unittest.TestCase):
    def test_arch_base_no_longer_has_the_applet(self):
        packages = ARCH_BASE.read_text(encoding="utf-8").splitlines()

        self.assertNotIn("network-manager-applet", packages)
        self.assertIn("networkmanager", packages)


class DocsTests(unittest.TestCase):
    def test_recommended_apps_does_not_point_to_the_applet(self):
        text = APPS.read_text(encoding="utf-8")

        self.assertNotIn("nm-applet", text)
        self.assertIn("nmtui", text)

    def test_readme_explains_network_module(self):
        text = README.read_text(encoding="utf-8")

        self.assertIn("módulo `network`", text)
        self.assertIn("nmtui", text)
        self.assertNotIn("exec --no-startup-id nm-applet", text)


if __name__ == "__main__":
    unittest.main()
