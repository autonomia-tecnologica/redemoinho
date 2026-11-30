"""Paridade da interface Luna entre brand/tokens.json, Theme.java e o front do portal.

Rodar: python3 -m unittest discover -s brand/tests -p 'test_*.py'
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TOKENS = json.loads((ROOT / "brand/tokens.json").read_text(encoding="utf-8"))
THEME_JAVA = ROOT / "apps/alertas/android/src/stream/redemoinho/alerts/Theme.java"
UI_JAVA = ROOT / "apps/lauda/android/src/stream/redemoinho/lauda/ui/Ui.java"
MENU_JAVA = ROOT / "apps/lauda/android/src/stream/redemoinho/lauda/ui/MenuPopup.java"
APPS_MAIN = ROOT / "apps/apps/android/src/apps/launcher/MainActivity.java"
CSS = ROOT / "hosts/vps/host/apps/static/app.css"
CSS_TEXT = CSS.read_text(encoding="utf-8")
APP_JS = ROOT / "hosts/vps/host/apps/static/app.js"
INDEX = ROOT / "hosts/vps/host/apps/static/index.html"
MANIFEST = ROOT / "hosts/vps/host/apps/static/manifest.webmanifest"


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

    def test_text_contrast_is_at_least_4_5(self):
        for mode in ("light", "dark"):
            theme = TOKENS["theme"][mode]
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
                with self.subTest(mode=mode, why=why):
                    self.assertGreaterEqual(contrast(theme[fg], theme[bg]), 4.5,
                                            f"{mode}: {why} ({theme[fg]} em {theme[bg]})")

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


class ThemeJavaTests(unittest.TestCase):
    def setUp(self):
        self.java = THEME_JAVA.read_text(encoding="utf-8")

    def test_palette_matches_tokens(self):
        fields_block = re.search(r"static final class Palette \{(.*?)\n    \}", self.java, re.S).group(1)
        fields = [part.strip() for part in re.findall(r"final int\s+([^;]+);", fields_block)]
        fields = [name for part in fields for name in part.split(",") if name.strip()]
        fields = [name.strip() for name in fields]
        self.assertEqual(fields, list(TOKENS["theme"]["light"]))

        for name in ("LIGHT", "DARK"):
            block = re.search(rf"static final Palette {name} = new Palette\((.*?)\);", self.java, re.S).group(1)
            values = ["#" + value.lower() for value in re.findall(r"0xFF([0-9A-Fa-f]{6})", block)]
            tokens = TOKENS["theme"][name.lower()]
            self.assertEqual(dict(zip(fields, values)), tokens, name)

    def test_type_scale_matches_tokens(self):
        for role in ("display", "title", "body", "label", "caption", "state", "metric", "button"):
            token = TOKENS["type"][role]
            with self.subTest(role=role):
                self.assertIn(f"int {role.upper()}_SIZE = {token['size']};", self.java)
                self.assertIn(f"int {role.upper()}_WEIGHT = {token['weight']};", self.java)
        base = TOKENS["type"]["base"]
        self.assertIn(f"int BASE_SIZE = {base['size']};", self.java)
        self.assertIn(f"float BASE_LINE_HEIGHT = {base['lineHeight']}f;", self.java)
        label = TOKENS["type"]["label"]
        self.assertIn(f"float LABEL_TRACKING = {label['tracking']}f;", self.java)

    def test_grid_and_shapes_match_tokens(self):
        for space in TOKENS["space"]:
            self.assertIn(f"int SPACE_{space} = {space};", self.java)
        self.assertIn(f"int RADIUS_CONTROL = {TOKENS['radius']['control']};", self.java)
        self.assertIn(f"int RADIUS_CARD = {TOKENS['radius']['card']};", self.java)
        self.assertIn(f"int BAR_HEIGHT = {TOKENS['bar']['height']};", self.java)

    def test_font_family_is_google_sans_and_falls_back_to_sans(self):
        self.assertIn('static final String FAMILY = "Google Sans";', self.java)
        self.assertIn("Typeface.create(FAMILY, weight)", self.java)
        self.assertIn("Typeface.create(Typeface.SANS_SERIF, weight)", self.java)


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

    def test_apps_offline_page_uses_google_sans(self):
        text = APPS_MAIN.read_text(encoding="utf-8")
        self.assertIn("'Google Sans',Roboto,sans-serif", text)
        self.assertNotIn("system-ui", text)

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
        self.light = dict(re.findall(r"--([A-Za-z][\w-]*):\s*(#[0-9A-Fa-f]{6})", root))
        dark_root = re.search(
            r"@media \(prefers-color-scheme: dark\)\s*\{\s*:root\s*\{([^}]*)\}", CSS_TEXT, re.S)
        self.assertIsNotNone(dark_root, "bloco escuro do app.css")
        self.dark = dict(re.findall(r"--([A-Za-z][\w-]*):\s*(#[0-9A-Fa-f]{6})", dark_root.group(1)))

    def test_theme_colors_match_tokens(self):
        for mode, block in (("light", self.light), ("dark", self.dark)):
            for key, value in TOKENS["theme"][mode].items():
                with self.subTest(mode=mode, key=key):
                    self.assertIn(key, block)
                    self.assertEqual(block[key].lower(), value.lower())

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
        self.assertEqual(manifest["theme_color"], TOKENS["palette"]["navy"])
        self.assertEqual(manifest["background_color"], TOKENS["theme"]["dark"]["bg"])

        html = INDEX.read_text(encoding="utf-8").lower()
        for mode in ("light", "dark"):
            bg = TOKENS["theme"][mode]["bg"]
            self.assertIn(f'content="{bg}" media="(prefers-color-scheme: {mode})"', html)
        self.assertIn('content="light dark"', html)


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
