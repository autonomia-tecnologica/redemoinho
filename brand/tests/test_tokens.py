"""Paridade da interface Luna entre brand/tokens.json, o artefato Android e o front do portal.

Rodar: python3 -m unittest discover -s brand/tests -p 'test_*.py'
"""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "brand"))

from theme.android import android_colors, luna_java  # noqa: E402

TOKENS = json.loads((ROOT / "brand/tokens.json").read_text(encoding="utf-8"))
DIST_ANDROID = ROOT / "brand/dist/android"
UI_JAVA = ROOT / "apps/lauda/android/src/stream/redemoinho/lauda/ui/Ui.java"
MENU_JAVA = ROOT / "apps/lauda/android/src/stream/redemoinho/lauda/ui/MenuPopup.java"
APPS_MAIN = ROOT / "apps/apps/android/src/apps/launcher/MainActivity.java"
ALERTS_MAIN = ROOT / "apps/alertas/android/src/stream/redemoinho/alerts/MainActivity.java"
APPS_SRC = ROOT / "apps/apps/android/src"
ALERTS_SRC = ROOT / "apps/alertas/android/src"
APP_BUILDS = (ROOT / "apps/apps/build.py", ROOT / "apps/alertas/build.py")
CSS = ROOT / "hosts/vps/host/apps/static/app.css"
CSS_TEXT = CSS.read_text(encoding="utf-8")
APP_JS = ROOT / "hosts/vps/host/apps/static/app.js"
INDEX = ROOT / "hosts/vps/host/apps/static/index.html"
MANIFEST = ROOT / "hosts/vps/host/apps/static/manifest.webmanifest"
VISUALIZER = ROOT / "services/visualizer/app/index.html"

# Cor de tema (ARGB opaco) e valores de desenho soltos que o artefato já entrega.
COLOR_LITERAL = re.compile(r"0x[fF]{2}[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{6}\b")
FIXED_DP = re.compile(r"\bdp\(\s*[1-9]\d*\s*\)")
FIXED_TEXT_SIZE = re.compile(r"setTextSize\([^,]+,\s*[1-9]\d*\s*\)")
FIXED_RADIUS = re.compile(r"setCornerRadius\(\s*[1-9]\d*\s*\)")


def lum(hex_color: str) -> float:
    """Luminância relativa de #rrggbb (WCAG 2.x)."""
    value = hex_color.lstrip("#")
    channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a: str, b: str) -> float:
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def css_block(selector: str) -> str:
    match = re.search(selector + r"\s*\{([^}]*)\}", CSS_TEXT)
    assert match, selector
    return match.group(1)


def css_px(block: str, prop: str) -> str:
    match = re.search(rf"{prop}:\s*([0-9.]+)px", block)
    assert match, (prop, block)
    return match.group(1)


class TokensTests(unittest.TestCase):
    def test_theme_scale_and_grid_are_named(self):
        self.assertEqual(TOKENS["name"], "Luna")
        self.assertEqual(TOKENS["space"], [4, 8, 12, 16, 20, 24, 32])
        self.assertEqual(TOKENS["radius"], {"control": 12, "card": 16})
        self.assertEqual(TOKENS["bar"]["height"], 6)
        for role in ("display", "section", "title", "body", "label", "caption", "state", "metric", "button"):
            self.assertIn(role, TOKENS["type"], role)
        self.assertTrue(TOKENS["type"]["label"]["uppercase"])
        self.assertEqual(TOKENS["type"]["label"]["tracking"], 0.08)

    def test_theme_and_platforms_have_no_light_roles(self):
        self.assertEqual(set(TOKENS["theme"]), {"dark"})
        for platform in ("gtk", "kde", "android"):
            with self.subTest(platform=platform):
                self.assertNotIn("light", TOKENS["platform"][platform])

    def test_dark_text_contrast_is_at_least_4_5(self):
        theme = TOKENS["theme"]["dark"]
        for fg, bg, why in (
            ("text", "bg", "texto no fundo"),
            ("text", "surface", "texto no cartão"),
            ("muted", "bg", "apoio no fundo"),
            ("muted", "surface", "apoio no cartão"),
            ("muted", "hover", "apoio no realce"),
            ("muted", "active", "apoio no item ativo"),
            ("accent", "bg", "acento no fundo"),
            ("accent", "surface", "acento no cartão"),
            ("onPrimary", "primary", "texto do botão primário"),
            ("ok", "surface", "estado ok"),
            ("warn", "surface", "estado de aviso"),
            ("bad", "surface", "estado ruim"),
            ("ok", "bg", "estado ok no fundo"),
            ("warn", "bg", "estado de aviso no fundo"),
            ("bad", "bg", "estado ruim no fundo"),
        ):
            with self.subTest(why=why):
                self.assertGreaterEqual(contrast(theme[fg], theme[bg]), 4.5,
                                        f"escuro: {why} ({theme[fg]} em {theme[bg]})")

    def test_icon_fallback_uses_luna_tints(self):
        tints = TOKENS["icon"]["tints"]
        self.assertEqual(len(tints), 8)
        self.assertEqual(TOKENS["icon"]["foreground"], TOKENS["palette"]["moon"])
        for i, tint in enumerate(tints):
            with self.subTest(hue=i):
                block = css_block(rf"\.hue-{i}")
                self.assertIn(f"background: {tint}", block)

    def test_type_linux_mono_and_android_google_sans(self):
        typo = TOKENS["type"]
        self.assertEqual(typo["linux"]["kind"], "monospaced")
        self.assertEqual(typo["linux"]["family"], typo["family"])
        self.assertEqual(typo["linux"]["family"], typo["mono"])
        self.assertEqual(typo["android"]["kind"], "sans-serif")
        self.assertEqual(typo["android"]["family"], "Google Sans")
        self.assertEqual(typo["android"]["fallback"], ["Roboto", "sans-serif"])


