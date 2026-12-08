"""O APK do painel consome o mesmo artefato Android gerado, sem repetir valores.

O Redemoinho é dark-only (docs/architecture.md): o artefato, os temas e o portal não têm
variante clara. Rodar da raiz da worktree:
    python3 -m unittest discover -s tests/apps/shared -p 'test_*.py'
"""

from __future__ import annotations

import pathlib
import re
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
APPS = ROOT / "apps"

PAINEL_SRC = APPS / "panel/android/src"
BUILDS = (APPS / "panel/build.py",)
HELPER = APPS / "shared/android_theme.py"

COLOR_LITERAL = re.compile(r"0x[fF]{2}[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{6}\b")
FIXED_DP = re.compile(r"\bdp\(\s*[1-9]\d*\s*\)")
FIXED_TEXT_SIZE = re.compile(r"setTextSize\([^,]+,\s*[1-9]\d*\s*\)")
FIXED_RADIUS = re.compile(r"setCornerRadius\(\s*[1-9]\d*\s*\)")
TYPO_TOKEN = re.compile(
    r"\bLuna\.(?:BASE|DISPLAY|SECTION|TITLE|BODY|LABEL|CAPTION|STATE|METRIC|BUTTON|"
    r"HEADING|HERO)_(?:SIZE|WEIGHT|LINE_HEIGHT|TRACKING)\b"
)
RAW_TEXT_STYLE = re.compile(
    r"\bsetTextSize\(|\bsetLetterSpacing\(|\bsetTypeface\(\s*Luna\.typeface"
)
ROLE_HELPERS = ("display", "heading", "title", "body", "label", "caption", "state", "metric")

APP_THEMES = (
    ("panel", "PainelTheme", APPS / "panel"),
)


def read(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8")


class GeneratedThemeTests(unittest.TestCase):
    def test_helper_copies_luna_and_the_dark_colors(self):
        text = read(HELPER)
        self.assertIn("apps/brand-generator/theme/make_theme.py", text)
        for name in ("Luna.java", "values"):
            with self.subTest(name=name):
                self.assertIn(name, text)
        self.assertNotIn("values-night", text)

    def test_all_builds_call_the_helper(self):
        for build in BUILDS:
            with self.subTest(build=build.parent.name):
                text = read(build)
                self.assertIn("from android_theme import copy as copy_theme", text)
                self.assertIn("copy_theme(res, src)", text)
                self.assertNotIn("values-night", text)

    def test_panel_imports_luna_and_uses_the_dark_palette(self):
        painel_main = read(PAINEL_SRC / "stream/redemoinho/panel/MainActivity.java")
        self.assertIn("import stream.redemoinho.luna.Luna;", painel_main)
        self.assertIn("Luna.PALETTE", painel_main)
        self.assertNotIn("Luna.isDark", painel_main)
        self.assertNotIn("Luna.of(", painel_main)
        self.assertNotRegex(painel_main, r"\bLIGHT\b")

    def test_panel_offline_page_comes_from_luna_and_is_dark(self):
        text = read(PAINEL_SRC / "stream/redemoinho/panel/WebTab.java")
        self.assertIn("Luna.offlineStyle()", text)
        self.assertNotRegex(text, COLOR_LITERAL)


class NoFixedDesignValueTests(unittest.TestCase):
    def test_no_color_size_space_or_radius_literal_in_the_app(self):
        sources = sorted(PAINEL_SRC.rglob("*.java"))
        self.assertTrue(sources)
        for path in sources:
            text = read(path)
            with self.subTest(path=path.name):
                self.assertNotRegex(text, COLOR_LITERAL)
                self.assertNotRegex(text, FIXED_DP)
                self.assertNotRegex(text, FIXED_TEXT_SIZE)
                self.assertNotRegex(text, FIXED_RADIUS)

    def test_screens_call_named_luna_roles_not_raw_type(self):
        ui = read(PAINEL_SRC / "stream/redemoinho/panel/Ui.java")
        for role in ROLE_HELPERS:
            with self.subTest(role=role):
                self.assertIn(f"static TextView {role}(", ui)
        self.assertIn("static TextView button(", ui)
        for path in sorted(PAINEL_SRC.rglob("*.java")):
            if path.name == "Ui.java":
                continue
            text = read(path)
            with self.subTest(path=path.name):
                self.assertNotRegex(text, TYPO_TOKEN)
                self.assertNotRegex(text, RAW_TEXT_STYLE)

    def test_window_background_is_dark_and_generated(self):
        for app, style, folder in APP_THEMES:
            path = folder / "android/res/values/styles.xml"
            with self.subTest(app=app):
                text = read(path)
                self.assertIn(f'<style name="{style}"', text)
                self.assertIn("@android:style/Theme.DeviceDefault.NoActionBar", text)
                self.assertIn("@color/luna_bg", text)
                self.assertNotIn("DayNight", text)
        for app, _, folder in APP_THEMES:
            with self.subTest(app=app):
                self.assertFalse((folder / "android/res/values-night").exists())


if __name__ == "__main__":
    unittest.main()
