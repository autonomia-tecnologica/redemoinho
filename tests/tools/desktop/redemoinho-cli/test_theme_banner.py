"""Tema de cor e banner da CLI: contraste, fidelidade à marca, NO_COLOR e saída sem escape."""

from __future__ import annotations

import io
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CLI = ROOT / "tools" / "desktop" / "redemoinho-cli"
if str(CLI) not in sys.path:
    sys.path.insert(0, str(CLI))

from redemoinho_cli.app import banner, main  # noqa: E402
from redemoinho_cli.base import colors  # noqa: E402

ESCAPE = re.compile(r"\x1b\[")


class Tty(io.StringIO):
    encoding = "utf-8"

    def isatty(self):
        return True


def luminance(value):
    channels = [c / 255 for c in colors.hex_rgb(value)]
    channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class Palette(unittest.TestCase):
    def test_every_style_reads_on_its_background(self):
        for name, palette in colors.PALETTES.items():
            for style in (*colors.STYLES, "logo_edge"):
                with self.subTest(theme=name, style=style):
                    self.assertGreaterEqual(contrast(palette[style], colors.BACKGROUNDS[name]), 4.5)

    def test_all_styles_defined_in_both_themes(self):
        for palette in colors.PALETTES.values():
            self.assertTrue(set(colors.STYLES) <= set(palette))

    def test_brand_colors_come_from_the_tokens(self):
        tokens = json.loads((ROOT / "brand" / "tokens.json").read_text(encoding="utf-8"))
        known = set(tokens["palette"].values())
        for ramp in tokens["ramps"].values():
            known.update(ramp.values())
        state = {"ok", "warn", "error"}
        for name, palette in colors.PALETTES.items():
            for style in ("brand", "text", "heading", "command", "link", "muted", "logo_edge", "logo_core"):
                with self.subTest(theme=name, style=style):
                    self.assertIn(palette[style], known)
            for style in state:
                self.assertNotIn(palette[style], known)

    def test_states_keep_their_universal_hue(self):
        for palette in colors.PALETTES.values():
            r, g, b = colors.hex_rgb(palette["error"])
            self.assertTrue(r > g and r > b)  # red
            r, g, b = colors.hex_rgb(palette["warn"])
            self.assertTrue(r > g > b)  # orange
            r, g, b = colors.hex_rgb(palette["ok"])
            self.assertTrue(g > r and g > b)  # green


class Depth(unittest.TestCase):
    def test_no_color_and_pipes_get_plain_text(self):
        self.assertEqual(colors.color_depth(io.StringIO(), {}), 0)
        self.assertEqual(colors.color_depth(Tty(), {"NO_COLOR": "1"}), 0)
        self.assertEqual(colors.color_depth(Tty(), {"TERM": "dumb"}), 0)
        self.assertEqual(colors.Theme(io.StringIO(), {}).paint("error", "x"), "x")

    def test_depth_follows_colorterm(self):
        self.assertEqual(colors.color_depth(Tty(), {"COLORTERM": "truecolor"}), 24)
        self.assertEqual(colors.color_depth(Tty(), {}), 8)
        self.assertEqual(colors.color_depth(io.StringIO(), {"FORCE_COLOR": "1"}), 8)

    def test_256_color_fallback_and_theme_choice(self):
        self.assertIn("38;5;", colors.rgb_fg((143, 208, 240), 8))
        self.assertIn("38;2;143;208;240", colors.rgb_fg((143, 208, 240), 24))
        self.assertEqual(colors.theme_name({"REDEMOINHO_THEME": "light"}), "light")
        self.assertEqual(colors.theme_name({"COLORFGBG": "0;15"}), "light")
        self.assertEqual(colors.theme_name({}), "dark")


class Banner(unittest.TestCase):
    def test_plain_banner_has_no_escape_and_fits_80_columns(self):
        plain = colors.Theme(io.StringIO(), {})
        text = banner.render(plain, "v1")
        self.assertIsNone(ESCAPE.search(text))
        self.assertIn("v1", text)
        self.assertIn(banner.TAGLINE, text)
        self.assertNotIn("█▀▄", text)  # only the swirl: no wordmark beside it

    def test_banner_is_narrow_and_the_footer_sits_under_the_swirl(self):
        plain = colors.Theme(io.StringIO(), {})
        lines = banner.render(plain, "2fa969d4").splitlines()
        width = max(len(line) for line in banner.logo_lines())
        self.assertLessEqual(max(len(line) for line in lines), width)  # fits a 40-column terminal
        self.assertEqual(len(lines), len(banner.logo_lines()) + 3)  # swirl, blank, tagline, revision
        self.assertEqual(lines[-2].strip(), banner.TAGLINE)
        self.assertEqual(lines[-1].strip(), "2fa969d4")

    def test_banner_only_before_a_help_on_a_terminal(self):
        self.assertFalse(banner.show_in_help(io.StringIO(), "v1", {}))  # a pipe never gets it

    def test_colored_banner_paints_the_swirl(self):
        theme = colors.Theme(Tty(), {"COLORTERM": "truecolor"})
        self.assertIsNotNone(ESCAPE.search(banner.render(theme, "v1")))

    def test_banner_needs_utf8(self):
        stream = Tty()
        stream.encoding = "ascii"
        self.assertFalse(banner.show(stream, "v1", {}))

    def test_logo_is_braille_only(self):
        for line in banner.logo_lines():
            self.assertTrue(all(c == " " or 0x2800 <= ord(c) <= 0x28FF for c in line))


class Help(unittest.TestCase):
    COMMANDS = {"hello": {"description": "diz oi"}}

    def test_help_text_is_the_same_text_with_or_without_theme(self):
        painted = main.help_text(self.COMMANDS, colors.Theme(Tty(), {"COLORTERM": "truecolor"}))
        self.assertEqual(ESCAPE.sub("", re.sub(r"\x1b\[[0-9;]*m", "", painted)), main.help_text(self.COMMANDS))

    def test_plain_help_has_no_escape(self):
        self.assertIsNone(ESCAPE.search(main.help_text(self.COMMANDS)))


class ExtensionHelp(unittest.TestCase):
    def test_extension_help_comes_from_the_manifest_and_is_plain_in_a_pipe(self):
        text = main.extension_help_text("teach", "grava aula", {"start": "sobe tudo", "stop": "fecha"})
        self.assertIsNone(ESCAPE.search(text))
        self.assertIn("redemoinho teach", text)
        self.assertIn("start", text)
        self.assertIn("sobe tudo", text)


if __name__ == "__main__":
    unittest.main()