class AndroidArtifactTests(unittest.TestCase):
    """O artefato gerado (Luna.java + colors.xml) é a única origem do tema dos APKs."""

    def setUp(self):
        self.java = luna_java(TOKENS)
        self.colors = android_colors(TOKENS)

    def test_palette_is_the_single_dark_one(self):
        fields_block = re.search(
            r"public static final class Palette \{(.*?)\n    \}", self.java, re.S
        ).group(1)
        fields = re.findall(r"public final int (\w+);", fields_block)
        dark = TOKENS["platform"]["android"]["dark"]
        self.assertEqual(fields, list(dark) + ["glow"])

        block = re.search(
            r"public static final Palette PALETTE = new Palette\((.*?)\);", self.java, re.S
        ).group(1)
        values = ["#" + value.lower() for value in re.findall(r"0xFF([0-9A-Fa-f]{6})", block)]
        palette = dict(zip(fields, values))
        self.assertEqual({role: palette[role] for role in dark}, dark)
        self.assertEqual(palette["glow"], TOKENS["theme"]["dark"]["glow"])
        for forbidden in ("LIGHT", "isDark", "DayNight", "values-night"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, self.java)

    def test_type_scale_matches_tokens(self):
        for role in (
            "display", "section", "title", "body", "label", "caption", "state",
            "metric", "button", "heading", "hero",
        ):
            token = TOKENS["type"][role]
            with self.subTest(role=role):
                self.assertIn(f"int {role.upper()}_SIZE = {token['size']};", self.java)
                self.assertIn(f"int {role.upper()}_WEIGHT = {token['weight']};", self.java)
                self.assertIn(
                    f"float {role.upper()}_LINE_HEIGHT = {token['lineHeight']:g}f;", self.java
                )
        base = TOKENS["type"]["base"]
        self.assertIn(f"int BASE_SIZE = {base['size']};", self.java)
        self.assertIn(f"float BASE_LINE_HEIGHT = {base['lineHeight']:g}f;", self.java)
        for role in ("section", "label"):
            token = TOKENS["type"][role]
            with self.subTest(role=role):
                self.assertIn(
                    f"float {role.upper()}_TRACKING = {token['tracking']:g}f;", self.java
                )

    def test_grid_shapes_and_bars_match_tokens(self):
        for space in TOKENS["space"]:
            self.assertIn(f"int SPACE_{space} = {space};", self.java)
        self.assertIn(f"int RADIUS_CONTROL = {TOKENS['radius']['control']};", self.java)
        self.assertIn(f"int RADIUS_CARD = {TOKENS['radius']['card']};", self.java)
        self.assertIn(f"int BAR_HEIGHT = {TOKENS['bar']['height']};", self.java)
        for role in ("systemBar", "systemBarIcons"):
            self.assertIn(f"public final int {role};", self.java)
        self.assertIn("public static String offlineStyle()", self.java)
        self.assertIn("color-scheme:dark", self.java)

    def test_font_family_is_google_sans_and_falls_back_to_sans(self):
        self.assertIn('static final String FAMILY = "Google Sans";', self.java)
        self.assertIn('static final String CSS_FAMILY = "\\"Google Sans\\", Roboto, sans-serif";',
                      self.java)
        self.assertIn("Typeface.create(FAMILY, weight)", self.java)
        self.assertIn("Typeface.create(Typeface.SANS_SERIF, weight)", self.java)

    def test_colors_xml_is_dark_only(self):
        android = TOKENS["platform"]["android"]["dark"]
        self.assertIn("<resources>", self.colors)
        for role, value in android.items():
            snake = re.sub(r"(?<!^)(?=[A-Z])", "_", role).lower()
            self.assertIn(
                f'<color name="luna_{snake}">#ff{value.lstrip("#").lower()}</color>',
                self.colors,
            )
        self.assertNotIn("light", self.colors.lower())

    @unittest.skipUnless(
        DIST_ANDROID.is_dir(),
        "brand/dist/android não existe; rode `python3 brand/make_theme.py`",
    )
    def test_dist_matches_the_generator(self):
        self.assertEqual((DIST_ANDROID / "Luna.java").read_text(encoding="utf-8"), self.java)
        self.assertEqual(
            (DIST_ANDROID / "values/colors.xml").read_text(encoding="utf-8"), self.colors
        )
        self.assertFalse((DIST_ANDROID / "values-night").exists(),
                         "o Android é dark-only: não pode existir values-night")


