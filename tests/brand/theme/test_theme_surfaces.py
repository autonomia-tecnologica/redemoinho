"""Superfícies de terminal e desktop geradas pelo `make_theme.py`.

Cobre Ghostty, Sway, Swaylock, Waybar, KDE, Firefox, Yazi e Dunst. Os fixtures
compartilhados estão em `theme_support.py`.

Rodar: python3 -m unittest discover -s tests/brand/theme -p 'test_*.py'
"""
from __future__ import annotations

import colorsys
import configparser
import json
import re
import tomllib
import unittest

from theme_support import (
    TOKENS,
    BuildCase,
    contrast,
    css_rule,
    hex_colors,
    ini_section,
    mt,
)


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


class SwayTests(BuildCase):
    def test_colors_include_variables_and_client_states(self):
        text = self.read("sway/redemoinho-colors.conf")
        sway = TOKENS["platform"]["sway"]
        self.assertIn(f"set $luna-bg {sway['background']}", text)
        self.assertIn(
            f"set $luna-font {mt.ui_font(TOKENS, mt.desktop_size(TOKENS, 'body'))}", text)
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


class SwaylockTests(BuildCase):
    def config(self) -> dict[str, str]:
        values: dict[str, str] = {}
        for line in self.read("swaylock/config").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            key, sep, value = line.partition("=")
            self.assertEqual(sep, "=", line)
            self.assertNotIn(key, values)
            values[key] = value
        return values

    def test_colors_and_font_come_from_tokens(self):
        cfg = self.config()
        dark = TOKENS["theme"]["dark"]
        self.assertEqual(cfg["color"], TOKENS["wallpaper"]["background"])
        self.assertEqual(cfg["font"], mt.ui_family(TOKENS))
        self.assertEqual(cfg["font-size"], str(mt.pt_to_px(mt.desktop_size(TOKENS, "body"))))
        self.assertEqual(cfg["ring-color"], dark["accent"])
        self.assertEqual(cfg["ring-ver-color"], dark["accent"])
        self.assertEqual(cfg["ring-wrong-color"], dark["bad"])
        self.assertEqual(cfg["text-color"], dark["text"])
        self.assertEqual(cfg["text-wrong-color"], dark["bad"])
        self.assertEqual(cfg["inside-color"], dark["surface"])
        self.assertEqual(cfg["inside-wrong-color"], dark["surface"])
        tokens_colors = hex_colors(TOKENS)
        for key, value in cfg.items():
            if key in ("font", "font-size"):
                continue
            with self.subTest(key=key):
                self.assertIn(value, tokens_colors)

    def test_config_is_generated_and_never_uses_white(self):
        text = self.read("swaylock/config")
        self.assertIn(mt.HEADER, text)
        self.assertNotIn("#ffffff", text.lower())


class WaybarTests(BuildCase):
    MODULES = (
        "#workspaces button", "#mode", "#image", "#custom-terminal",
        "#custom-browser", "#custom-email", "#custom-files", "#custom-disk",
        "#custom-disk-removable", "#custom-memory", "#custom-cpu", "#custom-temp",
        "#network", "#pulseaudio", "#tray", "#clock", "#custom-power",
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
            f"#custom-terminal, #custom-browser, #custom-email, #custom-files, "
            f"#network {{ color: {bar['icon']}; }}",
            text,
        )
        self.assertIn(f'font-family: "{mt.ui_family(TOKENS)}";', text)
        self.assertIn(f"font-size: {mt.pt_to_px(mt.desktop_size(TOKENS, 'bar'))}px;", text)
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
            f"#custom-power, #network {{ font-family: {bar['iconFamily']}; "
            f"font-size: {bar['iconSize']}px; }}",
            text,
        )
        # Propo mantém o desenho cheio; a UI usa a fonte de leitura do sistema.
        self.assertIn("Propo", bar["iconFamily"])
        self.assertIn(f'font-family: "{mt.ui_family(TOKENS)}";', text)
        self.assertNotEqual(bar["iconSize"], mt.pt_to_px(mt.desktop_size(TOKENS, "bar")))
        self.assertIn(f"font-size: {mt.pt_to_px(mt.desktop_size(TOKENS, 'bar'))}px;", text)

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

    def test_ui_font_reaches_the_bar_text(self):
        text = self.read("waybar/style.css")
        bar = TOKENS["platform"]["waybar"]
        ui_family = f'"{mt.ui_family(TOKENS)}"'
        families = re.findall(r"font-family:\s*([^;]+);", text)
        # O texto é a UI do sistema; a única outra família é a de ícone,
        # declarada uma vez na regra só-ícone (Hack Nerd Font Propo).
        self.assertIn(f"* {{\n    font-family: {ui_family};", text)
        self.assertEqual(families.count(ui_family), 1)
        self.assertEqual(families.count(bar["iconFamily"]), 1)
        self.assertEqual(set(families), {ui_family, bar["iconFamily"]})


