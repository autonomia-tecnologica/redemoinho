"""Testes do tema do nwg-menu, separados para não crescer test_theme.

Rodar: python3 -m unittest discover -s brand/theme/tests -p 'test_*.py'
"""
from __future__ import annotations

import unittest

from theme_support import TOKENS, BuildCase, css_rule
from theme import make_theme as mt


class NwgMenuTests(BuildCase):
    def test_window_and_selection_come_from_the_launcher_tokens(self):
        text = self.read("nwg-menu/menu-start.css")
        launcher = TOKENS["platform"]["launcher"]
        selected = launcher["selected"]
        self.assertIn(
            f"background-color: {mt.rgba_css(launcher['background'], launcher['opacity'] / 100)};",
            text,
        )
        self.assertIn(f"color: {launcher['text']};", css_rule(text, "window"))
        self.assertIn(f"border: 1px solid {launcher['line']};", text)
        self.assertIn(f"border-radius: {launcher['radius']}px;", text)
        family, size = mt.split_font(mt.mono_font(TOKENS, launcher["fontSize"]))
        self.assertIn(f'font-family: "{family}";', text)
        self.assertIn(f"font-size: {size};", text)
        self.assertIn(
            f"background-color: {selected['background']};", css_rule(text, "list row:selected")
        )
        self.assertIn(f"color: {selected['text']};", css_rule(text, "list row:selected"))
        self.assertIn(f"border-color: {TOKENS['theme']['dark']['accent']};",
                      css_rule(text, "entry:focus"))

    def test_font_token_splits_family_and_size(self):
        self.assertEqual(mt.split_font("Hack Nerd Font Mono 10"), ("Hack Nerd Font Mono", "10pt"))
        self.assertEqual(mt.split_font("Hack Nerd Font Mono 11px"),
                         ("Hack Nerd Font Mono", "11px"))
        self.assertEqual(mt.split_font(""), ("", "10pt"))

    def test_background_window_is_tinted_not_black(self):
        text = self.read("nwg-menu/menu-start.css")
        self.assertIn(
            f"background-color: {mt.rgba_css(TOKENS['theme']['dark']['bg'], 0.55)};",
            css_rule(text, "#bcg-window"),
        )

    def test_no_action_icons_and_css_is_generated(self):
        names = {path.relative_to(self.out).as_posix() for path in self.files}
        self.assertFalse({name for name in names if name.startswith("rofi/actions/")})
        self.assertIn("nwg-menu/menu-start.css", names)


if __name__ == "__main__":
    unittest.main()