class SharedAndroidThemeTests(unittest.TestCase):
    """Os dois APKs consomem o artefato; nenhum repete cor, tamanho, espaço ou raio."""

    def _sources(self):
        return sorted(APPS_SRC.rglob("*.java")) + sorted(ALERTS_SRC.rglob("*.java"))

    def test_both_builds_copy_the_generated_artifact(self):
        helper = (ROOT / "apps/android_theme.py").read_text(encoding="utf-8")
        self.assertIn("brand/make_theme.py", helper)
        self.assertIn("Luna.java", helper)
        for build in APP_BUILDS:
            text = build.read_text(encoding="utf-8")
            with self.subTest(build=build.name):
                self.assertIn("from android_theme import copy as copy_theme", text)
                self.assertIn("copy_theme(res, src)", text)

    def test_both_apps_use_luna_and_the_alertas_theme_java_is_gone(self):
        self.assertIn("import stream.redemoinho.luna.Luna;",
                      APPS_MAIN.read_text(encoding="utf-8"))
        self.assertIn("Luna.offlineStyle()", APPS_MAIN.read_text(encoding="utf-8"))
        self.assertIn("Luna.PALETTE", APPS_MAIN.read_text(encoding="utf-8"))
        self.assertIn("import stream.redemoinho.luna.Luna;",
                      ALERTS_MAIN.read_text(encoding="utf-8"))
        self.assertIn("Luna.PALETTE", ALERTS_MAIN.read_text(encoding="utf-8"))
        self.assertFalse(
            (ROOT / "apps/alertas/android/src/stream/redemoinho/alerts/Theme.java").exists()
        )
        for source in (APPS_SRC, ALERTS_SRC):
            for path in source.rglob("*.java"):
                with self.subTest(path=path.name):
                    text = path.read_text(encoding="utf-8")
                    self.assertNotRegex(text, r"\bTheme\.")
                    self.assertNotIn("Luna.isDark", text)
                    self.assertNotIn("Luna.of(", text)
                    self.assertNotRegex(text, r"\bLIGHT\b")

    def test_android_artifact_and_apps_are_dark_only(self):
        helper = (ROOT / "apps/android_theme.py").read_text(encoding="utf-8")
        self.assertNotIn("values-night", helper)
        for build in APP_BUILDS:
            text = build.read_text(encoding="utf-8")
            with self.subTest(build=build.name):
                self.assertNotIn("values-night", text)
        for path in (
            ROOT / "apps/apps/android/res/values/styles.xml",
            ROOT / "apps/alertas/android/res/values/styles.xml",
        ):
            with self.subTest(style=path.parent.parent.name):
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("DayNight", text)
                self.assertIn("@android:style/Theme.DeviceDefault.NoActionBar", text)

    def test_no_color_or_design_value_is_fixed_in_the_apps(self):
        for path in self._sources():
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path.name):
                self.assertNotRegex(text, COLOR_LITERAL)
                self.assertNotRegex(text, FIXED_DP)
                self.assertNotRegex(text, FIXED_TEXT_SIZE)
                self.assertNotRegex(text, FIXED_RADIUS)

    def test_apps_use_the_generated_background_resource(self):
        styles = ROOT / "apps/apps/android/res/values/styles.xml"
        self.assertIn("@color/luna_bg", styles.read_text(encoding="utf-8"))
        self.assertFalse((ROOT / "apps/apps/android/res/values/colors.xml").exists())
        self.assertFalse((ROOT / "apps/apps/android/res/values-night/colors.xml").exists())
        alerts_styles = ROOT / "apps/alertas/android/res/values/styles.xml"
        self.assertIn("@color/luna_bg", alerts_styles.read_text(encoding="utf-8"))