class KdeTests(BuildCase):
    def test_sections_and_selection(self):
        for rel, mode in (
            ("kde/Redemoinho.colors", "dark"),
        ):
            text = self.read(rel)
            for section in (
                "General", "Colors:Window", "Colors:View", "Colors:Button",
                "Colors:Header", "Colors:Header][Inactive", "Colors:Selection",
                "Colors:Tooltip", "Colors:Complementary",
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

    def test_fonts_are_serialized_for_the_kde_apps(self):
        text = self.read("kde/fonts.ini")
        self.assertIn("[General]", text)
        self.assertIn(f"font={mt.ui_family(TOKENS)},"
                      f"{mt.desktop_size(TOKENS, 'body')},"
                      "-1,5,400,0,0,0,0,0,0,0,0,0,0,1,,0,0", text)
        self.assertIn(f"fixed={mt.mono_family(TOKENS)},"
                      f"{mt.desktop_size(TOKENS, 'body')},"
                      "-1,5,400,0,0,0,0,0,0,0,0,0,0,1,,0,0", text)
        self.assertIn("[WM]", text)
        self.assertIn("activeFont=", text)

    def test_negative_is_the_dull_state_red(self):
        text = self.read("kde/Redemoinho.colors")
        kde = TOKENS["platform"]["kde"]["dark"]
        # Architect decision: destructive/error uses the dull state
        # red of the theme, the same value on every surface.
        self.assertEqual(kde["bad"], TOKENS["theme"]["dark"]["bad"])
        self.assertEqual(kde["ok"], TOKENS["theme"]["dark"]["ok"])
        self.assertEqual(kde["warn"], TOKENS["theme"]["dark"]["warn"])
        for section in ("Window", "View", "Button"):
            with self.subTest(section=section):
                self.assertIn(
                    f"ForegroundNegative={mt.rgb_decimal(kde['bad'])}",
                    ini_section(text, f"Colors:{section}"),
                )

    def test_state_colors_are_one_value_everywhere(self):
        dark = TOKENS["theme"]["dark"]
        platform = TOKENS["platform"]
        self.assertEqual(platform["android"]["dark"]["bad"], dark["bad"])
        self.assertEqual(platform["launcher"]["urgent"], dark["bad"])
        self.assertEqual(platform["waybar"]["critical"], dark["bad"])
        self.assertEqual(platform["waybar"]["urgent"]["background"], dark["bad"])
        self.assertEqual(platform["sway"]["bar"]["urgent"]["background"], dark["bad"])
        self.assertEqual(platform["sway"]["client"]["urgent"]["background"], dark["bad"])
        # The terminal ANSI 1/9 keeps its own dull red.
        self.assertEqual(TOKENS["terminal"]["ansi"][1], "#d96c6c")
        self.assertEqual(TOKENS["terminal"]["ansi"][9], "#f08a8a")

    def test_state_colors_are_dull_and_never_pure_white(self):
        # "Dull": HSL saturation at most 60%; no state is pure white or black.
        dark = TOKENS["theme"]["dark"]
        printed = TOKENS["print"]
        for key in ("ok", "warn", "bad"):
            for source, value in (("dark", dark[key]), ("print", printed[key])):
                with self.subTest(source=source, key=key):
                    r, g, b = (c / 255 for c in mt.hex_rgb(value))
                    _h, light, sat = colorsys.rgb_to_hls(r, g, b)
                    self.assertLessEqual(sat, 0.60, value)
                    self.assertGreater(light, 0.05, value)
                    self.assertLess(light, 0.95, value)
        self.assertNotIn("#ffffff", json.dumps(TOKENS).lower())

    def test_print_colors_reach_aa_on_paper(self):
        printed = TOKENS["print"]
        for key in ("ink", "muted", "accent", "ok", "warn", "bad"):
            for paper in (printed["paper"], TOKENS["palette"]["moon"]):
                with self.subTest(key=key, paper=paper):
                    self.assertGreaterEqual(contrast(printed[key], paper), 4.5)


class FirefoxTests(BuildCase):
    def test_user_js_points_the_newtab_to_the_desktop_wallpaper(self):
        firefox = TOKENS["platform"]["firefox"]
        text = self.read("firefox/user.js")
        self.assertIn(
            'user_pref("browser.newtabpage.activity-stream.newtabWallpapers.wallpaper", '
            f'"{firefox["wallpaper"]}");', text)
        self.assertIn(
            'user_pref("browser.newtabpage.activity-stream.newtabWallpapers.user.enabled", true);',
            text)
        self.assertIn(
            f'customWallpaper.uuid", "{firefox["customWallpaper"]}");', text)
        # O userChrome.css aplica a paleta; o user.js liga o CSS e fixa o escuro.
        self.assertIn('toolkit.legacyUserProfileCustomizations.stylesheets", true);', text)
        self.assertIn('extensions.activeThemeID", "firefox-compact-dark@mozilla.org");', text)
        self.assertIn('browser.theme.content-theme", 0);', text)

    def test_user_chrome_uses_only_luna_color_roles(self):
        text = self.read("firefox/chrome/userChrome.css")
        dark = TOKENS["theme"]["dark"]
        for value in (
            dark["bg"], dark["surface"], dark["text"], dark["muted"],
            dark["primary"], dark["accent"], dark["bad"], dark["hover"],
        ):
            with self.subTest(value=value):
                self.assertIn(value, text)
        self.assertIn("--lwt-accent-color:", text)
        self.assertIn("--toolbar-bgcolor:", text)
        self.assertIn("--tab-selected-bgcolor:", text)
        self.assertIn("--arrowpanel-background:", text)
        self.assertIn("--sidebar-background-color:", text)
        self.assertIn("--newtab-background-color:", text)
        # Firefox 161/Nova: o acento do sistema (roxo) não pode vazar.
        self.assertIn("--toolbox-background-color:", text)
        self.assertIn("--toolbar-background-color:", text)
        self.assertIn("--color-accent-primary:", text)
        self.assertIn(f"--color-accent-primary: {dark['primary']};", text)

    def test_generator_emits_user_js_and_user_chrome(self):
        names = {path.relative_to(self.out).as_posix() for path in self.files}
        firefox = {name for name in names if name.startswith("firefox/")}
        self.assertEqual(firefox, {"firefox/user.js", "firefox/chrome/userChrome.css"})


class YaziTests(BuildCase):
    def test_theme_toml_is_valid(self):
        data = tomllib.loads(self.read("yazi/theme.toml"))
        for section in ("app", "mgr", "mode", "status", "pick", "input",
                        "notify", "filetype"):
            self.assertIn(section, data)
        self.assertEqual(data["app"]["overall"]["bg"], TOKENS["terminal"]["bg"])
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
        self.assertEqual(
            cfg.get("global", "font"),
            mt.ui_font(TOKENS, mt.desktop_size(TOKENS, "notification")),
        )
        self.assertIn("Noto Sans", cfg.get("global", "font"))
        self.assertEqual(cfg.get("global", "notification_limit"), "5")
        self.assertEqual(cfg.get("global", "indicate_hidden"), "yes")
        self.assertEqual(cfg.get("global", "mouse_left_click"), "do_action, close_current")
        self.assertEqual(cfg.get("global", "mouse_middle_click"), "close_current")
        self.assertEqual(cfg.get("global", "mouse_right_click"), "close_current")

    def test_three_urgencies_never_expire(self):
        cfg = self.config()
        for section in ("urgency_low", "urgency_normal", "urgency_critical"):
            with self.subTest(section=section):
                self.assertEqual(cfg.get(section, "timeout"), "0")

    def test_app_timeout_is_overridden_by_a_glob_rule(self):
        text = self.read("dunst/dunstrc")
        cfg = self.config()
        self.assertEqual(cfg.get("timeout-never", "summary").strip('"'), "*")
        self.assertEqual(cfg.get("timeout-never", "override_dbus_timeout"), "0")
        # `summary~` é sintaxe do mako; no dunst a regra é glob em `summary`.
        self.assertNotIn("summary~", text)

    def test_colors_come_from_the_waybar_tokens(self):
        cfg = self.config()
        bar = TOKENS["platform"]["waybar"]
        expected = {
            "urgency_low": {
                "background": f'"{bar["background"]}"',
                "foreground": f'"{bar["text"]}"',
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
                "foreground": f'"{bar["text"]}"',
                "frame_color": f'"{bar["critical"]}"',
                "highlight": f'"{bar["critical"]}"',
            },
        }
        for section, values in expected.items():
            for key, value in values.items():
                with self.subTest(section=section, key=key):
                    self.assertEqual(cfg.get(section, key), value)


if __name__ == "__main__":
    unittest.main()
