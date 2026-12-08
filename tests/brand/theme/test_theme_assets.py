"""Lançador, web, Android, papel de parede e prévia gerados pelo `make_theme.py`.

Os fixtures compartilhados estão em `theme_support.py`.

Rodar: python3 -m unittest discover -s tests/brand/theme -p 'test_*.py'
"""
from __future__ import annotations

import shutil
import unittest

from theme_support import TOKENS, BuildCase, mt, png_size


class LauncherTests(BuildCase):
    def test_rofi_selection_and_window(self):
        text = self.read("rofi/redemoinho.rasi")
        launcher = TOKENS["platform"]["launcher"]
        self.assertIn(f"sel-bg: {launcher['selected']['background']};", text)
        self.assertIn(f"sel-fg: {launcher['selected']['text']};", text)
        self.assertIn(f'transparency: "{launcher["opacity"]}%";', text)
        font = mt.ui_font(TOKENS, mt.desktop_size(TOKENS, "body"))
        self.assertIn(f'font: "{font}";', text)
        self.assertIn("border-radius: @radius;", text)

    def test_wofi_selection_and_window(self):
        text = self.read("wofi/style.css")
        launcher = TOKENS["platform"]["launcher"]
        self.assertIn(mt.rgba_css(launcher["background"], launcher["opacity"] / 100), text)
        self.assertIn(f"border: 1px solid {launcher['line']};", text)
        self.assertIn(f'font-family: "{mt.ui_family(TOKENS)}";', text)
        self.assertIn(f"font-size: {mt.desktop_size(TOKENS, 'body')}pt;", text)
        self.assertIn("#entry:selected", text)
        self.assertIn(f"background-color: {launcher['selected']['background']};", text)
        self.assertIn(f"color: {launcher['selected']['text']};", text)


class WebTests(BuildCase):
    def test_dark_only_roles(self):
        text = self.read("web/tokens.css")
        self.assertIn(":root {", text)
        self.assertNotIn("@media (prefers-color-scheme: dark)", text)
        self.assertIn("color-scheme: dark;", text)
        for key, value in TOKENS["theme"]["dark"].items():
            with self.subTest(key=key):
                self.assertIn(f"--luna-{mt.kebab_case(key)}: {value};", text)
        self.assertIn(f"--luna-font-ui: {TOKENS['type']['family']};", text)
        self.assertIn(f"--luna-font-mono: {TOKENS['type']['mono']};", text)
        for role in ("display", "title", "body", "label", "caption", "metric", "hero"):
            self.assertIn(f"--luna-line-{role}: {TOKENS['type'][role]['lineHeight']};", text)
        for space in TOKENS["space"]:
            self.assertIn(f"--luna-space-{space}: {space}px;", text)
        motion = TOKENS["motion"]
        self.assertIn(f"--luna-motion-fast: {motion['fast']}ms;", text)
        self.assertIn(f"--luna-motion-base: {motion['base']}ms;", text)
        self.assertIn(f"--luna-motion-slow: {motion['slow']}ms;", text)
        self.assertIn(f"--luna-ease: {motion['easing']};", text)
        self.assertIn("prefers-reduced-motion", text)
        self.assertIn(":focus-visible", text)

    def test_android_class_overrides_the_ui_font(self):
        text = self.read("web/tokens.css")
        stack = mt.android_font(TOKENS)
        self.assertIn(".android {", text)
        self.assertIn(f"--luna-font-ui: {stack};", text)
        self.assertEqual(stack, '"Google Sans", Roboto, sans-serif')
        # O `:root` continua na pilha de UI do Linux; o Android troca só a UI.
        self.assertIn(f"--luna-font-ui: {TOKENS['type']['family']};", text)
        self.assertNotIn(f".android {{\n    --luna-font-mono:", text)