class PlatformFontTests(unittest.TestCase):
    """: Linux mono, Android Google Sans nas três portas."""

    def test_lauda_ui_sans_is_google_sans_and_serif_stays_serif(self):
        ui = UI_JAVA.read_text(encoding="utf-8")
        self.assertIn('static final String FAMILY = "Google Sans";', ui)
        self.assertIn(
            "t.setTypeface(serif ? Typeface.SERIF "
            ": Typeface.create(FAMILY, Typeface.NORMAL));",
            ui,
        )
        menu = MENU_JAVA.read_text(encoding="utf-8")
        self.assertIn("e.setTypeface(Typeface.create(Ui.FAMILY, Typeface.NORMAL));", menu)

    def test_apps_offline_page_uses_google_sans_from_luna(self):
        text = APPS_MAIN.read_text(encoding="utf-8")
        self.assertIn("Luna.offlineStyle()", text)
        self.assertNotIn("system-ui", text)
        self.assertIn('CSS_FAMILY = "\\"Google Sans\\", Roboto, sans-serif"', luna_java(TOKENS))

    def test_portal_js_adds_the_android_class_only_on_android(self):
        text = APP_JS.read_text(encoding="utf-8")
        self.assertIn('document.documentElement.classList.add("android");', text)
        android = text.index("var IS_ANDROID =")
        add = text.index('classList.add("android")')
        guard = text.index("if (IS_ANDROID)")
        self.assertLess(android, guard)
        self.assertLess(guard, add)


