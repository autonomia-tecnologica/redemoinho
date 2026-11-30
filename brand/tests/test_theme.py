"""Testes do make_theme.py e da geração dos temas Luna.

Rodar: python3 -m unittest discover -s brand/tests -p 'test_*.py'
"""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import re
import shutil
import struct
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))

import make_theme as mt  # noqa: E402

TOKENS = json.loads((ROOT / "brand/tokens.json").read_text(encoding="utf-8"))
TEXT_SUFFIXES = (".conf", ".snippet", ".css", ".colors", ".js", ".rasi", ".xml", ".html", ".svg")

EXPECTED = {
    "sway/redemoinho-colors.conf",
    "sway/redemoinho-bar-colors.snippet",
    "waybar/style.css",
    "ghostty/redemoinho",
    "gtk-3.0/gtk.css",
    "gtk-3.0/gtk-light.css",
    "gtk-4.0/gtk.css",
    "gtk-4.0/gtk-light.css",
    "kde/Redemoinho.colors",
    "kde/RedemoinhoLight.colors",
    "firefox/userChrome.css",
    "firefox/userContent.css",
    "firefox/user.js",
    "rofi/redemoinho.rasi",
    "wofi/style.css",
    "web/tokens.css",
    "android/values/colors.xml",
    "android/values-night/colors.xml",
    "preview.html",
    "wallpapers/redemoinho-1080x2400.svg",
}


