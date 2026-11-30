"""Testes do make_theme.py e da geração dos temas Luna.

Rodar: python3 -m unittest discover -s brand/tests -p 'test_*.py'
"""
from __future__ import annotations

import configparser
import contextlib
import io
import json
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import tomllib
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))

import make_theme as mt  # noqa: E402

TOKENS = json.loads((ROOT / "brand/tokens.json").read_text(encoding="utf-8"))
TEXT_SUFFIXES = (".conf", ".snippet", ".css", ".colors", ".js", ".rasi", ".xml", ".html",
                 ".svg", ".toml", ".ini", ".java")


def css_rule(text: str, selector: str) -> str:
    """Corpo da regra cujo seletor ocupa a linha inteira (ou vazio)."""
    match = re.search(rf"(?m)^{re.escape(selector)}\s*\{{([^}}]*)\}}", text)
    return match.group(1) if match else ""

EXPECTED = {
    "sway/redemoinho-colors.conf",
    "sway/redemoinho-bar-colors.snippet",
    "waybar/style.css",
    "ghostty/redemoinho",
    "gtk-3.0/gtk.css",
    "gtk-3.0/settings.ini",
    "gtk-4.0/gtk.css",
    "gtk-4.0/settings.ini",
    "kde/Redemoinho.colors",
    "vlc/redemoinho.conf",
    "firefox/userChrome.css",
    "firefox/userContent.css",
    "firefox/user.js",
    "rofi/redemoinho.rasi",
    "rofi/actions/power.svg",
    "rofi/actions/restart.svg",
    "rofi/actions/logout.svg",
    "rofi/actions/lock.svg",
    "rofi/actions/contrast.svg",
    "rofi/actions/reload.svg",
    "wofi/style.css",
    "yazi/theme.toml",
    "dunst/dunstrc",
    "herdr/redemoinho.toml",
    "opencode/redemoinho.json",
    "claude/redemoinho.json",
    "web/tokens.css",
    "android/values/colors.xml",
    "android/Luna.java",
    "preview.html",
    "wallpapers/redemoinho-1080x2400.svg",
    "wallpapers/redemoinho-1080x2340.svg",
}

EXPECTED_MONO = {
    "mono/sway/redemoinho-colors.conf",
    "mono/waybar/style.css",
    "mono/rofi/redemoinho.rasi",
    "mono/ghostty/redemoinho",
    "mono/gtk-3.0/gtk.css",
    "mono/gtk-4.0/gtk.css",
    "mono/kde/Redemoinho.colors",
    "mono/firefox/userChrome.css",
    "mono/firefox/userContent.css",
    "mono/firefox/user.js",
    "mono/yazi/theme.toml",
}

# Mesmos pares cobrados em brand/tests/test_tokens.py.
CONTRAST_PAIRS = (
    ("text", "bg"),
    ("text", "surface"),
    ("muted", "bg"),
    ("muted", "surface"),
    ("muted", "hover"),
    ("muted", "active"),
    ("accent", "bg"),
    ("accent", "surface"),
    ("onPrimary", "primary"),
    ("ok", "surface"),
    ("warn", "surface"),
    ("bad", "surface"),
    ("ok", "bg"),
    ("warn", "bg"),
    ("bad", "bg"),
)


