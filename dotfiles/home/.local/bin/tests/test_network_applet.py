"""Testes do applet de rede na bandeja, sem instalar nem abrir nada.

Os testes leem a config do Sway, o alvo de pacotes e a documentação; não
consultam o pacman, o NetworkManager nem a sessão gráfica.

Rode com: python3 -m unittest discover -s dotfiles/home/.local/bin/tests
"""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
SWAY_CONF = ROOT / "dotfiles/home/.config/sway/redemoinho-sway.conf"
WAYBAR_CONF = ROOT / "dotfiles/home/.config/waybar/config.jsonc"
ARCH_BASE = ROOT / "dotfiles/pkg/arch-base.txt"
APPS = ROOT / "docs/dotfiles/pkg/recommended-apps.md"
README = ROOT / "docs/dotfiles/dotfiles.md"


class SwayAutostartTests(unittest.TestCase):
    def test_autostart_usa_nm_applet_com_indicator(self):
        text = SWAY_CONF.read_text(encoding="utf-8")

        self.assertRegex(
            text,
            r"(?m)^exec --no-startup-id nm-applet --indicator$",
        )

    def test_waybar_tem_modulo_tray(self):
        text = WAYBAR_CONF.read_text(encoding="utf-8")

        self.assertIn('"tray"', text)
        self.assertIn('"tray": {', text)


class PackagesTests(unittest.TestCase):
    def test_arch_base_declara_applet_e_gerenciador(self):
        packages = ARCH_BASE.read_text(encoding="utf-8").splitlines()

        self.assertIn("network-manager-applet", packages)
        self.assertIn("networkmanager", packages)


class DocsTests(unittest.TestCase):
    def test_apps_recomendados_nao_deixa_decisao_aberta(self):
        text = APPS.read_text(encoding="utf-8")

        self.assertNotIn("o item 277 decide", text)
        self.assertIn("nm-applet", text)

    def test_readme_explica_applet_e_autoconnect(self):
        text = README.read_text(encoding="utf-8")

        self.assertIn("nm-applet", text)
        self.assertIn("connection.autoconnect yes", text)


if __name__ == "__main__":
    unittest.main()