class AndroidTests(BuildCase):
    def test_colors_are_dark_only(self):
        roles = (
            "bg", "surface", "elevated", "text", "muted", "line", "track", "hover",
            "active", "accent", "onAccent", "primary", "onPrimary", "ok", "warn",
            "bad", "systemBar", "systemBarIcons",
        )
        text = self.read("android/values/colors.xml")
        android = TOKENS["platform"]["android"]["dark"]
        self.assertIn("<resources>", text)
        for role in roles:
            snake = mt.snake_case(role)
            self.assertIn(
                f'<color name="luna_{snake}">{mt.android_color(android[role])}</color>',
                text,
            )
        names = {path.relative_to(self.out).as_posix() for path in self.files}
        self.assertFalse({name for name in names if name.startswith("android/values-night/")})

    def test_luna_java_has_one_dark_palette_and_the_shared_scale(self):
        java = self.read("android/Luna.java")
        self.assertIn("package stream.redemoinho.luna;", java)
        self.assertIn("public final class Luna", java)
        self.assertIn("public static final Palette PALETTE = new Palette(", java)
        for forbidden in ("LIGHT", "isDark", "DayNight", "values-night"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, java)
        for role in ("display", "title", "body", "label", "caption", "state", "metric", "button"):
            with self.subTest(role=role):
                self.assertIn(f"public static final int {role.upper()}_SIZE = "
                              f"{TOKENS['type'][role]['size']};", java)
                self.assertIn(f"public static final int {role.upper()}_WEIGHT = "
                              f"{TOKENS['type'][role]['weight']};", java)
        self.assertIn(f"public static final int BAR_HEIGHT = {TOKENS['bar']['height']};", java)
        self.assertIn("public static String offlineStyle()", java)
        self.assertIn("color-scheme:dark", java)


class WallpaperTests(BuildCase):
    def test_svg_dimensions_background_and_spiral(self):
        for variant in TOKENS["wallpaper"]["variants"]:
            text = self.read(f"wallpapers/{variant['name']}.svg")
            with self.subTest(name=variant["name"]):
                self.assertIn(f'width="{variant["width"]}"', text)
                self.assertIn(f'height="{variant["height"]}"', text)
                self.assertIn(f'fill="{TOKENS["wallpaper"]["background"]}"', text)
                self.assertIn(f'stroke="{TOKENS["wallpaper"]["stroke"]}"', text)
                self.assertIn(f'opacity="{TOKENS["wallpaper"]["strokeOpacity"]}"', text)
                self.assertGreaterEqual(text.count("<path"), 2)
                self.assertNotIn("<text", text)

    @unittest.skipIf(shutil.which("rsvg-convert") is None, "rsvg-convert ausente")
    def test_png_sizes(self):
        for variant in TOKENS["wallpaper"]["variants"]:
            path = self.out / f"wallpapers/{variant['name']}.png"
            with self.subTest(name=variant["name"]):
                self.assertEqual(
                    png_size(path.read_bytes()),
                    (variant["width"], variant["height"]),
                )


class PreviewTests(BuildCase):
    def test_sections_palette_and_type_scale(self):
        text = self.read("preview.html")
        for heading in ("Paleta", "Tipografia", "Componentes", "Plataformas", "Escuro"):
            with self.subTest(heading=heading):
                self.assertIn(heading, text)
        self.assertNotIn("Claro", text)
        for key in ("bg", "surface", "text", "accent", "ok", "warn", "bad"):
            with self.subTest(key=key):
                self.assertIn(TOKENS["theme"]["dark"][key], text)
        for role in ("display", "title", "body", "label", "caption", "metric"):
            with self.subTest(role=role):
                self.assertIn(f"{TOKENS['type'][role]['size']}/{TOKENS['type'][role]['weight']}", text)
        self.assertIn("wallpapers/redemoinho-1080x2400.png", text)
        self.assertIn("wallpapers/redemoinho-1080x2340.png", text)
        self.assertNotIn("redemoinho-3840x2160", text)
        self.assertNotIn("Um redemoinho sob a lua", text)

    def test_preview_lists_every_wallpaper_variant(self):
        text = self.read("preview.html")
        variants = TOKENS["wallpaper"]["variants"]
        for variant in variants:
            with self.subTest(name=variant["name"]):
                self.assertIn(f'src="wallpapers/{variant["name"]}.png"', text)
                self.assertIn(
                    f'alt="Papel de parede {variant["width"]} por {variant["height"]}',
                    text,
                )
        self.assertEqual(
            text.count('src="wallpapers/'),
            len(variants),
            "a prévia precisa listar exatamente as variantes dos tokens",
        )


if __name__ == "__main__":
    unittest.main()