def contrast(a: str, b: str) -> float:
    high, low = sorted((mt.relative_luminance(a), mt.relative_luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def hex_colors(value) -> set[str]:
    found: set[str] = set()

    def walk(item):
        if isinstance(item, dict):
            for child in item.values():
                walk(child)
        elif isinstance(item, list):
            for child in item:
                walk(child)
        elif isinstance(item, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", item):
            found.add(item)

    walk(value)
    return found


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
        self.assertIn("Hack Nerd Font Mono", TOKENS["type"]["family"])
        self.assertIn("Hack Nerd Font Mono", TOKENS["type"]["mono"])
        self.assertIn("Noto Sans Mono", TOKENS["type"]["family"])
        self.assertEqual(TOKENS["type"]["family"], TOKENS["type"]["mono"])
        self.assertEqual(TOKENS["motion"]["fast"], 120)
        self.assertEqual(TOKENS["motion"]["base"], 180)
        self.assertEqual(TOKENS["motion"]["slow"], 240)
        self.assertEqual(TOKENS["motion"]["easing"], "cubic-bezier(.2,.8,.2,1)")

    def test_type_linux_is_mono_and_android_is_google_sans(self):
        typo = TOKENS["type"]
        linux, android = typo["linux"], typo["android"]
        self.assertEqual(linux["kind"], "monospaced")
        self.assertEqual(linux["family"], typo["family"])
        self.assertEqual(linux["family"], typo["mono"])
        self.assertIn("Hack Nerd Font Mono", linux["family"])
        self.assertEqual(android["kind"], "sans-serif")
        self.assertEqual(android["family"], "Google Sans")
        self.assertEqual(android["fallback"], ["Roboto", "sans-serif"])
        self.assertNotEqual(linux["family"], android["family"])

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
        self.assertEqual(
            [(v["width"], v["height"]) for v in variants],
            [(1080, 2400), (1080, 2340)],
        )
        self.assertEqual(
            [v["name"] for v in variants],
            ["redemoinho-1080x2400", "redemoinho-1080x2340"],
        )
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
        expected = set(EXPECTED) | set(EXPECTED_MONO)
        if shutil.which("rsvg-convert") is not None:
            expected |= {
                f"wallpapers/{variant['name']}.png"
                for variant in TOKENS["wallpaper"]["variants"]
            }
        self.assertEqual(names, expected)
        for rel in expected:
            with self.subTest(rel=rel):
                self.assertTrue((self.out / rel).exists())

    def test_mono_has_no_wallpaper(self):
        names = {path.relative_to(self.out).as_posix() for path in self.files}
        self.assertFalse({name for name in names if name.startswith("mono/wallpapers/")})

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

    def test_no_light_variant_is_generated(self):
        names = {path.relative_to(self.out).as_posix() for path in self.files}
        lightish = {name for name in names
                    if "light" in name.lower() or name.endswith("-light.css")}
        self.assertEqual(lightish, set())
        # O modo claro também não vaza no conteúdo dos textos gerados.
        for path in self.files:
            if path.suffix not in TEXT_SUFFIXES:
                continue
            text = text_of(path)
            with self.subTest(path=path.name):
                self.assertNotIn("prefers-color-scheme: light", text)
                self.assertNotIn("RedemoinhoLight", text)

    def test_single_mono_font_reaches_every_surface(self):
        stack = TOKENS["type"]["family"]
        self.assertIn("Hack Nerd Font Mono", stack)
        # GTK: o CSS emite a stack inteira, sem um nome só.
        for rel in ("gtk-3.0/gtk.css", "gtk-4.0/gtk.css"):
            with self.subTest(rel=rel):
                self.assertIn(f"font-family: {stack};", self.read(rel))
        # Ghostty: um nome por linha, sem o genérico.
        ghostty = self.read("ghostty/redemoinho")
        self.assertIn("font-family = Hack Nerd Font Mono", ghostty)
        self.assertIn("font-family = Noto Sans Mono", ghostty)
        # Web: a stack inteira nas duas variáveis.
        web = self.read("web/tokens.css")
        self.assertIn(f"--luna-font-ui: {stack};", web)
        self.assertIn(f"--luna-font-mono: {stack};", web)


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
        self.assertIn("font-family = Hack Nerd Font Mono", text)
        self.assertIn("font-family = Noto Sans Mono", text)
        self.assertIn(f"font-size = {term['font']['size']}", text)
        self.assertIn("window-padding-x = 12", text)
        self.assertIn("window-padding-y = 10", text)
        self.assertIn("window-theme = dark", text)


class MonoThemeTests(BuildCase):
    def test_mono_files_are_grayscale(self):
        for path in self.files:
            rel = path.relative_to(self.out).as_posix()
            if not rel.startswith("mono/") or path.suffix not in TEXT_SUFFIXES:
                continue
            for color in hex_colors(text_of(path)):
                red, green, blue = mt.hex_rgb(color)
                with self.subTest(rel=rel, color=color):
                    self.assertEqual((red, green, blue), (red, red, red))

    def test_mono_preserves_wcag_luminance(self):
        for color in sorted(hex_colors(TOKENS)):
            gray = mt.mono_hex(color)
            with self.subTest(color=color, gray=gray):
                self.assertRegex(gray, r"^#[0-9a-f]{6}$")
                # O cinza de 8 bits não representa toda luminância exata; o
                # desvio máximo é o passo de quantização (abaixo de 0,005).
                self.assertAlmostEqual(
                    mt.relative_luminance(color),
                    mt.relative_luminance(gray),
                    delta=0.005,
                )

    def test_mono_theme_keeps_contrast_above_4_5(self):
        mono = mt.mono_tokens(TOKENS)["theme"]
        for mode in ("dark",):
            for fg, bg in CONTRAST_PAIRS:
                with self.subTest(mode=mode, pair=f"{fg}/{bg}"):
                    self.assertGreaterEqual(
                        contrast(mono[mode][fg], mono[mode][bg]),
                        4.5,
                        f"{mode}: {fg} em {bg}",
                    )

    def test_mono_ghostty_and_sway_stay_in_step_with_tokens(self):
        mono = mt.mono_tokens(TOKENS)
        ghostty = self.read("mono/ghostty/redemoinho")
        colors = re.findall(r"^palette = \d+=(#[0-9a-f]{6})$", ghostty, re.M)
        self.assertEqual(colors, mono["terminal"]["ansi"])
        sway = self.read("mono/sway/redemoinho-colors.conf")
        self.assertIn(f"set $luna-bg {mono['platform']['sway']['background']}", sway)
        self.assertIn(f"set $luna-workspace-focused-bg "
                      f"{mono['platform']['sway']['bar']['focused']['background']}", sway)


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
    MODULES = (
        "#workspaces button", "#mode", "#image", "#custom-terminal",
        "#custom-browser", "#custom-email", "#custom-files", "#custom-disk",
        "#custom-disk-removable", "#custom-memory", "#custom-cpu", "#custom-temp",
        "#pulseaudio", "#tray", "#clock", "#custom-power",
    )

    def test_colors_come_from_tokens(self):
        text = self.read("waybar/style.css")
        bar = TOKENS["platform"]["waybar"]
        padding = f"0 {bar['padding']}px"
        self.assertIn(f"window#waybar {{ background: {bar['background']};", text)
        self.assertIn(f"color: {bar['text']}; min-height: {bar['height']}px; }}", text)
        self.assertIn(
            f"#workspaces button {{ min-width: 0; color: {bar['muted']}; "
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
            f"#mode {{ background: {bar['critical']}; "
            f"color: {urgent['text']}; }}",
            text,
        )
        for launcher in ("terminal", "browser", "email", "files"):
            with self.subTest(launcher=launcher):
                self.assertIn(f"#custom-{launcher}", text)
        self.assertIn(
            f"#custom-terminal, #custom-browser, #custom-email, #custom-files "
            f"{{ color: {bar['icon']}; }}",
            text,
        )
        self.assertIn(f"font-family: {bar['fontFamily']};", text)
        self.assertIn(f"font-size: {bar['fontSize']}px;", text)
        self.assertIn('font-feature-settings: "tnum"; font-weight: bold;', text)
        self.assertIn(f"border-bottom: 1px solid {bar['separator']};", text)
        self.assertIn("#custom-pwd", text)
        self.assertIn("#custom-pwd.empty", text)
        self.assertIn(f"#custom-power {{ padding: {padding}; }}", text)

    def test_icon_only_modules_use_the_icon_font_tokens(self):
        text = self.read("waybar/style.css")
        bar = TOKENS["platform"]["waybar"]
        self.assertIn(
            f"#custom-terminal, #custom-browser, #custom-email, #custom-files, "
            f"#custom-power {{ font-family: {bar['iconFamily']}; "
            f"font-size: {bar['iconSize']}px; }}",
            text,
        )
        # Propo mantém o desenho cheio; Mono é a fonte do texto de status.
        self.assertIn("Propo", bar["iconFamily"])
        self.assertIn("Mono", bar["fontFamily"])
        self.assertNotEqual(bar["iconSize"], bar["fontSize"])
        self.assertIn(f"font-size: {bar['fontSize']}px;", text)

    def test_every_module_shares_one_horizontal_padding(self):
        text = self.read("waybar/style.css")
        padding = f"0 {TOKENS['platform']['waybar']['padding']}px"
        rule = css_rule(text, "#custom-power")
        self.assertIn(f"padding: {padding};", rule)
        for module in self.MODULES:
            if module == "#custom-power":
                continue
            with self.subTest(module=module):
                self.assertIn(f"{module},", text)
        # Nada de padding vertical nem de valores fixos antigos.
        for literal in ("1px 4px", "1px 5px", "padding: 1px", "padding: 0 4px",
                        "padding: 0 5px"):
            with self.subTest(literal=literal):
                self.assertNotIn(literal, text)

    def test_single_mono_font_reaches_the_bar(self):
        text = self.read("waybar/style.css")
        bar = TOKENS["platform"]["waybar"]
        self.assertEqual(bar["fontFamily"], '"Hack Nerd Font Mono"')
        families = re.findall(r"font-family:\s*([^;]+);", text)
        # O texto é Mono em toda a barra; a única outra família é a de ícone,
        # declarada uma vez na regra só-ícone (Hack Nerd Font Propo).
        self.assertIn(f"* {{\n    font-family: {bar['fontFamily']};", text)
        self.assertEqual(families.count(bar["fontFamily"]), 1)
        self.assertEqual(families.count(bar["iconFamily"]), 1)
        self.assertEqual(set(families), {bar["fontFamily"], bar["iconFamily"]})


class KdeTests(BuildCase):
    def test_sections_and_selection(self):
        for rel, mode in (
            ("kde/Redemoinho.colors", "dark"),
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
                for selector in ("window headerbar", "button", "entry", "list row:selected",
                                 "popover", "tooltip"):
                    self.assertIn(selector, text)
                self.assertIn(f"border-radius: {TOKENS['radius']['control']}px;", text)
                self.assertIn(f"border-radius: {TOKENS['radius']['card']}px;", text)

    def test_libadwaita_named_colors_come_from_the_tokens(self):
        for rel, mode in (
            ("gtk-3.0/gtk.css", "dark"),
            ("gtk-4.0/gtk.css", "dark"),
        ):
            text = self.read(rel)
            gtk = TOKENS["platform"]["gtk"][mode]
            selected = gtk["selected"]
            on_accent = TOKENS["theme"][mode]["onAccent"]
            expected = {
                "window_bg_color": gtk["window"],
                "window_fg_color": gtk["fg"],
                "view_bg_color": gtk["base"],
                "view_fg_color": gtk["fg"],
                "headerbar_bg_color": gtk["base"],
                "headerbar_fg_color": gtk["fg"],
                "headerbar_border_color": gtk["line"],
                "popover_bg_color": gtk["base"],
                "popover_fg_color": gtk["fg"],
                "dialog_bg_color": gtk["base"],
                "dialog_fg_color": gtk["fg"],
                "accent_bg_color": selected["background"],
                "accent_fg_color": selected["text"],
                "destructive_bg_color": gtk["error"],
                "destructive_fg_color": on_accent,
                "success_bg_color": gtk["success"],
                "success_fg_color": on_accent,
                "warning_bg_color": gtk["warning"],
                "warning_fg_color": on_accent,
                "error_bg_color": gtk["error"],
                "error_fg_color": on_accent,
                "card_bg_color": gtk["base"],
                "sidebar_bg_color": gtk["window"],
                "thumbnail_bg_color": gtk["base"],
            }
            with self.subTest(rel=rel):
                for name, value in expected.items():
                    self.assertIn(f"@define-color {name} {value};", text)

    def test_gtk4_covers_popover_menu_modelbutton_and_widgets(self):
        for rel in ("gtk-4.0/gtk.css",):
            text = self.read(rel)
            with self.subTest(rel=rel):
                for selector in (
                    "popover.menu", "modelbutton", "modelbutton:hover",
                    "modelbutton:disabled", "dialog", "tooltip",
                    "checkbutton", "switch", "switch:checked", "scale trough",
                    "scale highlight", "scale slider", "scrollbar slider",
                    "combobox", "dropdown", "notebook tab", "textview",
                    "selection", "entry placeholder", ":disabled",
                ):
                    self.assertIn(selector, text)
                # O GTK4 não desenha o `menu` do GTK3; o menu dele é o popover.
                self.assertNotIn("menuitem {", text)

    def test_gtk3_covers_menu_and_the_native_widgets(self):
        for rel in ("gtk-3.0/gtk.css",):
            text = self.read(rel)
            with self.subTest(rel=rel):
                for selector in (
                    "menu {", "menuitem {", "menuitem:hover", "menuitem:disabled",
                    "check", "radio", "switch", "switch:checked", "scale trough",
                    "scale highlight", "scale slider", "scrollbar slider",
                    "combobox", "notebook tab", "dialog", "tooltip", "selection",
                    "entry placeholder", ":disabled", "treeview header button",
                    "scale marks", "scale value",
                ):
                    self.assertIn(selector, text)
                self.assertIn("popover.menu", text)  # apps GTK3 com libadwaita
                self.assertIn("popover.menu > contents", text)
                self.assertNotIn("modelbutton", text)
                self.assertNotIn("notebook > stack", text)

    def test_gtk4_hover_in_popover_menu_beats_libadwaita(self):
        for rel in ("gtk-4.0/gtk.css", "mono/gtk-4.0/gtk.css"):
            text = self.read(rel)
            hover = re.search(
                r"(?m)^popover\.menu modelbutton:hover,\n"
                r"popover\.menu modelbutton:selected,\n"
                r"popover\.menu modelbutton:active \{([^}]*)\}",
                text,
            )
            selected = re.search(
                r"(?m)^popover\.menu modelbutton:selected \{([^}]*)\}", text)
            with self.subTest(rel=rel):
                self.assertIsNotNone(hover)
                self.assertIn("background-color: @theme_hover_bg_color;", hover.group(1))
                self.assertIn("background-image: none;", hover.group(1))
                self.assertIn("color: @theme_fg_color;", hover.group(1))
                self.assertIsNotNone(selected)
                self.assertIn("background-color: @accent_bg_color;", selected.group(1))
                self.assertIn("color: @accent_fg_color;", selected.group(1))
                self.assertIn("popover.menu modelbutton:hover accelerator", text)

    def test_popover_menu_has_one_border_and_compact_padding(self):
        shadow = mt.rgba_css(TOKENS["palette"]["navy-deep"], 0.32)
        for rel in (
            "gtk-3.0/gtk.css",
            "gtk-4.0/gtk.css",
        ):
            text = self.read(rel)
            popover = css_rule(text, "popover.menu")
            contents = css_rule(text, "popover.menu > contents")
            with self.subTest(rel=rel):
                self.assertIn("padding: 0;", popover)
                self.assertIn("border: 1px solid @borders;", popover)
                self.assertIn("border-radius: 10px;", popover)
                self.assertIn(f"box-shadow: 0 4px 12px {shadow};", popover)
                self.assertIn("padding: 2px;", contents)
                self.assertIn("border: none;", contents)
                self.assertIn("border-radius: 10px;", contents)
                self.assertIn("box-shadow: none;", contents)

    def test_menu_items_are_dense_without_touching_hover(self):
        for rel in ("gtk-4.0/gtk.css", "mono/gtk-4.0/gtk.css"):
            text = self.read(rel)
            item = css_rule(text, "popover.menu modelbutton, modelbutton")
            separator = css_rule(text, "popover.menu separator")
            with self.subTest(rel=rel):
                self.assertIn("padding: 3px 8px;", item)
                self.assertIn("min-height: 0;", item)
                self.assertIn("margin: 2px 0;", separator)
        for rel in ("gtk-3.0/gtk.css", "mono/gtk-3.0/gtk.css"):
            text = self.read(rel)
            item = css_rule(text, "menuitem")
            with self.subTest(rel=rel):
                self.assertIn("padding: 3px 8px;", item)
                self.assertIn("min-height: 0;", item)

    def test_gtk4_content_areas_use_the_window_background(self):
        for rel in ("gtk-4.0/gtk.css", "mono/gtk-4.0/gtk.css"):
            text = self.read(rel)
            content = css_rule(text, "scrolledwindow, viewport, notebook > stack")
            with self.subTest(rel=rel):
                self.assertIn("background-color: @theme_bg_color;", content)
                self.assertIn("background-image: none;", content)

    def test_scrollbar_slider_counts_the_gtk4_native_border(self):
        # GTK4 desenha o slider com 4px de borda transparente por lado; o
        # min-width conta a caixa de conteúdo e precisa somar a borda.
        for rel, size in (("gtk-3.0/gtk.css", 6), ("gtk-4.0/gtk.css", 14)):
            with self.subTest(rel=rel):
                slider = css_rule(self.read(rel), "scrollbar slider")
                self.assertIn(f"min-width: {size}px;", slider)
                self.assertIn(f"min-height: {size}px;", slider)

    def test_scale_slider_counts_the_gtk4_native_margin(self):
        # A margem -9px do slider nativo do GTK4 exige mínimo 18px para não
        # produzir "reported min width -2"; o GTK3 aceita o slider de 14px.
        for rel, size in (("gtk-3.0/gtk.css", 14), ("gtk-4.0/gtk.css", 18)):
            with self.subTest(rel=rel):
                slider = css_rule(self.read(rel), "scale slider")
                self.assertIn(f"min-width: {size}px;", slider)
                self.assertIn(f"min-height: {size}px;", slider)

    def test_native_widgets_disable_background_images(self):
        common = (
            "window, .background",
            "window headerbar",
            "button",
            "entry, spinbutton",
            "list, treeview, .view",
            "popover, popover.background, popover.menu",
            "popover > contents, popover.background > contents, popover.menu > contents",
            "notebook",
            "notebook > header, notebook header",
            "scale trough",
            "scale highlight",
            "scale slider",
            "switch",
            "switch:checked",
            "switch slider",
            "switch:checked slider",
            "scrollbar",
            "scrollbar trough",
            "scrollbar slider",
        )
        gtk3 = common + ("menu", "menuitem", "menuitem:hover")
        gtk4 = common + ("popover.menu modelbutton, modelbutton",)
        for rel in ("gtk-3.0/gtk.css",):
            text = self.read(rel)
            for selector in gtk3:
                with self.subTest(rel=rel, selector=selector):
                    self.assertIn("background-image: none;", css_rule(text, selector))
        for rel in ("gtk-4.0/gtk.css", "mono/gtk-4.0/gtk.css"):
            text = self.read(rel)
            for selector in gtk4:
                with self.subTest(rel=rel, selector=selector):
                    self.assertIn("background-image: none;", css_rule(text, selector))

    def test_font_family_comes_from_the_token(self):
        family = TOKENS["platform"]["gtk"]["font"]["family"]
        expected = f"font-family: {family};"
        for rel in (
            "gtk-3.0/gtk.css",
            "gtk-4.0/gtk.css",
            "mono/gtk-3.0/gtk.css", "mono/gtk-4.0/gtk.css",
        ):
            with self.subTest(rel=rel):
                self.assertIn(expected, self.read(rel))

    def test_settings_ini_has_the_font_icons_and_dark_theme(self):
        gtk = TOKENS["platform"]["gtk"]
        font = gtk["font"]
        for rel in ("gtk-3.0/settings.ini", "gtk-4.0/settings.ini"):
            text = self.read(rel)
            with self.subTest(rel=rel):
                self.assertIn("[Settings]", text)
                self.assertIn("gtk-application-prefer-dark-theme=true", text)
                self.assertIn(
                    f"gtk-font-name={font['family'].replace('\"', '')} {font['size']}", text)
                self.assertIn("gtk-icon-theme-name=Papirus-Dark", text)
                # Resíduo do Breeze e valor da máquina não entram no gerado.
                self.assertNotIn("gtk-modules", text)
                self.assertNotIn("gtk-xft-dpi", text)

    def test_gtk3_settings_has_the_gtk3_only_keys(self):
        text = self.read("gtk-3.0/settings.ini")
        gtk4 = self.read("gtk-4.0/settings.ini")
        for key in (
            "gtk-button-images=true",
            "gtk-menu-images=true",
            "gtk-toolbar-style=3",
            "gtk-primary-button-warps-slider=true",
            "gtk-cursor-blink=true",
            "gtk-cursor-blink-time=1000",
        ):
            with self.subTest(key=key):
                self.assertIn(key, text)
                self.assertNotIn(key, gtk4)

    def test_mono_gtk_keeps_the_named_colors(self):
        mono = mt.mono_tokens(TOKENS)["platform"]["gtk"]["dark"]
        text = self.read("mono/gtk-4.0/gtk.css")
        self.assertIn(f"@define-color window_bg_color {mono['window']};", text)
        self.assertIn(f"@define-color accent_bg_color {mono['selected']['background']};", text)
        self.assertIn("popover.menu", text)
        self.assertIn("modelbutton", text)

    def test_widget_geometry_comes_from_the_tokens(self):
        geom = TOKENS["geometry"]
        text = self.read("gtk-3.0/gtk.css")
        button = css_rule(text, "button")
        headerbar = css_rule(text, "window headerbar")
        entry = css_rule(text, "entry, spinbutton")
        notebook_tab = css_rule(text, "notebook tab")
        dialog_action = css_rule(text, "dialog .dialog-action-area button, .dialog-action-area button")
        self.assertIn(f"min-height: {geom['controlHeight']}px;", button)
        self.assertIn(f"padding: {geom['buttonPadding']};", button)
        self.assertIn(f"min-height: {geom['headerbarHeight']}px;", headerbar)
        # O libadwaita carrega depois do gtk.css; sem `window` na frente e sem
        # zerar o padding do windowhandle a headerbar mantém a altura do Adwaita.
        handle = css_rule(text, "window headerbar > windowhandle > box")
        self.assertIn("padding: 0 6px;", handle)
        self.assertIn(f"min-height: {geom['controlHeight']}px;", entry)
        self.assertIn(f"padding: {geom['entryPadding']};", entry)
        self.assertIn(f"padding: {geom['tabPadding']};", notebook_tab)
        self.assertIn(f"min-height: {geom['controlHeight']}px;", notebook_tab)
        # O botão do diálogo e a aba não podem herdar o default do libadwaita.
        self.assertIn(f"min-height: {geom['controlHeight']}px;", dialog_action)
        self.assertIn(f"padding: {geom['buttonPadding']};", dialog_action)

    def test_destructive_and_error_use_the_accent_not_red(self):
        gtk = TOKENS["platform"]["gtk"]["dark"]
        text = self.read("gtk-3.0/gtk.css")
        self.assertEqual(gtk["error"], gtk["accent"])
        self.assertNotEqual(gtk["error"], "#f87171")
        for name in ("destructive_bg_color", "destructive_color",
                     "error_bg_color", "error_color"):
            with self.subTest(name=name):
                self.assertIn(f"@define-color {name} {gtk['accent']};", text)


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
                         "menupopup", ".menupopup-arrowscrollbox", "#urlbar",
                         "#urlbar-input-container",
                         "#TabsToolbar", "#urlbar-background",
                         "#PersonalToolbar", "#sidebar-splitter", "#appMenu-popup",
                         ".urlbarView-row[selected]", ".panel-arrowcontent"):
            with self.subTest(selector=selector):
                self.assertIn(selector, chrome)
        # O fundo nativo da urlbar usa gradiente; sem zerar a imagem o foco
        # deixa a barra branca por cima da cor do tema.
        self.assertIn("background-image: none !important;",
                      css_rule(chrome, "#urlbar-background"))
        self.assertIn(
            "background-image: none !important;",
            css_rule(chrome, "#urlbar[focused='true'] > #urlbar-background, "
                            "#searchbar:focus-within"),
        )
        content = self.read("firefox/userContent.css")
        self.assertIn("@-moz-document", content)
        self.assertIn(firefox["contentBackground"], content)
        self.assertIn(firefox["contentText"], content)
        for selector in ("#errorPageContainer", "#newtab-search-text",
                         ".top-site-outer .tile", "about:newtab", "about:home"):
            with self.subTest(selector=selector):
                self.assertIn(selector, content)
        self.assertNotIn("@media (prefers-color-scheme: light)", chrome)
        self.assertNotIn("@media (prefers-color-scheme: light)", content)

    def test_new_tab_uses_the_desktop_wallpaper_and_blank_stays_flat(self):
        firefox = TOKENS["platform"]["firefox"]
        wallpaper = TOKENS["wallpaper"]["background"]
        content = self.read("firefox/userContent.css")
        self.assertIn('--luna-wallpaper: url("redemoinho-wallpaper.png");', content)
        self.assertIn(f"background-color: {wallpaper} !important;", content)
        for rule in (
            "background-image: var(--luna-wallpaper) !important;",
            "background-size: cover !important;",
            "background-position: center center !important;",
            "background-repeat: no-repeat !important;",
            "background-attachment: fixed !important;",
        ):
            with self.subTest(rule=rule):
                self.assertIn(rule, content)

        # url() exige o endereço exato; a nova aba carrega about:newtab com
        # fragmento, então só o prefixo casa (bug visto no Firefox 161).
        newtab = re.search(
            r"@-moz-document url-prefix\('about:newtab'\), "
            r"url-prefix\('about:home'\) \{(.+?)\n\}",
            content,
            re.S,
        )
        self.assertIsNotNone(newtab)
        block = newtab.group(1)
        self.assertIn("background-image: var(--luna-wallpaper) !important;", block)
        self.assertIn(f"background-color: {wallpaper} !important;", block)
        for selector in ("#root", "#root > *", ".outer-wrapper", ".activity-stream",
                         ".main-content"):
            with self.subTest(selector=selector):
                self.assertIn(selector, block)

        blank = re.search(
            r"@-moz-document url\('about:blank'\) \{(.+?)\n\}", content, re.S)
        self.assertIsNotNone(blank)
        flat = blank.group(1)
        self.assertIn(
            f"background-color: {firefox['contentBackground']} !important;", flat)
        self.assertNotIn("background-image", flat)
        self.assertNotIn("redemoinho-wallpaper.png", flat)


class YaziTests(BuildCase):
    def test_theme_toml_is_valid_in_color_and_mono(self):
        for rel, mono in (("yazi/theme.toml", False), ("mono/yazi/theme.toml", True)):
            data = tomllib.loads(self.read(rel))
            with self.subTest(rel=rel):
                for section in ("app", "mgr", "mode", "status", "pick", "input",
                                "notify", "filetype"):
                    self.assertIn(section, data)
                self.assertEqual(data["app"]["overall"]["bg"], TOKENS["terminal"]["bg"]
                                 if not mono else mt.mono_hex(TOKENS["terminal"]["bg"]))
                self.assertGreaterEqual(len(data["filetype"]["rules"]), 5)
                self.assertEqual(data["filetype"]["rules"][0]["url"], "*/")
                self.assertEqual(data["filetype"]["rules"][-1]["url"], "*")

    def test_theme_toml_uses_the_token_palette(self):
        data = tomllib.loads(self.read("yazi/theme.toml"))
        dark = TOKENS["theme"]["dark"]
        self.assertEqual(data["mgr"]["cwd"]["fg"], dark["accent"])
        self.assertEqual(data["mode"]["normal_main"]["bg"], dark["accent"])
        self.assertEqual(data["status"]["perm_read"]["fg"], dark["ok"])
        self.assertEqual(data["status"]["perm_write"]["fg"], dark["warn"])
        self.assertEqual(data["status"]["perm_exec"]["fg"], dark["bad"])


class DunstTests(BuildCase):
    def config(self) -> configparser.RawConfigParser:
        parser = configparser.RawConfigParser()
        parser.read_string(self.read("dunst/dunstrc"))
        return parser

    def test_base_settings_and_header(self):
        text = self.read("dunst/dunstrc")
        self.assertIn(mt.HEADER, text)
        cfg = self.config()
        self.assertEqual(cfg.get("global", "follow"), "mouse")
        self.assertEqual(cfg.get("global", "height"), "(0, 120)")
        self.assertEqual(cfg.get("global", "offset"), "(12, 12)")
        self.assertEqual(cfg.get("global", "corner_radius"), "8")
        self.assertEqual(cfg.get("global", "max_icon_size"), "22")
        self.assertEqual(cfg.get("experimental", "pause_on_mouse_over"), "true")

    def test_three_urgencies_expire_in_five_seconds(self):
        cfg = self.config()
        for section in ("urgency_low", "urgency_normal", "urgency_critical"):
            with self.subTest(section=section):
                self.assertEqual(cfg.get(section, "timeout"), "5s")

    def test_app_timeout_is_overridden_by_a_glob_rule(self):
        text = self.read("dunst/dunstrc")
        cfg = self.config()
        self.assertEqual(cfg.get("timeout-5s", "summary").strip('"'), "*")
        self.assertEqual(cfg.get("timeout-5s", "override_dbus_timeout"), "5s")
        # `summary~` é sintaxe do mako; no dunst a regra é glob em `summary`.
        self.assertNotIn("summary~", text)

    def test_colors_come_from_the_waybar_tokens(self):
        cfg = self.config()
        bar = TOKENS["platform"]["waybar"]
        expected = {
            "urgency_low": {
                "background": f'"{bar["background"]}"',
                "foreground": f'"{bar["muted"]}"',
                "frame_color": f'"{bar["separator"]}"',
                "highlight": f'"{bar["icon"]}"',
            },
            "urgency_normal": {
                "background": f'"{bar["background"]}"',
                "foreground": f'"{bar["text"]}"',
                "frame_color": f'"{bar["separator"]}"',
                "highlight": f'"{bar["icon"]}"',
            },
            "urgency_critical": {
                "background": f'"{bar["background"]}"',
                "foreground": f'"{bar["focused"]["text"]}"',
                "frame_color": f'"{bar["critical"]}"',
                "highlight": f'"{bar["critical"]}"',
            },
        }
        for section, values in expected.items():
            for key, value in values.items():
                with self.subTest(section=section, key=key):
                    self.assertEqual(cfg.get(section, key), value)


class HerdrTests(BuildCase):
    def test_fragment_has_the_theme_tables_and_accent(self):
        text = self.read("herdr/redemoinho.toml")
        for table in ("[theme]", "[theme.custom]"):
            with self.subTest(table=table):
                self.assertIn(f"{table}\n", text)
        self.assertIn('name = "catppuccin"', text)
        self.assertIn('accent = "#8fd0f0"', text)
        self.assertIn(mt.HEADER, text)
        self.assertNotIn("[ui]", text)
        self.assertNotIn("[theme.custom.light]", text)

    def test_roles_come_from_tokens_in_lowercase(self):
        data = tomllib.loads(self.read("herdr/redemoinho.toml"))
        custom = data["theme"]["custom"]
        dark = mt.herdr_palette(TOKENS)
        self.assertEqual(set(dark), set(mt.HERDR_ROLES))
        for role in mt.HERDR_ROLES:
            with self.subTest(role=role):
                self.assertEqual(custom[role], dark[role])
        self.assertEqual(dark["accent"], TOKENS["theme"]["dark"]["accent"])
        self.assertEqual(dark["blue"], TOKENS["terminal"]["ansi"][4])
        self.assertEqual(dark["teal"], TOKENS["terminal"]["ansi"][6])
        self.assertEqual(dark["mauve"], TOKENS["terminal"]["ansi"][13])
        self.assertEqual(dark["peach"], TOKENS["terminal"]["ansi"][11])
        for color in dark.values():
            with self.subTest(color=color):
                self.assertRegex(color, r"^#[0-9a-f]{6}$")


class OpenCodeThemeTests(BuildCase):
    def data(self) -> dict:
        return json.loads(self.read("opencode/redemoinho.json"))

    def test_schema_base_and_modes(self):
        data = self.data()
        self.assertEqual(data["$schema"], "https://opencode.ai/theme.json")
        self.assertIn("base", data)
        self.assertIn("dark", data)
        self.assertNotIn("light", data)
        self.assertEqual(set(data["dark"]["hue"]),
                         set(mt.OPENCODE_HUES) | set(mt.OPENCODE_HUE_ALIASES))
        for alias in mt.OPENCODE_HUE_ALIASES:
            with self.subTest(alias=alias):
                self.assertRegex(data["dark"]["hue"][alias], r"^\$hue\.[a-z]+$")

    def test_base_has_every_token_group(self):
        base = self.data()["base"]
        for group in ("text", "background", "border", "scrollbar", "diff",
                      "syntax", "markdown", "@dialog", "categorical"):
            with self.subTest(group=group):
                self.assertIn(group, base)
        for key in ("base", "muted", "faint", "action", "formfield", "feedback"):
            self.assertIn(key, base["text"])
        for action in ("primary", "secondary", "destructive"):
            self.assertIn(action, base["text"]["action"])
            self.assertIn(action, base["background"]["action"])
        for key in ("base", "raised", "action", "formfield", "feedback"):
            self.assertIn(key, base["background"])
        for state in ("base", "high", "max"):
            self.assertIn(state, base["background"]["raised"])
        for section in ("text", "background", "highlight", "lineNumber"):
            self.assertIn(section, base["diff"])
        for key in ("comment", "keyword", "function", "variable", "string",
                    "number", "type", "operator", "punctuation"):
            self.assertIn(key, base["syntax"])
        for key in ("text", "heading", "link", "linkText", "code", "blockQuote",
                    "emphasis", "strong", "horizontalRule", "listItem",
                    "listEnumeration", "image", "imageText", "codeBlock"):
            self.assertIn(key, base["markdown"])
        self.assertEqual(base["@dialog"]["background"]["base"],
                         "$background.raised.base")

    def test_hue_palettes_have_all_nine_steps(self):
        steps = [str(step) for step in range(100, 1000, 100)]
        for hue in mt.OPENCODE_HUES:
            values = self.data()["dark"]["hue"][hue]
            with self.subTest(hue=hue):
                self.assertEqual(list(values), steps)
                for color in values.values():
                    self.assertRegex(color, r"^#[0-9a-f]{6}$")

    def test_hue_direction_follows_the_mode(self):
        for hue in mt.OPENCODE_HUES:
            values = self.data()["dark"]["hue"][hue]
            lums = [mt.relative_luminance(values[str(step)])
                    for step in range(100, 1000, 100)]
            with self.subTest(hue=hue):
                lums = [-value for value in lums]
                for previous, current in zip(lums, lums[1:]):
                    self.assertLessEqual(previous, current + 1e-9)

    def test_categorical_only_uses_known_names(self):
        valid = set(mt.OPENCODE_HUES) | {"accent", "interactive", "neutral"}
        for hue in self.data()["base"]["categorical"]:
            with self.subTest(hue=hue):
                self.assertIn(hue, valid)

    def test_luna_colors_reach_the_semantic_groups(self):
        data = self.data()
        dark = TOKENS["theme"]["dark"]
        base = data["base"]
        self.assertEqual(base["background"]["base"], dark["bg"])
        self.assertEqual(base["background"]["raised"]["base"], dark["surface"])
        self.assertEqual(base["text"]["base"], dark["text"])
        self.assertEqual(base["text"]["muted"], dark["muted"])
        self.assertEqual(base["border"]["base"], dark["line"])
        self.assertEqual(base["diff"]["text"]["added"], dark["ok"])
        self.assertEqual(base["diff"]["text"]["removed"], dark["bad"])
        self.assertEqual(base["syntax"]["comment"], dark["muted"])
        self.assertEqual(base["syntax"]["string"], dark["ok"])
        self.assertEqual(base["syntax"]["number"], dark["warn"])
        self.assertEqual(base["markdown"]["heading"], dark["accent"])

    def test_selected_item_text_contrasts_with_highlight(self):
        # Bug corrigido: o texto do item selecionado/em foco não pode ser a
        # mesma cor do fundo de destaque (a letra sumia no highlight).
        base = self.data()["base"]
        text_primary = base["text"]["action"]["primary"]
        bg_primary = base["background"]["action"]["primary"]
        for state in ("$focused", "$selected"):
            with self.subTest(state=state):
                self.assertNotEqual(text_primary[state], bg_primary[state])
                self.assertGreaterEqual(
                    contrast(text_primary[state], bg_primary[state]), 4.5)

    def test_every_color_is_hex_transparent_or_a_reference(self):
        data = self.data()
        hue_names = set(mt.OPENCODE_HUES) | set(mt.OPENCODE_HUE_ALIASES)
        found: list[tuple[str, str]] = []

        def walk(item, path: str) -> None:
            if isinstance(item, dict):
                for key, value in item.items():
                    walk(value, f"{path}.{key}" if path else key)
            elif isinstance(item, list):
                for index, value in enumerate(item):
                    walk(value, f"{path}[{index}]")
            elif isinstance(item, str) and path != "$schema" and not path.startswith("base.categorical"):
                found.append((path, item))

        walk(data, "")
        for path, value in found:
            with self.subTest(path=path, value=value):
                if value.startswith("$hue."):
                    self.assertIn(value.split(".")[1], hue_names)
                elif value.startswith("$"):
                    self.assertRegex(value, r"^\$[a-z]+\.")
                else:
                    self.assertTrue(
                        value == "transparent" or re.fullmatch(r"#[0-9a-f]{6}", value),
                        value,
                    )

    def test_json_is_deterministic(self):
        self.assertEqual(self.read("opencode/redemoinho.json"),
                         mt.opencode_theme(TOKENS))


class ClaudeThemeTests(BuildCase):
    def data(self) -> dict:
        return json.loads(self.read("claude/redemoinho.json"))

    def test_header_and_base(self):
        data = self.data()
        self.assertEqual(data["name"], "Redemoinho")
        self.assertEqual(data["base"], "dark")
        self.assertIn("overrides", data)

    def test_overrides_cover_text_status_input_and_subagents(self):
        overrides = self.data()["overrides"]
        for token in (
            "claude", "text", "inverseText", "inactive", "subtle", "suggestion",
            "permission", "remember", "success", "error", "warning", "merged",
            "promptBorder", "planMode", "autoAccept", "bashBorder", "ide",
            "fastMode", "effortUltra", "diffAdded", "diffRemoved",
            "diffAddedDimmed", "diffRemovedDimmed", "diffAddedWord",
            "diffRemovedWord", "userMessageBackground", "userMessageBackgroundHover",
            "bashMessageBackgroundColor", "memoryBackgroundColor", "selectionBg",
            "composerSidebarBackground", "rate_limit_fill", "rate_limit_empty",
            "briefLabelYou", "briefLabelClaude",
        ):
            with self.subTest(token=token):
                self.assertIn(token, overrides)
        for hue in ("red", "blue", "green", "yellow", "purple", "orange", "pink", "cyan"):
            with self.subTest(hue=hue):
                self.assertIn(f"{hue}_FOR_SUBAGENTS_ONLY", overrides)

    def test_colors_are_valid_and_come_from_the_palette(self):
        overrides = self.data()["overrides"]
        dark = TOKENS["theme"]["dark"]
        self.assertEqual(overrides["claude"], dark["accent"])
        self.assertEqual(overrides["text"], dark["text"])
        self.assertEqual(overrides["inverseText"], dark["onAccent"])
        self.assertEqual(overrides["success"], dark["ok"])
        self.assertEqual(overrides["error"], dark["bad"])
        self.assertEqual(overrides["warning"], dark["warn"])
        self.assertEqual(overrides["selectionBg"], dark["accent"])
        for token, value in overrides.items():
            with self.subTest(token=token):
                self.assertRegex(value, r"^#[0-9a-f]{6}$")

    def test_selection_text_contrasts_with_selection_background(self):
        # O texto selecionado (inverseText) precisa contrastar com o fundo de
        # seleção (selectionBg); nunca a mesma cor nos dois.
        overrides = self.data()["overrides"]
        self.assertNotEqual(overrides["inverseText"], overrides["selectionBg"])
        self.assertGreaterEqual(
            contrast(overrides["inverseText"], overrides["selectionBg"]), 4.5)

    def test_json_is_deterministic(self):
        self.assertEqual(self.read("claude/redemoinho.json"), mt.claude_theme(TOKENS))


class ClaudeStatuslineTests(unittest.TestCase):
    SCRIPT = ROOT / "brand/desktop/claude-statusline.py"

    def run_statusline(self, payload: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(self.SCRIPT)],
            input=payload,
            capture_output=True,
            text=True,
            check=False,
        )

    def plain(self, text: str) -> str:
        return re.sub(r"\x1b\[[0-9;]*m", "", text)

    def test_minimal_and_invalid_input_still_print_a_line(self):
        for payload in ("", "{}", '{"model": {}}', "not json"):
            with self.subTest(payload=payload):
                result = self.run_statusline(payload)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(result.stdout.strip())
                self.assertNotIn("Traceback", result.stderr)

    def test_shows_model_repo_branch_and_context(self):
        payload = json.dumps({
            "model": {"display_name": "Flash"},
            "workspace": {
                "current_dir": "/tmp/redemoinho",
                "project_dir": "/tmp/redemoinho",
                "repo": {"name": "redemoinho"},
            },
            "worktree": {"branch": "desktop/themes"},
            "context_window": {"used_percentage": 42},
        })
        result = self.run_statusline(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("\x1b[38;2;", result.stdout)
        text = self.plain(result.stdout)
        for chunk in ("Flash", "redemoinho", "desktop/themes", "42%"):
            with self.subTest(chunk=chunk):
                self.assertIn(chunk, text)

    def test_context_falls_back_to_current_usage(self):
        payload = json.dumps({
            "context_window": {
                "context_window_size": 200000,
                "current_usage": {"input_tokens": 100000},
            }
        })
        result = self.run_statusline(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("50%", self.plain(result.stdout))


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


class ActionIconTests(BuildCase):
    def test_action_icons_use_the_waybar_text_color(self):
        color = TOKENS["platform"]["waybar"]["text"]
        for name in mt.ACTION_ICONS:
            rel = f"rofi/actions/{name}.svg"
            text = self.read(rel)
            with self.subTest(rel=rel):
                self.assertIn(f'stroke="{color}"', text)
                self.assertNotIn("currentColor", text)
                self.assertTrue(text.startswith("<!--"))
                self.assertIn(mt.HEADER, text)
                self.assertIn("<svg ", text)

    def test_mono_has_no_action_icons(self):
        names = {path.relative_to(self.out).as_posix() for path in self.files}
        self.assertFalse({name for name in names if name.startswith("mono/rofi/actions/")})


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
        # O `:root` continua na pilha mono do Linux.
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

    def test_check_covers_the_mono_variant(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "dist"
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(mt.main(["--out", str(out)]), 0)

            target = out / "mono/ghostty/redemoinho"
            original = target.read_text(encoding="utf-8")
            target.write_text(original + "# alterado\n", encoding="utf-8")
            errors = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                self.assertEqual(mt.main(["--out", str(out), "--check"]), 1)
            self.assertIn("difere: mono/ghostty/redemoinho", errors.getvalue())

            target.write_text(original, encoding="utf-8")
            (out / "mono/yazi/theme.toml").unlink()
            errors = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                self.assertEqual(mt.main(["--out", str(out), "--check"]), 1)
            self.assertIn("falta: mono/yazi/theme.toml", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
