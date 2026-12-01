"""Superfícies de terminal e desktop geradas pelo `make_theme.py`.

Cobre Ghostty, Mono, Sway, Waybar, KDE, Firefox, Yazi e Dunst. Os fixtures
compartilhados estão em `theme_support.py`.

Rodar: python3 -m unittest discover -s brand/tests -p 'test_*.py'
"""
from __future__ import annotations

import configparser
import re
import tomllib
import unittest

from theme_support import (
    CONTRAST_PAIRS,
    TEXT_SUFFIXES,
    TOKENS,
    BuildCase,
    contrast,
    css_rule,
    hex_colors,
    ini_section,
    mt,
    text_of,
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

    def test_negative_is_the_accent_and_never_red(self):
        text = self.read("kde/Redemoinho.colors")
        kde = TOKENS["platform"]["kde"]["dark"]
        # Architect decision: destructive/error uses the accent (or a tone of
        # it), never red; red stays only in the terminal ANSI 1/9.
        red, _green, blue = mt.hex_rgb(kde["bad"])
        self.assertLess(red, blue)
        self.assertNotEqual(kde["bad"], TOKENS["theme"]["dark"]["bad"])

        # Window/View/Button come from the new token; no KDE error role is red
        # (blue stays above red across the whole error palette).
        for section in ("Window", "View", "Button"):
            with self.subTest(section=section):
                self.assertIn(
                    f"ForegroundNegative={mt.rgb_decimal(kde['bad'])}",
                    ini_section(text, f"Colors:{section}"),
                )
        for role in ("ForegroundNegative", "InactiveForegroundNegative"):
            values = re.findall(rf"(?m)^{role}=(\d+),(\d+),(\d+)$", text)
            self.assertTrue(values, role)
            for red, _green, blue in values:
                with self.subTest(role=role, value=(red, blue)):
                    self.assertLess(int(red), int(blue))

    def test_other_platforms_and_the_terminal_keep_their_red(self):
        #  is KDE-only: theme (Claude/OpenCode/yazi/herdr/web), Android
        # and launcher keep their red; the terminal ANSI 1/9 does not change.
        self.assertEqual(TOKENS["theme"]["dark"]["bad"], "#f87171")
        self.assertEqual(TOKENS["platform"]["android"]["dark"]["bad"], "#f87171")
        self.assertEqual(TOKENS["platform"]["launcher"]["urgent"], "#f87171")
        self.assertEqual(TOKENS["terminal"]["ansi"][1], "#d96c6c")
        self.assertEqual(TOKENS["terminal"]["ansi"][9], "#f08a8a")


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


if __name__ == "__main__":
    unittest.main()
