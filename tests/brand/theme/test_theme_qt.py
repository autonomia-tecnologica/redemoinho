"""Testes da paleta Qt6 (qt6ct) gerada dos tokens.

O qgtk3 fica de fora; o caminho é o qt6ct com QPalette completa + Fusion.
"""
from __future__ import annotations

import unittest

from theme_support import TOKENS, BuildCase, mt

from theme import qt


class Qt6ctPaletteTests(BuildCase):
    def test_roles_match_the_qt6_palette(self):
        self.assertEqual(len(qt.ROLES), 22)

    def colors(self, key: str) -> list[str]:
        text = self.read("qt6ct/redemoinho.conf")
        line = next(line for line in text.splitlines() if line.startswith(f"{key}="))
        return [color.strip() for color in line.split("=", 1)[1].split(",")]

    def test_scheme_has_the_qt6_roles(self):
        # QPalette::ColorRole no Qt6: 22 posições (WindowText..Accent).
        for key in ("active_colors", "inactive_colors", "disabled_colors"):
            with self.subTest(key=key):
                colors = self.colors(key)
                self.assertEqual(len(colors), 22)
                for color in colors:
                    self.assertRegex(color, r"^#ff[0-9a-f]{6}$")

    def test_active_palette_comes_from_the_tokens(self):
        kde = TOKENS["platform"]["kde"]["dark"]
        colors = self.colors("active_colors")
        self.assertEqual(colors[0], "#ff" + kde["foreground"].lstrip("#"))
        self.assertEqual(colors[1], "#ff" + kde["button"]["background"].lstrip("#"))
        self.assertEqual(colors[9], "#ff" + kde["view"]["background"].lstrip("#"))
        self.assertEqual(colors[10], "#ff" + kde["window"]["background"].lstrip("#"))
        self.assertEqual(
            colors[12], "#ff" + kde["selection"]["background"].lstrip("#"))
        self.assertEqual(
            colors[13], "#ff" + kde["selection"]["foreground"].lstrip("#"))
        self.assertEqual(colors[14], "#ff" + kde["link"].lstrip("#"))
        self.assertEqual(colors[20], "#ff" + kde["muted"].lstrip("#"))
        self.assertEqual(colors[21], "#ff" + kde["focus"].lstrip("#"))

    def test_disabled_palette_uses_the_muted_foreground(self):
        kde = TOKENS["platform"]["kde"]["dark"]
        colors = self.colors("disabled_colors")
        for index in (0, 6, 8):
            with self.subTest(index=index):
                self.assertEqual(colors[index], "#ff" + kde["muted"].lstrip("#"))


class Qt6ctConfigTests(BuildCase):
    def test_config_selects_fusion_and_the_generated_scheme(self):
        text = self.read("qt6ct/qt6ct.conf")
        self.assertIn("[Appearance]", text)
        self.assertIn("style=Fusion", text)
        self.assertIn(
            "color_scheme_path=~/.config/qt6ct/colors/redemoinho.conf", text)
        self.assertIn("custom_palette=true", text)
        self.assertIn("[Fonts]", text)
        self.assertIn(
            f'general="{mt.ui_family(TOKENS)},{mt.desktop_size(TOKENS, "body")},'
            '-1,5,400,0,0,0,0,0,0,0,0,0,0,1,,0,0"', text)
        self.assertIn(
            f'fixed="{mt.mono_family(TOKENS)},{mt.desktop_size(TOKENS, "body")},'
            '-1,5,400,0,0,0,0,0,0,0,0,0,0,1,,0,0"', text)
        # A decisão do arquiteto mantém Plasma/KDE fora.
        self.assertNotIn("plasma", text.lower())
        self.assertNotIn("kde", text.lower())


if __name__ == "__main__":
    unittest.main()
