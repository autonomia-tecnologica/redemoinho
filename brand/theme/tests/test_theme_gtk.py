"""Testes do GTK 3/4 no tema Luna: CSS e settings.ini gerados.

Os helpers de build vêm de `theme_support` para não duplicar a fixture.
"""
from __future__ import annotations

import re
import unittest

from theme_support import TOKENS, BuildCase, css_rule, mt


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
                self.assertIn("notebook > stack", text)

    def test_gtk3_notebook_content_uses_the_window_background(self):
        content = css_rule(
            self.read("gtk-3.0/gtk.css"),
            "notebook > stack,\nnotebook > stack > box,\n"
            "notebook > stack > box > box,\nnotebook > stack > grid",
        )
        self.assertIn("background-color: @theme_bg_color;", content)
        self.assertIn("background-image: none;", content)

    def test_lists_use_the_window_background(self):
        for rel in ("gtk-3.0/gtk.css", "gtk-4.0/gtk.css"):
            rule = css_rule(self.read(rel), "list, treeview, .view")
            with self.subTest(rel=rel):
                self.assertIn("background-color: @theme_bg_color;", rule)
                self.assertIn("background-image: none;", rule)

    def test_gtk4_hover_in_popover_menu_beats_libadwaita(self):
        for rel in ("gtk-4.0/gtk.css",):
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
                self.assertIn("box-shadow: none;", popover)
                self.assertIn("padding: 2px;", contents)
                self.assertIn("border: none;", contents)
                self.assertIn("border-radius: 10px;", contents)
                self.assertIn("box-shadow: none;", contents)

    def test_menu_items_are_dense_without_touching_hover(self):
        for rel in ("gtk-4.0/gtk.css",):
            text = self.read(rel)
            item = css_rule(text, "popover.menu modelbutton, modelbutton")
            separator = css_rule(text, "popover.menu separator")
            with self.subTest(rel=rel):
                self.assertIn("padding: 3px 8px;", item)
                self.assertIn("min-height: 0;", item)
                self.assertIn("margin: 2px 0;", separator)
        for rel in ("gtk-3.0/gtk.css",):
            text = self.read(rel)
            item = css_rule(text, "menuitem")
            with self.subTest(rel=rel):
                self.assertIn("padding: 3px 8px;", item)
                self.assertIn("min-height: 0;", item)

    def test_gtk3_dialog_headerbar_uses_the_navy_token(self):
        # O seletor de arquivos do portal é um GtkDialog do GTK3: a headerbar
        # dele vive no nó `dialog`, não em `window`. Sem esta regra o Adwaita
        # pinta a barra de cinza (#282828) enquanto o corpo fica no navy.
        text = self.read("gtk-3.0/gtk.css")
        gtk = TOKENS["platform"]["gtk"]["dark"]
        rule = css_rule(text, "dialog headerbar")
        self.assertIn(f"@define-color headerbar_bg_color {gtk['base']};", text)
        self.assertIn("background-color: @headerbar_bg_color;", rule)
        self.assertIn("color: @headerbar_fg_color;", rule)
        self.assertIn("background-image: none;", rule)
        self.assertIn(f"min-height: {TOKENS['geometry']['headerbarHeight']}px;", rule)
        button = css_rule(text, "dialog headerbar button")
        self.assertIn("background-color: transparent;", button)
        # O GTK4 usa `window` em toda janela; o nó `dialog` não existe lá.
        self.assertNotIn("dialog headerbar", self.read("gtk-4.0/gtk.css"))

    def test_gtk4_content_areas_use_the_window_background(self):
        for rel in ("gtk-4.0/gtk.css",):
            text = self.read(rel)
            content = css_rule(text, "scrolledwindow, viewport, notebook > stack")
            with self.subTest(rel=rel):
                self.assertIn("background-color: @theme_bg_color;", content)
                self.assertIn("background-image: none;", content)

    def test_toolbars_and_action_areas_are_not_native_gray(self):
        for rel in ("gtk-3.0/gtk.css", "gtk-4.0/gtk.css"):
            text = self.read(rel)
            bar = css_rule(
                text,
                "toolbar, .toolbar, actionbar, .action-bar, .dialog-action-area,\n"
                "box.dialog-action-area, buttonbox, .inline-toolbar",
            )
            with self.subTest(rel=rel):
                self.assertIn("background-color: @theme_bg_color;", bar)
                self.assertIn("box-shadow: none;", bar)
                self.assertIn("background-image: none;", bar)

    def test_tabs_are_flat_pills_not_underlined(self):
        for rel in ("gtk-3.0/gtk.css", "gtk-4.0/gtk.css"):
            text = self.read(rel)
            tab = css_rule(text, "notebook tab")
            checked = css_rule(text, "notebook tab:checked")
            with self.subTest(rel=rel):
                self.assertIn("border: 1px solid transparent;", tab)
                self.assertIn("box-shadow: none;", tab)
                self.assertIn("background-color: @accent_bg_color;", checked)
                self.assertIn("color: @accent_fg_color;", checked)
                self.assertNotIn("inset 0 -2px", checked)

    def test_scrollbar_slider_counts_the_gtk4_native_border(self):
        # GTK4 desenha o slider com 4px de borda transparente por lado; o
        # min-width conta a caixa de conteúdo e precisa somar a borda.
        for rel, size in (("gtk-3.0/gtk.css", 6), ("gtk-4.0/gtk.css", 14)):
            with self.subTest(rel=rel):
                slider = css_rule(self.read(rel), "scrollbar slider")
                self.assertIn(f"min-width: {size}px;", slider)
                self.assertIn(f"min-height: {size}px;", slider)

    def test_scale_slider_counts_the_gtk4_native_margin(self):
        # A margem -9px do slider nativo do GTK4 exige mínimo 22px para não
        # produzir "reported min width -2"; o GTK3 aceita o slider de 14px.
        for rel, size in (("gtk-3.0/gtk.css", 14), ("gtk-4.0/gtk.css", 22)):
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
        for rel in ("gtk-4.0/gtk.css",):
            text = self.read(rel)
            for selector in gtk4:
                with self.subTest(rel=rel, selector=selector):
                    self.assertIn("background-image: none;", css_rule(text, selector))

    def test_font_family_comes_from_the_token(self):
        family = TOKENS["type"]["family"]
        expected = f"font-family: {family};"
        for rel in (
            "gtk-3.0/gtk.css",
            "gtk-4.0/gtk.css",
        ):
            with self.subTest(rel=rel):
                self.assertIn(expected, self.read(rel))

    def test_settings_ini_has_the_font_icons_and_dark_theme(self):
        family = mt.ui_family(TOKENS)
        size = mt.desktop_size(TOKENS, "body")
        for rel in ("gtk-3.0/settings.ini", "gtk-4.0/settings.ini"):
            text = self.read(rel)
            with self.subTest(rel=rel):
                self.assertIn("[Settings]", text)
                self.assertIn("gtk-application-prefer-dark-theme=true", text)
                self.assertIn(
                    f"gtk-font-name={family} {size}", text)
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

    def test_destructive_and_error_use_the_dull_state_red(self):
        gtk = TOKENS["platform"]["gtk"]["dark"]
        dark = TOKENS["theme"]["dark"]
        text = self.read("gtk-3.0/gtk.css")
        self.assertEqual(gtk["error"], dark["bad"])
        self.assertEqual(gtk["success"], dark["ok"])
        self.assertEqual(gtk["warning"], dark["warn"])
        for name in ("destructive_bg_color", "destructive_color",
                     "error_bg_color", "error_color"):
            with self.subTest(name=name):
                self.assertIn(f"@define-color {name} {dark['bad']};", text)

if __name__ == "__main__":
    unittest.main()