def text_of(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8")


def ini_section(text: str, name: str) -> str:
    match = re.search(rf"\[{re.escape(name)}\](.*?)(?=\n\[|\Z)", text, re.S)
    assert match, name
    return match.group(1)


def png_size(data: bytes) -> tuple[int, int]:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("não é PNG")
    return struct.unpack(">II", data[16:24])


class TokensV2Tests(unittest.TestCase):
    def test_required_sections(self):
        self.assertEqual(TOKENS["version"], 2)
        for key in ("ramps", "motion", "terminal", "platform", "wallpaper"):
            self.assertIn(key, TOKENS)
        for ramp in ("navy", "steel", "moon", "blue", "glow", "teal"):
            self.assertIn(ramp, TOKENS["ramps"])
        for platform in ("sway", "gtk", "kde", "firefox", "launcher", "android"):
            self.assertIn(platform, TOKENS["platform"])

    def test_type_family_and_motion(self):
        self.assertIn("system-ui", TOKENS["type"]["family"])
        self.assertIn("JetBrains Mono", TOKENS["type"]["mono"])
        self.assertEqual(TOKENS["motion"]["fast"], 120)
        self.assertEqual(TOKENS["motion"]["base"], 180)
        self.assertEqual(TOKENS["motion"]["slow"], 240)
        self.assertEqual(TOKENS["motion"]["easing"], "cubic-bezier(.2,.8,.2,1)")

    def test_terminal_has_sixteen_ansi_colors(self):
        self.assertEqual(len(TOKENS["terminal"]["ansi"]), 16)
        for color in TOKENS["terminal"]["ansi"]:
            self.assertRegex(color, r"^#[0-9a-f]{6}$")

    def test_ramps_match_design_values(self):
        self.assertEqual(TOKENS["ramps"]["navy"]["700"], "#10304b")
        self.assertEqual(TOKENS["ramps"]["navy"]["900"], "#061b31")
        self.assertEqual(TOKENS["ramps"]["moon"]["200"], "#e6f3fa")
        self.assertEqual(TOKENS["ramps"]["steel"]["400"], "#5b7c93")
        self.assertEqual(TOKENS["ramps"]["blue"]["600"], "#1d5f8a")
        self.assertEqual(TOKENS["ramps"]["glow"]["300"], "#8fd0f0")
        self.assertEqual(TOKENS["ramps"]["teal"]["600"], "#18646a")

    def test_wallpaper_variants(self):
        variants = TOKENS["wallpaper"]["variants"]
        self.assertEqual([(v["width"], v["height"]) for v in variants], [(1080, 2400)])
        self.assertEqual(TOKENS["wallpaper"]["background"], "#061b31")
        self.assertGreaterEqual(TOKENS["wallpaper"]["strokeOpacity"], 0.06)
        self.assertLessEqual(TOKENS["wallpaper"]["strokeOpacity"], 0.10)


class BuildCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = pathlib.Path(cls.tmp.name) / "dist"
        cls.files = mt.build(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def read(self, rel: str) -> str:
        return text_of(self.out / rel)


class BuildTests(BuildCase):
    def test_expected_files_exist(self):
        names = {path.relative_to(self.out).as_posix() for path in self.files}
        expected = set(EXPECTED)
        if shutil.which("rsvg-convert") is not None:
            expected |= {"wallpapers/redemoinho-1080x2400.png"}
        self.assertEqual(names, expected)
        for rel in expected:
            with self.subTest(rel=rel):
                self.assertTrue((self.out / rel).exists())

    def test_text_files_have_no_placeholders(self):
        for path in self.files:
            if path.suffix not in TEXT_SUFFIXES:
                continue
            text = text_of(path)
            with self.subTest(path=path.name):
                for marker in ("{{", "TODO", "None"):
                    self.assertNotIn(marker, text)

    def test_every_text_file_says_it_is_generated(self):
        for path in self.files:
            if path.suffix not in TEXT_SUFFIXES:
                continue
            text = text_of(path)
            with self.subTest(path=path.name):
                self.assertIn("brand/make_theme.py", text)
                self.assertIn("não editar à mão", text)

    def test_css_comments_are_closed(self):
        for path in self.files:
            if path.suffix not in (".css", ".rasi", ".html"):
                continue
            text = text_of(path)
            with self.subTest(path=path.name):
                self.assertEqual(text.count("/*"), text.count("*/"))


class GhosttyTests(BuildCase):
    def test_palette_has_sixteen_colors_in_order(self):
        text = self.read("ghostty/redemoinho")
        pairs = re.findall(r"^palette = (\d+)=(#[0-9a-f]{6})$", text, re.M)
        self.assertEqual([int(index) for index, _ in pairs], list(range(16)))
        self.assertEqual([color for _, color in pairs], TOKENS["terminal"]["ansi"])

    def test_terminal_and_font_settings(self):
        text = self.read("ghostty/redemoinho")
        term = TOKENS["terminal"]
        expected = {
            "background": term["bg"],
            "foreground": term["fg"],
            "cursor-color": term["cursor"],
            "cursor-text": term["cursorText"],
            "selection-background": term["selection"],
            "selection-foreground": term["selectionText"],
        }
        for key, value in expected.items():
            with self.subTest(key=key):
                self.assertIn(f"{key} = {value}", text)
        self.assertIn("font-family = JetBrains Mono", text)
        self.assertIn("font-family = Noto Sans Mono", text)
        self.assertIn("font-size = 11", text)
        self.assertIn("window-padding-x = 12", text)
        self.assertIn("window-padding-y = 10", text)
        self.assertIn("window-theme = dark", text)


class SwayTests(BuildCase):
    def test_colors_include_variables_and_client_states(self):
        text = self.read("sway/redemoinho-colors.conf")
        sway = TOKENS["platform"]["sway"]
        self.assertIn(f"set $luna-bg {sway['background']}", text)
        self.assertIn(f"set $luna-font {sway['font']}", text)
        self.assertIn(f"set $luna-gaps-inner {sway['gaps']['inner']}", text)
        for state in ("focused", "focused_inactive", "unfocused", "urgent"):
            with self.subTest(state=state):
                self.assertIn(f"client.{state} ", text)

    def test_bar_snippet_has_the_colors_block(self):
        text = self.read("sway/redemoinho-bar-colors.snippet")
        bar = TOKENS["platform"]["sway"]["bar"]
        self.assertTrue(text.strip().startswith("#"))
        self.assertIn("colors {", text)
        self.assertIn(f"background {bar['background']}", text)
        self.assertIn(f"statusline {bar['text']}", text)
        self.assertIn(f"separator {bar['separator']}", text)
        focused = bar["focused"]
        self.assertIn(
            f"focused_workspace {focused['background']} {focused['background']} {focused['text']}",
            text,
        )
        urgent = bar["urgent"]
        self.assertIn(
            f"urgent_workspace {urgent['background']} {urgent['background']} {urgent['text']}",
            text,
        )


class WaybarTests(BuildCase):
    def test_colors_come_from_tokens(self):
        text = self.read("waybar/style.css")
        bar = TOKENS["platform"]["waybar"]
        self.assertIn(f"window#waybar {{ background: {bar['background']};", text)
        self.assertIn(f"color: {bar['text']}; min-height: {bar['height']}px; }}", text)
        self.assertIn(
            f"#workspaces button {{ padding: 1px 4px; min-width: 0; color: {bar['muted']}; "
            f"background: {bar['background']}; }}",
            text,
        )
        focused = bar["focused"]
        self.assertIn(
            f"#workspaces button.focused {{ background: {focused['background']}; "
            f"color: {focused['text']}; }}",
            text,
        )
        urgent = bar["urgent"]
        self.assertIn(
            f"#workspaces button.urgent {{ background: {urgent['background']}; "
            f"color: {urgent['text']}; }}",
            text,
        )
        self.assertIn(
            f"#mode {{ padding: 0 4px; background: {bar['critical']}; "
            f"color: {urgent['text']}; }}",
            text,
        )
        for launcher in ("terminal", "browser", "files"):
            with self.subTest(launcher=launcher):
                self.assertIn(f"#custom-{launcher}", text)
        self.assertEqual(text.count(f"color: {bar['icon']};"), 3)
        self.assertIn("#image { padding: 1px 5px; }", text)
        self.assertIn(f"font-family: {bar['fontFamily']};", text)
        self.assertIn(f"font-size: {bar['fontSize']}px;", text)
        self.assertIn('font-feature-settings: "tnum"; font-weight: bold;', text)
        self.assertIn(f"border-bottom: 1px solid {bar['separator']};", text)
        self.assertIn("#custom-pwd", text)
        self.assertIn("#custom-pwd.empty", text)


class KdeTests(BuildCase):
    def test_sections_and_selection(self):
        for rel, mode in (
            ("kde/Redemoinho.colors", "dark"),
            ("kde/RedemoinhoLight.colors", "light"),
        ):
            text = self.read(rel)
            for section in (
                "General", "Colors:Window", "Colors:View", "Colors:Button",
                "Colors:Selection", "Colors:Tooltip", "Colors:Complementary",
            ):
                with self.subTest(rel=rel, section=section):
                    self.assertIn(f"[{section}]", text)
            selection = ini_section(text, "Colors:Selection")
            spec = TOKENS["platform"]["kde"][mode]["selection"]
            self.assertIn(f"BackgroundNormal={mt.rgb_decimal(spec['background'])}", selection)
            self.assertIn(f"ForegroundNormal={mt.rgb_decimal(spec['foreground'])}", selection)
            for value in re.findall(r"=\s*(\d+,\d+,\d+)", text):
                with self.subTest(rel=rel, value=value):
                    self.assertRegex(value, r"^\d{1,3},\d{1,3},\d{1,3}$")


class GtkTests(BuildCase):
    def test_define_colors_and_rules(self):
        for rel, mode in (
            ("gtk-3.0/gtk.css", "dark"),
            ("gtk-4.0/gtk.css", "dark"),
            ("gtk-3.0/gtk-light.css", "light"),
            ("gtk-4.0/gtk-light.css", "light"),
        ):
            text = self.read(rel)
            gtk = TOKENS["platform"]["gtk"][mode]
            with self.subTest(rel=rel):
                self.assertIn("@define-color theme_bg_color", text)
                self.assertIn(f"@define-color theme_bg_color {gtk['window']};", text)
                self.assertIn(f"@define-color theme_base_color {gtk['base']};", text)
                self.assertIn(f"@define-color theme_fg_color {gtk['fg']};", text)
                self.assertIn(f"@define-color accent_color {gtk['accent']};", text)
                self.assertIn(f"@define-color success_color {gtk['success']};", text)
                self.assertIn(f"@define-color warning_color {gtk['warning']};", text)
                self.assertIn(f"@define-color error_color {gtk['error']};", text)
                self.assertIn(f"@define-color borders {gtk['line']};", text)
                self.assertIn(
                    f"@define-color theme_selected_bg_color {gtk['selected']['background']};", text)
                for selector in ("headerbar", "button", "entry", "list row:selected",
                                 "popover", "tooltip"):
                    self.assertIn(selector, text)
                self.assertIn(f"border-radius: {TOKENS['radius']['control']}px;", text)
                self.assertIn(f"border-radius: {TOKENS['radius']['card']}px;", text)


class FirefoxTests(BuildCase):
    def test_user_js_prefs(self):
        text = self.read("firefox/user.js")
        for pref in (
            'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);',
            'user_pref("browser.theme.toolbar-theme", 0);',
            'user_pref("browser.theme.content-theme", 0);',
            'user_pref("layout.css.prefers-color-scheme.content-override", 0);',
        ):
            with self.subTest(pref=pref):
                self.assertIn(pref, text)

    def test_chrome_and_content_use_the_theme(self):
        firefox = TOKENS["platform"]["firefox"]
        chrome = self.read("firefox/userChrome.css")
        self.assertIn(f"--luna-bg: {firefox['background']};", chrome)
        self.assertIn(f"--luna-accent: {firefox['accent']};", chrome)
        self.assertIn(f"--luna-focus: {firefox['focus']};", chrome)
        for selector in ("#nav-bar", ".tabbrowser-tab[selected]", "#sidebar-box",
                         "menupopup", "#urlbar"):
            with self.subTest(selector=selector):
                self.assertIn(selector, chrome)
        content = self.read("firefox/userContent.css")
        self.assertIn("@-moz-document", content)
        self.assertIn(firefox["contentBackground"], content)
        self.assertIn(firefox["contentText"], content)


class LauncherTests(BuildCase):
    def test_rofi_selection_and_window(self):
        text = self.read("rofi/redemoinho.rasi")
        launcher = TOKENS["platform"]["launcher"]
        self.assertIn(f"sel-bg: {launcher['selected']['background']};", text)
        self.assertIn(f"sel-fg: {launcher['selected']['text']};", text)
        self.assertIn(f'transparency: "{launcher["opacity"]}%";', text)
        self.assertIn(f'font: "{launcher["font"]}";', text)
        self.assertIn("border-radius: @radius;", text)

    def test_wofi_selection_and_window(self):
        text = self.read("wofi/style.css")
        launcher = TOKENS["platform"]["launcher"]
        self.assertIn(mt.rgba_css(launcher["background"], launcher["opacity"] / 100), text)
        self.assertIn(f"border: 1px solid {launcher['line']};", text)
        self.assertIn("#entry:selected", text)
        self.assertIn(f"background-color: {launcher['selected']['background']};", text)
        self.assertIn(f"color: {launcher['selected']['text']};", text)


class WebTests(BuildCase):
    def test_light_and_dark_roles(self):
        text = self.read("web/tokens.css")
        self.assertIn(":root {", text)
        self.assertIn("@media (prefers-color-scheme: dark)", text)
        for mode in ("light", "dark"):
            for key, value in TOKENS["theme"][mode].items():
                with self.subTest(mode=mode, key=key):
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


class AndroidTests(BuildCase):
    def test_both_color_files_and_system_bars(self):
        for rel, mode in (
            ("android/values/colors.xml", "light"),
            ("android/values-night/colors.xml", "dark"),
        ):
            text = self.read(rel)
            android = TOKENS["platform"]["android"][mode]
            with self.subTest(rel=rel):
                self.assertIn("<resources>", text)
                for role in (
                    "bg", "surface", "elevated", "text", "muted", "line", "accent",
                    "primary", "ok", "warn", "bad", "systemBar", "systemBarIcons",
                ):
                    snake = mt.snake_case(role)
                    self.assertIn(
                        f'<color name="luna_{snake}">{mt.android_color(android[role])}</color>',
                        text,
                    )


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
        for heading in ("Paleta", "Tipografia", "Componentes", "Plataformas", "Claro", "Escuro"):
            with self.subTest(heading=heading):
                self.assertIn(heading, text)
        for mode in ("light", "dark"):
            for key in ("bg", "surface", "text", "accent", "ok", "warn", "bad"):
                with self.subTest(mode=mode, key=key):
                    self.assertIn(TOKENS["theme"][mode][key], text)
        for role in ("display", "title", "body", "label", "caption", "metric"):
            with self.subTest(role=role):
                self.assertIn(f"{TOKENS['type'][role]['size']}/{TOKENS['type'][role]['weight']}", text)
        self.assertIn("wallpapers/redemoinho-1080x2400.png", text)
        self.assertNotIn("redemoinho-3840x2160", text)
        self.assertNotIn("Um redemoinho sob a lua", text)


class CheckTests(unittest.TestCase):
    def test_check_passes_then_detects_change_and_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "dist"
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(mt.main(["--out", str(out)]), 0)

            desktop = {
                "redemoinho-3840x2160.png": b"\x89PNG\r\n\x1a\ndesktop-4k-de-outra-frente",
                "redemoinho-1920x1080.png": b"\x89PNG\r\n\x1a\ndesktop-fhd-de-outra-frente",
            }
            (out / "wallpapers").mkdir(parents=True, exist_ok=True)
            for name, data in desktop.items():
                (out / "wallpapers" / name).write_bytes(data)

            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(mt.main(["--out", str(out), "--check"]), 0)
            for name, data in desktop.items():
                with self.subTest(name=name):
                    self.assertEqual((out / "wallpapers" / name).read_bytes(), data)

            target = out / "ghostty/redemoinho"
            original = target.read_text(encoding="utf-8")
            target.write_text(original + "# alterado\n", encoding="utf-8")
            errors = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                self.assertEqual(mt.main(["--out", str(out), "--check"]), 1)
            self.assertIn("difere: ghostty/redemoinho", errors.getvalue())

            target.write_text(original, encoding="utf-8")
            (out / "android/values/colors.xml").unlink()
            errors = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                self.assertEqual(mt.main(["--out", str(out), "--check"]), 1)
            self.assertIn("falta: android/values/colors.xml", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
