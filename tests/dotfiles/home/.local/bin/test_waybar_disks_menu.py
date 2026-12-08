"""Testes da config da Waybar para o módulo de disco: menu nativo e glifos.

O menu é o nativo da Waybar, ancorado no módulo (sem Rofi).
Rode com: python3 -m unittest discover -s tests/dotfiles/home/.local/bin
"""

from __future__ import annotations

import re
import unittest
import xml.etree.ElementTree as ET

from waybar_disks_fixtures import SCRIPT


class WaybarDisksMenuConfigTest(unittest.TestCase):
    """O menu é o nativo da Waybar, ancorado no módulo (sem Rofi)."""

    CONFIG = SCRIPT.parents[2] / ".config/waybar/config.jsonc"
    XML = SCRIPT.parents[2] / ".config/waybar/disk-menu.xml"

    def module_block(self) -> str:
        text = self.CONFIG.read_text(encoding="utf-8")
        match = re.search(
            r'"custom/disk-removable": \{.*?^\s*\},', text, re.S | re.M
        )
        self.assertIsNotNone(match)
        return match.group(0)

    def test_modulo_usa_o_menu_nativo_da_waybar(self):
        block = self.module_block()

        self.assertIn('"menu": "on-click"', block)
        self.assertIn(
            '"menu-file": "~/.config/waybar/disk-menu.xml"', block
        )
        self.assertIn('"yazi": "~/.local/bin/waybar-disks open"', block)
        self.assertIn('"eject": "~/.local/bin/waybar-disks eject"', block)
        self.assertNotIn("waybar-disks menu", block)
        self.assertNotIn("rofi", block)

    def test_texto_com_icone_sobe_dois_pixels_e_cpu_fechado(self):
        text = self.CONFIG.read_text(encoding="utf-8")

        def block(name):
            match = re.search(
                rf'"{re.escape(name)}": \{{.*?^\s*\}},', text, re.S | re.M
            )
            self.assertIsNotNone(match, name)
            return match.group(0)

        # Os quatro formatos com glifo + valor sobem o valor 2px (rise).
        for name in ("custom/memory", "custom/cpu", "custom/temp", "pulseaudio"):
            with self.subTest(module=name):
                self.assertIn("<span rise='2048'>", block(name))
        self.assertIn("{volume}%", block("pulseaudio"))
        # Clock não tem glifo, mas divide a linha de base; sobe junto.
        self.assertIn(
            '"format": "<span rise=\'2048\'>{:%H:%M}</span>"', block("clock")
        )
        # O speedometer aberto (󰓅) parecia cortado; o gauge fechado (󰊚) não.
        cpu = block("custom/cpu")
        self.assertIn("󰊚", cpu)
        self.assertNotIn("󰓅", cpu)

    def test_xml_tem_abrir_no_yazi_e_ejetar(self):
        root = ET.parse(self.XML).getroot()

        menus = [obj for obj in root.iter("object") if obj.get("id") == "menu"]
        self.assertEqual(len(menus), 1)
        self.assertEqual(menus[0].get("class"), "GtkMenu")

        items = {}
        for obj in root.iter("object"):
            if obj.get("id") in {"yazi", "eject"}:
                label = obj.find("property[@name='label']")
                self.assertIsNotNone(label, obj.get("id"))
                items[obj.get("id")] = label.text
        self.assertEqual(items, {"yazi": "Abrir no Yazi", "eject": "Ejetar"})


if __name__ == "__main__":
    unittest.main()