class PortalCssTests(unittest.TestCase):
    def setUp(self):
        root = css_block(r":root")
        self.colors = dict(re.findall(r"--([A-Za-z][\w-]*):\s*(#[0-9A-Fa-f]{6})", root))

    def test_theme_colors_match_tokens(self):
        for key, value in TOKENS["theme"]["dark"].items():
            with self.subTest(key=key):
                self.assertIn(key, self.colors)
                self.assertEqual(self.colors[key].lower(), value.lower())

    def test_portal_is_dark_only(self):
        self.assertNotIn("prefers-color-scheme", CSS_TEXT)
        self.assertIn("color-scheme: dark", css_block(r":root"))
        self.assertIn("color-scheme", CSS_TEXT)
        self.assertNotIn("color-scheme: light", CSS_TEXT.lower())
        html = INDEX.read_text(encoding="utf-8")
        self.assertIn('name="color-scheme" content="dark"', html)
        self.assertNotIn("prefers-color-scheme", html)

    def test_visualizer_is_dark_only(self):
        html = VISUALIZER.read_text(encoding="utf-8")
        self.assertIn("color-scheme: dark", html)
        self.assertNotIn("prefers-color-scheme: light", html)
        self.assertNotIn("color-scheme: light", html)
        self.assertNotIn('data-theme="dark"', html)

    def test_font_sizes_match_the_portal_scale(self):
        types = TOKENS["type"]
        body = css_block(r"\nbody")
        self.assertEqual(css_px(body, "font-size"), str(types["base"]["size"]))
        self.assertIn(f"line-height: {types['base']['lineHeight']}", body)

        section = css_block(r"\.title")
        self.assertEqual(css_px(section, "font-size"), str(types["section"]["size"]))
        self.assertIn(f"font-weight: {types['section']['weight']}", section)
        self.assertIn("text-transform: uppercase", section)
        self.assertIn(f"letter-spacing: {types['section']['tracking']}em", section)

        name = css_block(r"\.name")
        self.assertEqual(css_px(name, "font-size"), str(types["title"]["size"]))
        self.assertIn(f"font-weight: {types['title']['weight']}", name)

        sub = css_block(r"\.sub")
        self.assertEqual(css_px(sub, "font-size"), str(types["caption"]["size"]))
        self.assertIn(f"font-weight: {types['caption']['weight']}", sub)

        status = css_block(r"\.status")
        self.assertEqual(css_px(status, "font-size"), str(types["caption"]["size"]))

        empty_title = css_block(r"\.empty-title")
        self.assertEqual(css_px(empty_title, "font-size"), str(types["title"]["size"]))
        self.assertIn(f"font-weight: {types['title']['weight']}", empty_title)

        empty_sub = css_block(r"\.empty-sub")
        self.assertEqual(css_px(empty_sub, "font-size"), str(types["body"]["size"]))
        self.assertIn(f"font-weight: {types['body']['weight']}", empty_sub)

    def test_controls_use_the_shared_radius_and_icon_color(self):
        radius = str(TOKENS["radius"]["control"])
        for selector in (r"\.search", r"\.list a", r"\.icon"):
            with self.subTest(selector=selector):
                self.assertIn(f"border-radius: {radius}px", css_block(selector))
        self.assertIn(f"color: var(--moon)", css_block(r"\.icon"))

    def test_body_is_linux_mono_and_android_switches_to_google_sans(self):
        body = css_block(r"\nbody")
        self.assertIn(
            f'font-family: {TOKENS["type"]["linux"]["family"]};',
            body,
        )
        android = css_block(re.escape("html.android body"))
        self.assertIn(
            f'font-family: "{TOKENS["type"]["android"]["family"]}", '
            f'{", ".join(TOKENS["type"]["android"]["fallback"])};',
            android,
        )

    def test_manifest_and_theme_color_follow_tokens(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        bg = TOKENS["theme"]["dark"]["bg"]
        self.assertEqual(manifest["theme_color"], bg)
        self.assertEqual(manifest["background_color"], bg)

        html = INDEX.read_text(encoding="utf-8").lower()
        self.assertIn(f'name="theme-color" content="{bg}"', html)
        self.assertIn('name="color-scheme" content="dark"', html)
        self.assertNotIn("prefers-color-scheme", html)


DIST = ROOT / "brand/dist"

# Arquivos adotados no dotfiles: cópia exata do que o make_theme.py gera.
ADOPTED = {
    "sway/redemoinho-colors.conf": "dotfiles/home/.config/sway/redemoinho-colors.conf",
    "waybar/style.css": "dotfiles/home/.config/waybar/style.css",
    "rofi/redemoinho.rasi": "dotfiles/home/.config/rofi/redemoinho.rasi",
    "ghostty/redemoinho": "dotfiles/home/.config/ghostty/themes/redemoinho",
    "gtk-3.0/gtk.css": "dotfiles/home/.config/gtk-3.0/gtk.css",
    "gtk-3.0/settings.ini": "dotfiles/home/.config/gtk-3.0/settings.ini",
    "gtk-4.0/gtk.css": "dotfiles/home/.config/gtk-4.0/gtk.css",
    "gtk-4.0/settings.ini": "dotfiles/home/.config/gtk-4.0/settings.ini",
    "yazi/theme.toml": "dotfiles/home/.config/yazi/theme.toml",
}

# O PNG da Waybar é do make_icons.py, não do make_theme.py; a paridade só é
# cobrada quando os dois geradores rodaram.
ADOPTED_ICONS = {
    "waybar/redemoinho.png": "dotfiles/home/.config/waybar/redemoinho.png",
}


@unittest.skipUnless(
    DIST.is_dir(),
    "brand/dist não existe; rode `python3 brand/make_theme.py` antes deste teste",
)
class AdoptedThemeTests(unittest.TestCase):
    def test_adopted_files_match_generated(self):
        for generated, adopted in ADOPTED.items():
            with self.subTest(generated=generated):
                source = DIST / generated
                target = ROOT / adopted
                self.assertTrue(source.exists(), f"gere primeiro: {source}")
                self.assertTrue(target.exists(), f"adote no dotfiles: {target}")
                self.assertEqual(
                    target.read_bytes(),
                    source.read_bytes(),
                    f"{adopted} divergiu de brand/dist/{generated}; "
                    "rode `python3 brand/make_theme.py` e copie de novo",
                )

    def test_adopted_icon_matches_generated(self):
        for generated, adopted in ADOPTED_ICONS.items():
            source = DIST / generated
            if not source.exists():
                self.skipTest(
                    f"{generated} é do make_icons.py; rode `python3 brand/make_icons.py`"
                )
            with self.subTest(generated=generated):
                target = ROOT / adopted
                self.assertTrue(target.exists(), f"adote no dotfiles: {target}")
                self.assertEqual(
                    target.read_bytes(),
                    source.read_bytes(),
                    f"{adopted} divergiu de brand/dist/{generated}; "
                    "rode `python3 brand/make_icons.py` e copie de novo",
                )


if __name__ == "__main__":
    unittest.main()
