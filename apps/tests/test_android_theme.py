"""Os APKs consomem o mesmo artefato Android gerado (), sem repetir valores.

O Redemoinho é dark-only (ARCH.md, ): o artefato, os temas e o portal não têm
variante clara. Rodar da raiz da worktree:
    python3 -m unittest discover -s apps/tests -p 'test_*.py'
"""

from __future__ import annotations

import pathlib
import re
import unittest

HERE = pathlib.Path(__file__).resolve().parent
APPS = HERE.parent
ROOT = APPS.parent

APPS_SRC = APPS / "apps/android/src"
ALERTS_SRC = APPS / "alertas/android/src"
VISUALIZER_SRC = APPS / "visualizer/android/src"
BUILDS = (APPS / "apps/build.py", APPS / "alertas/build.py", APPS / "visualizer/build.py")
HELPER = APPS / "android_theme.py"

COLOR_LITERAL = re.compile(r"0x[fF]{2}[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{6}\b")
FIXED_DP = re.compile(r"\bdp\(\s*[1-9]\d*\s*\)")
FIXED_TEXT_SIZE = re.compile(r"setTextSize\([^,]+,\s*[1-9]\d*\s*\)")
FIXED_RADIUS = re.compile(r"setCornerRadius\(\s*[1-9]\d*\s*\)")

APP_THEMES = (
    ("apps", "AppTheme", APPS / "apps"),
    ("alertas", "AlertTheme", APPS / "alertas"),
    ("visualizer", "VisualizerTheme", APPS / "visualizer"),
)


def read(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8")


class GeneratedThemeTests(unittest.TestCase):
    def test_helper_copies_luna_and_the_dark_colors(self):
        text = read(HELPER)
        self.assertIn("brand/make_theme.py", text)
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

    def test_apps_import_luna_and_use_the_dark_palette(self):
        apps_main = read(APPS_SRC / "apps/launcher/MainActivity.java")
        alerts_main = read(ALERTS_SRC / "stream/redemoinho/alerts/MainActivity.java")
        visualizer_main = read(
            VISUALIZER_SRC / "stream/redemoinho/visualizer/MainActivity.java"
        )
        for text in (apps_main, alerts_main, visualizer_main):
            self.assertIn("import stream.redemoinho.luna.Luna;", text)
            self.assertIn("Luna.PALETTE", text)
            self.assertNotIn("Luna.isDark", text)
            self.assertNotIn("Luna.of(", text)
            self.assertNotRegex(text, r"\bLIGHT\b")
        for name in ("LoginActivity.java", "CallbackActivity.java"):
            with self.subTest(name=name):
                self.assertIn(
                    "import stream.redemoinho.luna.Luna;",
                    read(ALERTS_SRC / "stream/redemoinho/alerts" / name),
                )

    def test_alertas_theme_java_is_gone(self):
        theme = ALERTS_SRC / "stream/redemoinho/alerts/Theme.java"
        self.assertFalse(theme.exists())
        for path in sorted(ALERTS_SRC.rglob("*.java")):
            with self.subTest(path=path.name):
                self.assertNotRegex(read(path), r"\bTheme\.")

    def test_apps_offline_page_comes_from_luna_and_is_dark(self):
        text = read(APPS_SRC / "apps/launcher/MainActivity.java")
        self.assertIn("Luna.offlineStyle()", text)
        self.assertNotRegex(text, COLOR_LITERAL)


class NoFixedDesignValueTests(unittest.TestCase):
    def test_no_color_size_space_or_radius_literal_in_the_apps(self):
        sources = (sorted(APPS_SRC.rglob("*.java")) + sorted(ALERTS_SRC.rglob("*.java"))
                   + sorted(VISUALIZER_SRC.rglob("*.java")))
        self.assertTrue(sources)
        for path in sources:
            text = read(path)
            with self.subTest(path=path.name):
                self.assertNotRegex(text, COLOR_LITERAL)
                self.assertNotRegex(text, FIXED_DP)
                self.assertNotRegex(text, FIXED_TEXT_SIZE)
                self.assertNotRegex(text, FIXED_RADIUS)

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
        self.assertFalse(
            (APPS / "apps/android/res/values/colors.xml").exists()
        )


if __name__ == "__main__":
    unittest.main()
