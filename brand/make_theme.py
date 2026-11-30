#!/usr/bin/env python3
"""Gera os temas de plataforma da identidade Luna a partir de brand/tokens.json.

Saída padrão em brand/dist/ (fora do git): include do Sway, tema do Ghostty, GTK 3/4,
esquema KDE, Firefox, Rofi, Wofi, tokens CSS, colors.xml do Android, temas do Herdr,
OpenCode e Claude Code, papel de parede (SVG + PNG), tema do yazi e a prévia HTML. Na mesma rodada, gera a variante mono
(preto e branco) em brand/dist/mono/ desaturando os mesmos tokens pela luminância
relativa (WCAG), sem papel de parede. Só usa a biblioteca padrão; o PNG precisa do
rsvg-convert.

Uso:
    python3 brand/make_theme.py [--out DIR]
    python3 brand/make_theme.py --check
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_TOKENS = HERE / "tokens.json"
DEFAULT_SOURCE = HERE / "redemoinho.svg"
DEFAULT_OUT = HERE / "dist"

HEADER = "Gerado por brand/make_theme.py a partir de brand/tokens.json; não editar à mão."

# Ícones de interface que o menu do Sway instala na coluna dos apps. A fonte
# continua em brand/ui/ (traço 2, currentColor); aqui só a cor é fixada.
ACTION_ICONS = ("power", "restart", "logout", "lock", "contrast", "reload")


# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #

def load_tokens(path: pathlib.Path = DEFAULT_TOKENS) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def hex_rgb(value: str) -> tuple[int, int, int]:
    raw = value.lstrip("#")
    if len(raw) != 6:
        raise ValueError(f"cor hexadecimal inválida: {value}")
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)


def rgb_decimal(value: str) -> str:
    """Formato do esquema de cores do KDE: '8,22,31'."""
    return ",".join(str(channel) for channel in hex_rgb(value))


HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def relative_luminance(value: str) -> float:
    """Luminância relativa WCAG 2.x de #rrggbb (0 a 1)."""
    def linear(channel: int) -> float:
        c = channel / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    red, green, blue = hex_rgb(value)
    return 0.2126 * linear(red) + 0.7152 * linear(green) + 0.0722 * linear(blue)


def _srgb_from_linear(value: float) -> float:
    if value <= 0.0031308:
        return value * 12.92
    return 1.055 * value ** (1 / 2.4) - 0.055


def mono_hex(value: str) -> str:
    """Cinza com a mesma luminância relativa da cor de entrada.

    A variante P&B não é uma segunda paleta: cada tom vira o cinza de mesmo
    brilho (WCAG), então o contraste de qualquer par fica preservado.
    """
    channel = round(_srgb_from_linear(relative_luminance(value)) * 255)
    channel = max(0, min(255, channel))
    return f"#{channel:02x}{channel:02x}{channel:02x}"


def mono_tokens(tokens: dict) -> dict:
    """Cópia dos tokens com toda cor hexadecimal convertida para cinza."""
    def convert(value):
        if isinstance(value, dict):
            return {key: convert(item) for key, item in value.items()}
        if isinstance(value, list):
            return [convert(item) for item in value]
        if isinstance(value, str) and HEX_COLOR.match(value):
            return mono_hex(value)
        return value

    return convert(tokens)


def rgba_css(value: str, opacity: float) -> str:
    red, green, blue = hex_rgb(value)
    return f"rgba({red}, {green}, {blue}, {opacity:g})"


def mix_hex(first: str, second: str, weight: float) -> str:
    """Mistura duas cores sRGB: `weight` é a fração da segunda (0 a 1)."""
    if not 0 <= weight <= 1:
        raise ValueError(f"peso de mistura fora de 0..1: {weight}")
    channels = (
        round(a + (b - a) * weight)
        for a, b in zip(hex_rgb(first), hex_rgb(second))
    )
    return "#" + "".join(f"{max(0, min(255, channel)):02x}" for channel in channels)


def android_color(value: str) -> str:
    return "#ff" + value.lstrip("#").lower()


def snake_case(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def kebab_case(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()


def header(prefix: str, suffix: str = "") -> str:
    return f"{prefix} {HEADER}{suffix}"


def action_icon(tokens: dict, name: str) -> str:
    """SVG da ação com currentColor trocado pela cor de texto do Waybar.

    O Rofi não pinta SVG, então a cópia instalada carrega a cor do token; o
    arquivo em brand/ui/ continua em currentColor para o portal.
    """
    source = HERE / "ui" / f"{name}.svg"
    text = source.read_text(encoding="utf-8")
    color = tokens["platform"]["waybar"]["text"]
    text = text.replace("currentColor", color)
    return f"{header('<!--', ' -->')}\n{text}"


def spiral_paths(source: pathlib.Path) -> list[str]:
    """Os dois `d` da espiral em redemoinho.svg (a marca é a fonte)."""
    text = source.read_text(encoding="utf-8")
    paths = re.findall(r'<path\b[^>]*\bd="([^"]+)"', text)
    if len(paths) != 2:
        raise ValueError(f"{source} deve ter os dois braços da espiral (achei {len(paths)})")
    return paths


def write_files(out: pathlib.Path, files: dict[str, str | bytes]) -> list[pathlib.Path]:
    out.mkdir(parents=True, exist_ok=True)
    written: list[pathlib.Path] = []
    for rel, data in files.items():
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, bytes):
            path.write_bytes(data)
        else:
            if not data.endswith("\n"):
                data += "\n"
            path.write_text(data, encoding="utf-8")
        written.append(path)
    return written


# --------------------------------------------------------------------------- #
# Sway
# --------------------------------------------------------------------------- #

def sway_colors(tokens: dict) -> str:
    sway = tokens["platform"]["sway"]
    bar = sway["bar"]
    client = sway["client"]
    lines = [
        header("#"),
        "",
        "# Cores, fonte e grade do Redemoinho. Inclua no topo do config do Sway:",
        "#   include ~/.config/sway/redemoinho-colors.conf",
        "",
    ]
    variables = [
        ("bg", sway["background"]),
        ("bar-bg", bar["background"]),
        ("bar-text", bar["text"]),
        ("bar-muted", bar["muted"]),
        ("separator", bar["separator"]),
        ("workspace-focused-bg", bar["focused"]["background"]),
        ("workspace-focused-text", bar["focused"]["text"]),
        ("workspace-active-bg", bar["active"]["background"]),
        ("workspace-active-text", bar["active"]["text"]),
        ("workspace-inactive-bg", bar["inactive"]["background"]),
        ("workspace-inactive-text", bar["inactive"]["text"]),
        ("urgent-bg", bar["urgent"]["background"]),
        ("urgent-text", bar["urgent"]["text"]),
        ("border-focused", client["focused"]["border"]),
        ("border-focused-inactive", client["focusedInactive"]["border"]),
        ("border-unfocused", client["unfocused"]["border"]),
        ("font", sway["font"]),
        ("border", sway["border"]),
        ("gaps-inner", sway["gaps"]["inner"]),
        ("gaps-outer", sway["gaps"]["outer"]),
    ]
    for name, value in variables:
        lines.append(f"set $luna-{name} {value}")
    lines.append("")
    lines.append("# client.<estado> <borda> <fundo> <texto> <indicador> <borda do filho>")
    for name, key in (
        ("focused", "focused"),
        ("focused_inactive", "focusedInactive"),
        ("unfocused", "unfocused"),
        ("urgent", "urgent"),
    ):
        state = client[key]
        lines.append(
            f"client.{name} {state['border']} {state['background']} "
            f"{state['text']} {state['indicator']} {state['indicator']}"
        )
    lines.append("")
    lines.append("# Barra (swaybar): cole o bloco de redemoinho-bar-colors.snippet dentro de `bar { }`.")
    return "\n".join(lines)


def sway_bar_snippet(tokens: dict) -> str:
    bar = tokens["platform"]["sway"]["bar"]
    focused = bar["focused"]
    active = bar["active"]
    inactive = bar["inactive"]
    urgent = bar["urgent"]
    binding = bar["binding"]
    lines = [
        header("#"),
        "",
        "colors {",
        f"    background {bar['background']}",
        f"    statusline {bar['text']}",
        f"    separator {bar['separator']}",
        f"    focused_background {focused['background']}",
        f"    focused_statusline {focused['text']}",
        f"    focused_separator {bar['separator']}",
        f"    focused_workspace {focused['background']} {focused['background']} {focused['text']}",
        f"    active_workspace {active['background']} {active['background']} {active['text']}",
        f"    inactive_workspace {inactive['background']} {inactive['background']} {inactive['text']}",
        f"    urgent_workspace {urgent['background']} {urgent['background']} {urgent['text']}",
        f"    binding_mode {binding['background']} {binding['background']} {binding['text']}",
        "}",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Waybar
# --------------------------------------------------------------------------- #

def waybar_style(tokens: dict) -> str:
    bar = tokens["platform"]["waybar"]
    focused = bar["focused"]
    urgent = bar["urgent"]
    lines = [
        header("/*"),
        " * Barra da Waybar compacta, no visual de terminal da Redemoinho.",
        " * Fonte Noto Sans Mono/Hack Nerd Font Propo 12px; barras em cima e embaixo",
        " * (config.jsonc e top.jsonc).",
        " */",
        "",
        "* {",
        f"    font-family: {bar['fontFamily']};",
        f"    font-size: {bar['fontSize']}px;",
        "    border: none;",
        "    border-radius: 0;",
        "    min-height: 0;",
        "    margin: 0;",
        "}",
        f"window#waybar {{ background: {bar['background']}; color: {bar['text']}; min-height: {bar['height']}px; }}",
        "",
        f"#workspaces button {{ padding: 1px 4px; min-width: 0; color: {bar['muted']}; background: {bar['background']}; }}",
        f"#workspaces button.focused {{ background: {focused['background']}; color: {focused['text']}; }}",
        f"#workspaces button.urgent {{ background: {urgent['background']}; color: {urgent['text']}; }}",
        f"#mode {{ padding: 0 4px; background: {bar['critical']}; color: {urgent['text']}; }}",
        "",
        "/* Imagens: logo do Redemoinho no canto esquerdo (abre a busca) e os logos",
        "   chapados de Claude/OpenCode no centro. */",
        "#image { padding: 1px 5px; }",
        "",
        "#custom-terminal, #custom-browser, #custom-files { padding: 1px 5px; }",
        f"#custom-terminal {{ color: {bar['icon']}; }}",
        f"#custom-browser  {{ color: {bar['icon']}; }}",
        f"#custom-files    {{ color: {bar['icon']}; }}",
        "",
        "#custom-disk, #custom-memory, #custom-cpu, #custom-temp, #pulseaudio, #clock { padding: 1px 4px; }",
        "/* O vermelho é aplicado por disco no span do módulo; colorir #custom-disk.critical",
        "   inteiro deixaria o pendrive vermelho junto. */",
        "#custom-power { padding: 1px 6px; }",
        "#clock { font-feature-settings: \"tnum\"; font-weight: bold; }",
        "",
        "/* Barra superior: caminho da janela focada (waybar-pwd). */",
        f"window#waybar.top {{ border-bottom: 1px solid {bar['separator']}; }}",
        "#custom-pwd { padding: 1px 10px; }",
        "#custom-pwd.empty { padding: 0; }",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Ghostty
# --------------------------------------------------------------------------- #

def ghostty_theme(tokens: dict) -> str:
    term = tokens["terminal"]
    lines = [
        header("#"),
        "",
        f"background = {term['bg']}",
        f"foreground = {term['fg']}",
        f"cursor-color = {term['cursor']}",
        f"cursor-text = {term['cursorText']}",
        f"selection-background = {term['selection']}",
        f"selection-foreground = {term['selectionText']}",
        "",
        "# Fonte: JetBrains Mono, com Noto Sans Mono como fallback.",
        "font-family = JetBrains Mono",
        "font-family = Noto Sans Mono",
        "font-size = 11",
        "window-padding-x = 12",
        "window-padding-y = 10",
        "window-theme = dark",
        "",
        "# ANSI 0-15 (mesma ordem do DESIGN.md)",
    ]
    for index, color in enumerate(term["ansi"]):
        lines.append(f"palette = {index}={color}")
    lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# GTK 3/4
# --------------------------------------------------------------------------- #

def gtk_settings(tokens: dict, version: int) -> str:
    """settings.ini do GTK 3/4: fonte, ícones, cursor e o tema escuro.

    O `gtk-font-name` e o `font-family` do CSS saem do mesmo token, então a
    fonte de UI não fica presa no padrão do toolkit. Ficam de fora o
    `gtk-modules` (resíduo do Breeze) e o `gtk-xft-dpi` (é da máquina).
    """
    font = tokens["platform"]["gtk"]["font"]
    lines = [
        header("#"),
        "",
        "[Settings]",
        "gtk-application-prefer-dark-theme=true",
        f"gtk-font-name={font['family']} {font['size']}",
        "gtk-icon-theme-name=Papirus-Dark",
        "gtk-cursor-theme-name=Adwaita",
        "gtk-cursor-theme-size=24",
        "gtk-decoration-layout=icon:minimize,maximize,close",
        "gtk-enable-animations=true",
        "gtk-sound-theme-name=freedesktop",
        "gtk-theme-name=Adwaita",
    ]
    if version < 4:
        lines += [
            "gtk-button-images=true",
            "gtk-menu-images=true",
            "gtk-toolbar-style=3",
            "gtk-primary-button-warps-slider=true",
            "gtk-cursor-blink=true",
            "gtk-cursor-blink-time=1000",
        ]
    lines.append("")
    return "\n".join(lines)


def gtk_css(tokens: dict, mode: str, version: int) -> str:
    """CSS do GTK 3/4 no tema Luna, com as cores nomeadas do libadwaita.

    O libadwaita (Ghostty, diálogos do portal) só pinta `*_bg_color`/`*_fg_color`;
    sem elas o widget cai no azul do Adwaita. O GTK3 usa a mesma base e completa
    menu, check/radio, switch, scale, scrollbar, combobox e notebook. O gerador
    não importa Gtk: toda cor sai de brand/tokens.json.
    """
    gtk = tokens["platform"]["gtk"][mode]
    font = tokens["platform"]["gtk"]["font"]
    theme = tokens["theme"][mode]
    kde = tokens["platform"]["kde"][mode]
    radius = tokens["radius"]
    selected = gtk["selected"]
    focus_halo = rgba_css(theme["glow"], 0.35)
    shadow = rgba_css(tokens["palette"]["navy-deep"], 0.32)
    on_accent = theme["onAccent"]
    tooltip = kde["tooltip"]
    control = radius["control"]
    card = radius["card"]
    lines = [
        header(f"/* {mode}; GTK {version} —"),
        " * Copie para ~/.config/gtk-%d.0/%s." % (version, "gtk.css" if mode == "dark" else "gtk-light.css"),
        " */",
        "",
        "/* Cores nomeadas do libadwaita: é o que o Ghostty e os diálogos do portal",
        " * consultam. Sem elas o widget cai no azul do Adwaita. */",
        f"@define-color window_bg_color {gtk['window']};",
        f"@define-color window_fg_color {gtk['fg']};",
        f"@define-color window_backdrop_color {gtk['window']};",
        f"@define-color view_bg_color {gtk['base']};",
        f"@define-color view_fg_color {gtk['fg']};",
        f"@define-color headerbar_bg_color {gtk['base']};",
        f"@define-color headerbar_fg_color {gtk['fg']};",
        f"@define-color headerbar_border_color {gtk['line']};",
        f"@define-color headerbar_backdrop_color {gtk['window']};",
        f"@define-color headerbar_shade_color {shadow};",
        f"@define-color sidebar_bg_color {gtk['window']};",
        f"@define-color sidebar_fg_color {gtk['fg']};",
        f"@define-color sidebar_backdrop_color {gtk['window']};",
        f"@define-color sidebar_shade_color {shadow};",
        f"@define-color card_bg_color {gtk['base']};",
        f"@define-color card_fg_color {gtk['fg']};",
        f"@define-color card_shade_color {shadow};",
        f"@define-color dialog_bg_color {gtk['base']};",
        f"@define-color dialog_fg_color {gtk['fg']};",
        f"@define-color popover_bg_color {gtk['base']};",
        f"@define-color popover_fg_color {gtk['fg']};",
        f"@define-color popover_shade_color {shadow};",
        f"@define-color thumbnail_bg_color {gtk['base']};",
        f"@define-color thumbnail_fg_color {gtk['fg']};",
        f"@define-color accent_bg_color {selected['background']};",
        f"@define-color accent_fg_color {selected['text']};",
        f"@define-color accent_color {gtk['accent']};",
        f"@define-color destructive_bg_color {gtk['error']};",
        f"@define-color destructive_fg_color {on_accent};",
        f"@define-color destructive_color {gtk['error']};",
        f"@define-color success_bg_color {gtk['success']};",
        f"@define-color success_fg_color {on_accent};",
        f"@define-color success_color {gtk['success']};",
        f"@define-color warning_bg_color {gtk['warning']};",
        f"@define-color warning_fg_color {on_accent};",
        f"@define-color warning_color {gtk['warning']};",
        f"@define-color error_bg_color {gtk['error']};",
        f"@define-color error_fg_color {on_accent};",
        f"@define-color error_color {gtk['error']};",
        f"@define-color shade_color {shadow};",
        "",
        "/* Aliases do GTK 3 e do tema atual (mantidos para os apps antigos). */",
        f"@define-color theme_bg_color {gtk['window']};",
        f"@define-color theme_base_color {gtk['base']};",
        f"@define-color theme_fg_color {gtk['fg']};",
        f"@define-color theme_text_color {gtk['fg']};",
        f"@define-color theme_unfocused_bg_color {gtk['window']};",
        f"@define-color theme_unfocused_fg_color {gtk['muted']};",
        f"@define-color theme_selected_bg_color {selected['background']};",
        f"@define-color theme_selected_fg_color {selected['text']};",
        f"@define-color theme_hover_bg_color {gtk['hover']};",
        f"@define-color borders {gtk['line']};",
        f"@define-color luna_line {gtk['line']};",
        f"@define-color luna_muted {gtk['muted']};",
        "",
        "/* Fonte de UI do token, para o app não cair no padrão do toolkit. */",
        "* {",
        f'    font-family: "{font["family"]}";',
        "}",
        "",
        "window, .background {",
        "    background-color: @theme_bg_color;",
        "    color: @theme_fg_color;",
        "    background-image: none;",
        "}",
        "",
        "headerbar {",
        "    background-color: @headerbar_bg_color;",
        "    color: @headerbar_fg_color;",
        "    border-bottom: 1px solid @headerbar_border_color;",
        "    box-shadow: none;",
        "    min-height: 44px;",
        "    background-image: none;",
        "}",
        "",
        "headerbar button {",
        "    background-color: transparent;",
        "    border: 1px solid transparent;",
        "    box-shadow: none;",
        "}",
        "",
        "button {",
        "    background-color: @theme_base_color;",
        "    color: @theme_fg_color;",
        "    border: 1px solid @borders;",
        f"    border-radius: {control}px;",
        "    padding: 6px 14px;",
        "    min-height: 36px;",
        "    box-shadow: none;",
        "    background-image: none;",
        "}",
        "",
        "button:hover {",
        "    background-color: @theme_hover_bg_color;",
        "}",
        "",
        "button:active, button:checked {",
        "    background-color: @accent_bg_color;",
        "    color: @accent_fg_color;",
        "}",
        "",
        "button.suggested-action {",
        "    background-color: @accent_bg_color;",
        "    color: @accent_fg_color;",
        "    border-color: @accent_bg_color;",
        "}",
        "",
        "button.destructive-action {",
        "    background-color: @destructive_bg_color;",
        "    color: @destructive_fg_color;",
        "    border-color: @destructive_bg_color;",
        "}",
        "",
        "button:focus-visible, entry:focus-visible {",
        "    outline: 2px solid @accent_color;",
        "    outline-offset: 2px;",
        f"    box-shadow: 0 0 0 4px {focus_halo};",
        "}",
        "",
        "entry, spinbutton {",
        "    background-color: @theme_base_color;",
        "    color: @theme_fg_color;",
        "    border: 1px solid @borders;",
        f"    border-radius: {control}px;",
        "    padding: 6px 10px;",
        "    min-height: 36px;",
        "    box-shadow: none;",
        "    background-image: none;",
        "}",
        "",
        "entry:focus, entry:focus-within, spinbutton:focus, spinbutton:focus-within {",
        "    border-color: @accent_color;",
        f"    box-shadow: 0 0 0 4px {focus_halo};",
        "}",
        "",
        "entry:disabled, spinbutton:disabled {",
        "    background-color: @theme_bg_color;",
        "    color: @luna_muted;",
        "}",
        "",
        "entry placeholder, entry > text > placeholder, textview placeholder {",
        "    color: @luna_muted;",
        "}",
        "",
        "list, treeview, .view {",
        "    background-color: @theme_base_color;",
        "    color: @theme_fg_color;",
        "    background-image: none;",
        "}",
        "",
        "list row:hover, treeview:hover {",
        "    background-color: @theme_hover_bg_color;",
        "}",
        "",
        "list row:selected, treeview:selected, .view:selected {",
        "    background-color: @theme_selected_bg_color;",
        "    color: @theme_selected_fg_color;",
        f"    border-radius: {control}px;",
        "}",
        "",
        "popover, popover.background, popover.menu {",
        "    background-color: @popover_bg_color;",
        "    color: @popover_fg_color;",
        "    border: 1px solid @borders;",
        f"    border-radius: {card}px;",
        f"    box-shadow: 0 1px 2px {shadow};",
        "    background-image: none;",
        "}",
        "",
        "popover > contents, popover.background > contents, popover.menu > contents {",
        "    background-color: @popover_bg_color;",
        "    color: @popover_fg_color;",
        "    background-image: none;",
        "}",
        "",
        "/* O libadwaita soma padding, borda e sombra no popover.menu e no",
        " * contents; aqui fica uma borda só, raio menor e 2px internos. */",
        "popover.menu {",
        "    padding: 0;",
        "    border: 1px solid @borders;",
        "    border-radius: 10px;",
        f"    box-shadow: 0 4px 12px {shadow};",
        "}",
        "",
        "popover.menu > contents {",
        "    padding: 2px;",
        "    border: none;",
        "    border-radius: 10px;",
        "    box-shadow: none;",
        "}",
        "",
        "tooltip {",
        f"    background-color: {tooltip['background']};",
        f"    color: {tooltip['foreground']};",
        "    border: 1px solid @borders;",
        f"    border-radius: {control}px;",
        "}",
        "",
        "tooltip label {",
        f"    color: {tooltip['foreground']};",
        "}",
        "",
        ".card, frame {",
        "    background-color: @card_bg_color;",
        "    border: 1px solid @borders;",
        f"    border-radius: {card}px;",
        "    box-shadow: none;",
        "}",
        "",
        "checkbutton {",
        "    color: @theme_fg_color;",
        "}",
        "",
        "check, radio {",
        "    background-color: @theme_base_color;",
        "    border: 1px solid @borders;",
        "    min-width: 16px;",
        "    min-height: 16px;",
        "}",
        "",
        "check {",
        "    border-radius: 4px;",
        "}",
        "",
        "radio {",
        "    border-radius: 999px;",
        "}",
        "",
        "check:checked, check:indeterminate, radio:checked {",
        "    background-color: @accent_bg_color;",
        "    color: @accent_fg_color;",
        "    border-color: @accent_bg_color;",
        "}",
        "",
        "switch {",
        "    background-color: @theme_hover_bg_color;",
        "    border: 1px solid @borders;",
        "    border-radius: 999px;",
        "}",
        "",
        "switch:checked {",
        "    background-color: @accent_bg_color;",
        "    border-color: @accent_bg_color;",
        "}",
        "",
        "switch slider {",
        "    background-color: @theme_fg_color;",
        "    border-radius: 999px;",
        "    min-width: 18px;",
        "    min-height: 18px;",
        "}",
        "",
        "switch:checked slider {",
        "    background-color: @accent_fg_color;",
        "}",
        "",
        "scale trough {",
        "    background-color: @theme_hover_bg_color;",
        "    border: 1px solid @borders;",
        "    border-radius: 999px;",
        "    min-height: 6px;",
        "    min-width: 6px;",
        "    background-image: none;",
        "}",
        "",
        "scale highlight {",
        "    background-color: @accent_bg_color;",
        "    border-radius: 999px;",
        "    background-image: none;",
        "}",
        "",
        "scale slider {",
        "    background-color: @theme_base_color;",
        "    border: 1px solid @accent_color;",
        "    border-radius: 999px;",
        "    min-width: 14px;",
        "    min-height: 14px;",
        "    background-image: none;",
        "}",
        "",
        "scrollbar {",
        "    background-color: @theme_bg_color;",
        "    border: none;",
        "}",
        "",
        "scrollbar trough {",
        "    background-color: @theme_bg_color;",
        "}",
        "",
        "scrollbar slider {",
        "    background-color: @luna_muted;",
        "    border-radius: 999px;",
        "    min-width: 6px;",
        "    min-height: 6px;",
        "}",
        "",
        "scrollbar slider:hover {",
        "    background-color: @theme_fg_color;",
        "}",
        "",
        "combobox button, dropdown button, dropdown > button {",
        "    background-color: @theme_base_color;",
        "    color: @theme_fg_color;",
        "    border: 1px solid @borders;",
        f"    border-radius: {control}px;",
        "}",
        "",
        "combobox arrow, dropdown arrow {",
        "    color: @theme_fg_color;",
        "}",
        "",
        "combobox menu {",
        "    background-color: @popover_bg_color;",
        "    color: @popover_fg_color;",
        "}",
        "",
        "notebook {",
        "    background-color: @theme_bg_color;",
        "    background-image: none;",
        "}",
        "",
        "notebook > header, notebook header {",
        "    background-color: @theme_bg_color;",
        "    border-color: @borders;",
        "    padding: 4px;",
        "    background-image: none;",
        "}",
        "",
        "notebook tab {",
        "    background-color: transparent;",
        "    color: @luna_muted;",
        "    padding: 6px 12px;",
        "    margin: 0 2px;",
        f"    border-radius: {control}px;",
        "}",
        "",
        "notebook tab:hover, notebook tab:checked {",
        "    color: @theme_fg_color;",
        "}",
        "",
        "notebook tab:checked {",
        "    box-shadow: inset 0 -2px @accent_bg_color;",
        "}",
        "",
        "dialog, window.dialog, window.messagedialog {",
        "    background-color: @dialog_bg_color;",
        "    color: @dialog_fg_color;",
        "}",
        "",
        "dialog .dialog-action-area button, .dialog-action-area button {",
        "    background-color: @theme_base_color;",
        "    color: @theme_fg_color;",
        "    border: 1px solid @borders;",
        f"    border-radius: {control}px;",
        "}",
        "",
        "textview, textview > text, textview text {",
        "    background-color: @view_bg_color;",
        "    color: @view_fg_color;",
        "}",
        "",
        "textview border {",
        "    background-color: @theme_bg_color;",
        "}",
        "",
        "selection, textview selection, entry selection {",
        "    background-color: @accent_bg_color;",
        "    color: @accent_fg_color;",
        "}",
        "",
        "separator {",
        "    background-color: @borders;",
        "    min-width: 1px;",
        "    min-height: 1px;",
        "}",
        "",
    ]

    if version >= 4:
        lines += [
            "/* GTK4/libadwaita: o menu vive num popover.menu com modelbutton;",
            " * `menu`/`menuitem` do GTK3 não existem mais. */",
            "popover.menu modelbutton, modelbutton {",
            "    background-color: transparent;",
            "    color: @popover_fg_color;",
            f"    border-radius: {control}px;",
            "    padding: 3px 8px;",
            "    min-height: 0;",
            "    box-shadow: none;",
            "    background-image: none;",
            "}",
            "",
            "modelbutton:hover {",
            "    background-color: @theme_hover_bg_color;",
            "}",
            "",
            "modelbutton:active, modelbutton:selected, modelbutton:checked {",
            "    background-color: @accent_bg_color;",
            "    color: @accent_fg_color;",
            "}",
            "",
            "/* A regra do libadwaita (popover.menu modelbutton:hover) tem",
            " * especificidade maior; sem estes seletores o hover não pinta. */",
            "popover.menu modelbutton:hover,",
            "popover.menu modelbutton:selected,",
            "popover.menu modelbutton:active {",
            "    background-color: @theme_hover_bg_color;",
            "    background-image: none;",
            "    color: @theme_fg_color;",
            "}",
            "",
            "popover.menu modelbutton:selected {",
            "    background-color: @accent_bg_color;",
            "    color: @accent_fg_color;",
            "}",
            "",
            "modelbutton accelerator, modelbutton arrow {",
            "    color: @luna_muted;",
            "}",
            "",
            "modelbutton:hover accelerator, modelbutton:selected accelerator {",
            "    color: @accent_fg_color;",
            "}",
            "",
            "popover.menu modelbutton:hover accelerator {",
            "    color: @accent_color;",
            "}",
            "",
            "popover.menu separator {",
            "    background-color: @borders;",
            "    min-height: 1px;",
            "    margin: 2px 0;",
            "}",
            "",
            "/* Conteúdo das abas do pavucontrol (GTK4): o stack e o viewport",
            " * ficam no cinza do tema nativo; aqui usam o fundo da janela. */",
            "scrolledwindow, viewport, notebook > stack {",
            "    background-color: @theme_bg_color;",
            "    background-image: none;",
            "}",
            "",
        ]
    else:
        lines += [
            "/* GTK3: o menu de contexto é `menu`/`menuitem`. */",
            "menu {",
            "    background-color: @popover_bg_color;",
            "    color: @popover_fg_color;",
            "    border: 1px solid @borders;",
            f"    border-radius: {card}px;",
            f"    box-shadow: 0 1px 2px {shadow};",
            "    background-image: none;",
            "}",
            "",
            "menuitem {",
            "    background-color: transparent;",
            "    color: @popover_fg_color;",
            "    padding: 3px 8px;",
            "    min-height: 0;",
            "    background-image: none;",
            "}",
            "",
            "menuitem:hover {",
            "    background-color: @accent_bg_color;",
            "    color: @accent_fg_color;",
            "    background-image: none;",
            "}",
            "",
            "menuitem:disabled {",
            "    color: @luna_muted;",
            "}",
            "",
            "menuitem accelerator {",
            "    color: @luna_muted;",
            "}",
            "",
            "menuitem:hover accelerator {",
            "    color: @accent_fg_color;",
            "}",
            "",
            "menu separator {",
            "    background-color: @borders;",
            "    min-height: 1px;",
            "}",
            "",
            "/* Cabeçalho de coluna do treeview (abas do pavucontrol e afins). */",
            "treeview header button {",
            "    background-color: @theme_base_color;",
            "    color: @theme_fg_color;",
            "    border: 1px solid @borders;",
            "    padding: 4px 6px;",
            "}",
            "",
            "scale marks {",
            "    color: @luna_muted;",
            "}",
            "",
            "scale value {",
            "    color: @theme_fg_color;",
            "}",
            "",
        ]

    disabled = [
        "label:disabled, button:disabled, checkbutton:disabled, check:disabled,",
        "radio:disabled, switch:disabled, scale:disabled slider, scrollbar:disabled,",
    ]
    if version >= 4:
        disabled.append("notebook tab:disabled, modelbutton:disabled, row:disabled {")
    else:
        disabled.append("notebook tab:disabled, menuitem:disabled, row:disabled {")
    lines += [
        "/* Estados desligados: texto de apoio, sem o cinza do tema nativo. */",
        *disabled,
        "    color: @luna_muted;",
        "}",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# KDE / Dolphin
# --------------------------------------------------------------------------- #

def kde_section(title: str, *, background: str, alternate: str, foreground: str,
                muted: str, accent: str, link: str, ok: str, warn: str, bad: str,
                focus: str, hover: str, inactive: dict | None = None) -> list[str]:
    lines = [
        f"[{title}]",
        f"BackgroundNormal={rgb_decimal(background)}",
        f"BackgroundAlternate={rgb_decimal(alternate)}",
        f"ForegroundNormal={rgb_decimal(foreground)}",
        f"ForegroundInactive={rgb_decimal(muted)}",
        f"ForegroundActive={rgb_decimal(accent)}",
        f"ForegroundLink={rgb_decimal(link)}",
        f"ForegroundVisited={rgb_decimal(link)}",
        f"ForegroundNegative={rgb_decimal(bad)}",
        f"ForegroundNeutral={rgb_decimal(warn)}",
        f"ForegroundPositive={rgb_decimal(ok)}",
        f"DecorationFocus={rgb_decimal(focus)}",
        f"DecorationHover={rgb_decimal(hover)}",
    ]
    if inactive:
        lines.extend([
            f"InactiveBackgroundNormal={rgb_decimal(inactive['background'])}",
            f"InactiveBackgroundAlternate={rgb_decimal(inactive['background'])}",
            f"InactiveForegroundNormal={rgb_decimal(inactive['foreground'])}",
            f"InactiveForegroundInactive={rgb_decimal(inactive['foreground'])}",
            f"InactiveForegroundActive={rgb_decimal(inactive['foreground'])}",
            f"InactiveForegroundLink={rgb_decimal(inactive['foreground'])}",
            f"InactiveForegroundVisited={rgb_decimal(inactive['foreground'])}",
            f"InactiveForegroundNegative={rgb_decimal(inactive['foreground'])}",
            f"InactiveForegroundNeutral={rgb_decimal(inactive['foreground'])}",
            f"InactiveForegroundPositive={rgb_decimal(inactive['foreground'])}",
        ])
    return lines


def kde_colors(tokens: dict, mode: str) -> str:
    k = tokens["platform"]["kde"][mode]
    name = "RedemoinhoLight" if mode == "light" else "Redemoinho"
    label = "Redemoinho (claro)" if mode == "light" else "Redemoinho"
    lines = [
        header("#"),
        "",
        "[General]",
        f"ColorScheme={name}",
        f"Name={label}",
        "shadeSortColumn=true",
        "",
    ]
    common = dict(
        foreground=k["foreground"], muted=k["muted"], accent=k["focus"], link=k["link"],
        ok=k["ok"], warn=k["warn"], bad=k["bad"], focus=k["focus"], hover=k["hover"],
    )
    lines += kde_section(
        "Colors:Window", background=k["window"]["background"], alternate=k["window"]["alternate"],
        **common,
    )
    lines.append("")
    lines += kde_section(
        "Colors:View", background=k["view"]["background"], alternate=k["view"]["alternate"],
        **common,
    )
    lines.append("")
    lines += kde_section(
        "Colors:Button", background=k["button"]["background"], alternate=k["button"]["alternate"],
        **common,
    )
    lines.append("")
    selection = k["selection"]
    lines += kde_section(
        "Colors:Selection", background=selection["background"], alternate=selection["background"],
        foreground=selection["foreground"], muted=selection["foreground"], accent=selection["foreground"],
        link=selection["foreground"], ok=selection["foreground"], warn=selection["foreground"],
        bad=selection["foreground"], focus=selection["foreground"], hover=selection["foreground"],
        inactive={
            "background": selection["inactiveBackground"],
            "foreground": selection["inactiveForeground"],
        },
    )
    lines.append("")
    lines += kde_section(
        "Colors:Tooltip", background=k["tooltip"]["background"], alternate=k["tooltip"]["background"],
        foreground=k["tooltip"]["foreground"], muted=k["tooltip"]["foreground"],
        accent=k["tooltip"]["foreground"], link=k["tooltip"]["foreground"],
        ok=k["tooltip"]["foreground"], warn=k["tooltip"]["foreground"], bad=k["tooltip"]["foreground"],
        focus=k["tooltip"]["foreground"], hover=k["tooltip"]["foreground"],
    )
    lines.append("")
    lines += kde_section(
        "Colors:Complementary", background=k["complementary"]["background"],
        alternate=k["complementary"]["background"], foreground=k["complementary"]["foreground"],
        muted=k["complementary"]["foreground"], accent=k["complementary"]["foreground"],
        link=k["complementary"]["foreground"], ok=k["complementary"]["foreground"],
        warn=k["complementary"]["foreground"], bad=k["complementary"]["foreground"],
        focus=k["complementary"]["foreground"], hover=k["complementary"]["foreground"],
    )
    lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Firefox
# --------------------------------------------------------------------------- #

def firefox_user_chrome(tokens: dict) -> str:
    f = tokens["platform"]["firefox"]
    light = tokens["theme"]["light"]
    halo = rgba_css(f["focus"], 0.35)
    lines = [
        header("/*"),
        " * Copie para <perfil>/chrome/userChrome.css; o user.js liga o resto.",
        " * Cobre barra de abas, #nav-bar, #urlbar, menus/painéis, sidebar e a nova aba.",
        " */",
        "",
        ":root {",
        f"    --luna-bg: {f['background']};",
        f"    --luna-toolbar: {f['toolbar']};",
        f"    --luna-toolbar-hover: {f['toolbarHover']};",
        f"    --luna-text: {f['text']};",
        f"    --luna-muted: {f['muted']};",
        f"    --luna-line: {f['line']};",
        f"    --luna-accent: {f['accent']};",
        f"    --luna-on-accent: {f['onAccent']};",
        f"    --luna-focus: {f['focus']};",
        f"    --luna-popup: {f['popup']};",
        f"    --luna-popup-text: {f['popupText']};",
        "}",
        "",
        "/* O user.js fixa o escuro hoje; o claro fica pronto para quando o Firefox",
        "   seguir o sistema. */",
        "@media (prefers-color-scheme: light) {",
        "    :root {",
        f"        --luna-bg: {light['bg']};",
        f"        --luna-toolbar: {light['surface']};",
        f"        --luna-toolbar-hover: {light['hover']};",
        f"        --luna-text: {light['text']};",
        f"        --luna-muted: {light['muted']};",
        f"        --luna-line: {light['line']};",
        f"        --luna-accent: {light['accent']};",
        f"        --luna-on-accent: {light['onAccent']};",
        f"        --luna-focus: {light['accent']};",
        f"        --luna-popup: {light['surface']};",
        f"        --luna-popup-text: {light['text']};",
        "    }",
        "}",
        "",
        "/* Janela, barra de abas e barra de ferramentas. */",
        "#main-window, #navigator-toolbox, #TabsToolbar, #titlebar {",
        "    background-color: var(--luna-toolbar) !important;",
        "    color: var(--luna-text) !important;",
        "}",
        "",
        "#TabsToolbar {",
        "    border-bottom: 1px solid var(--luna-line) !important;",
        "}",
        "",
        "#tabbrowser-tabs, #tabbrowser-arrowscrollbox {",
        "    --tab-loading-fill: var(--luna-accent) !important;",
        "    background-color: var(--luna-toolbar) !important;",
        "}",
        "",
        ".tabbrowser-tab {",
        "    color: var(--luna-muted) !important;",
        "    border-radius: 8px 8px 0 0 !important;",
        "}",
        "",
        ".tabbrowser-tab .tab-background {",
        "    background: transparent !important;",
        "    border: none !important;",
        "    box-shadow: none !important;",
        "}",
        "",
        ".tabbrowser-tab:hover {",
        "    background-color: var(--luna-toolbar-hover) !important;",
        "    color: var(--luna-text) !important;",
        "}",
        "",
        ".tabbrowser-tab[selected] {",
        "    background-color: var(--luna-accent) !important;",
        "    color: var(--luna-on-accent) !important;",
        "}",
        "",
        ".tabbrowser-tab[selected] .tab-label, .tabbrowser-tab[selected] .tab-icon-image {",
        "    color: var(--luna-on-accent) !important;",
        "    fill: var(--luna-on-accent) !important;",
        "}",
        "",
        ".tab-close-button, .tab-icon-image {",
        "    opacity: .9 !important;",
        "}",
        "",
        "#nav-bar {",
        "    background-color: var(--luna-toolbar) !important;",
        "    border-top: 1px solid var(--luna-line) !important;",
        "    box-shadow: none !important;",
        "}",
        "",
        "#nav-bar .toolbarbutton-1, #nav-bar toolbaritem {",
        "    color: var(--luna-text) !important;",
        "}",
        "",
        "#nav-bar .toolbarbutton-1:hover, #nav-bar .toolbarbutton-1[open] {",
        "    background-color: var(--luna-toolbar-hover) !important;",
        "    color: var(--luna-text) !important;",
        "    border-radius: 8px !important;",
        "}",
        "",
        "#PersonalToolbar {",
        "    background-color: var(--luna-toolbar) !important;",
        "    color: var(--luna-text) !important;",
        "    border-bottom: 1px solid var(--luna-line) !important;",
        "}",
        "",
        "/* Barra de endereço: o fundo real fica em #urlbar-background no Firefox atual. */",
        "#urlbar, #searchbar {",
        "    background-color: var(--luna-bg) !important;",
        "    color: var(--luna-text) !important;",
        "    border: 1px solid var(--luna-line) !important;",
        "    border-radius: 12px !important;",
        "    box-shadow: none !important;",
        "}",
        "",
        "#urlbar-background {",
        "    background-color: var(--luna-bg) !important;",
        "    border: 1px solid var(--luna-line) !important;",
        "    border-radius: 12px !important;",
        "    box-shadow: none !important;",
        "}",
        "",
        "#urlbar[focused='true'] > #urlbar-background, #searchbar:focus-within {",
        "    border-color: var(--luna-focus) !important;",
        f"    box-shadow: 0 0 0 3px {halo} !important;",
        "}",
        "",
        "#urlbar-input, #searchbar input {",
        "    color: var(--luna-text) !important;",
        "}",
        "",
        "#urlbar-input::placeholder, #searchbar input::placeholder {",
        "    color: var(--luna-muted) !important;",
        "}",
        "",
        "/* Resultados da barra de endereço. */",
        "#urlbar-results, .urlbarView {",
        "    background-color: var(--luna-popup) !important;",
        "    color: var(--luna-popup-text) !important;",
        "    border: 1px solid var(--luna-line) !important;",
        "}",
        "",
        ".urlbarView-row[selected], .urlbarView-row:hover {",
        "    background-color: var(--luna-accent) !important;",
        "    color: var(--luna-on-accent) !important;",
        "}",
        "",
        ".urlbarView-url {",
        "    color: var(--luna-muted) !important;",
        "}",
        "",
        ".urlbarView-row[selected] .urlbarView-url {",
        "    color: var(--luna-on-accent) !important;",
        "}",
        "",
        "/* Sidebar. */",
        "#sidebar-box, #sidebar-header, #sidebar, #sidebar-splitter {",
        "    background-color: var(--luna-bg) !important;",
        "    color: var(--luna-text) !important;",
        "    border-color: var(--luna-line) !important;",
        "}",
        "",
        "#sidebar-header {",
        "    border-bottom: 1px solid var(--luna-line) !important;",
        "}",
        "",
        "/* Menus, painéis, menus de contexto e o menu de aplicativo. */",
        "menupopup, panel, toolbarbutton menupopup, #appMenu-popup,",
        "#contentAreaContextMenu, #tabContextMenu {",
        "    --panel-background: var(--luna-popup) !important;",
        "    --panel-color: var(--luna-popup-text) !important;",
        "    --panel-border-color: var(--luna-line) !important;",
        "    background-color: var(--luna-popup) !important;",
        "    color: var(--luna-popup-text) !important;",
        "}",
        "",
        ".panel-arrowcontent, .panel-subview-body, .panel-header {",
        "    background-color: var(--luna-popup) !important;",
        "    color: var(--luna-popup-text) !important;",
        "    border-color: var(--luna-line) !important;",
        "}",
        "",
        "menuitem, menu {",
        "    color: var(--luna-popup-text) !important;",
        "}",
        "",
        "menuitem:hover, menu:hover, menuitem[_moz-menuactive='true'],",
        ".subviewbutton:hover, .subviewbutton[open] {",
        "    background-color: var(--luna-accent) !important;",
        "    color: var(--luna-on-accent) !important;",
        "}",
        "",
        "menuseparator {",
        "    border-color: var(--luna-line) !important;",
        "}",
        "",
    ]
    return "\n".join(lines)


def firefox_user_content(tokens: dict) -> str:
    f = tokens["platform"]["firefox"]
    light = tokens["theme"]["light"]
    lines = [
        header("/*"),
        " * Copie para <perfil>/chrome/userContent.css (about:blank, nova aba e páginas internas).",
        " */",
        "",
        "@-moz-document url-prefix('about:') {",
        "    :root {",
        f"        --luna-content-bg: {f['contentBackground']};",
        f"        --luna-content-text: {f['contentText']};",
        f"        --luna-content-muted: {f['muted']};",
        f"        --luna-content-line: {f['line']};",
        f"        --luna-content-link: {f['contentLink']};",
        f"        --luna-content-accent: {f['accent']};",
        '        --luna-wallpaper: url("redemoinho-wallpaper.png");',
        "    }",
        "",
        "    html, body, .main-content, #errorPageContainer, #viewer {",
        "        background-color: var(--luna-content-bg) !important;",
        "        color: var(--luna-content-text) !important;",
        "    }",
        "",
        "    a, a:visited {",
        "        color: var(--luna-content-link) !important;",
        "    }",
        "",
        "    hr, .table-title, table, td, th {",
        "        border-color: var(--luna-content-line) !important;",
        "    }",
        "",
        "    button, input, select, textarea {",
        "        background-color: var(--luna-content-bg) !important;",
        "        color: var(--luna-content-text) !important;",
        "        border: 1px solid var(--luna-content-line) !important;",
        "        border-radius: 12px !important;",
        "    }",
        "",
        "    button:focus-visible, input:focus-visible, select:focus-visible,",
        "    textarea:focus-visible, a:focus-visible {",
        "        border-color: var(--luna-content-accent) !important;",
        "        outline: 2px solid var(--luna-content-accent) !important;",
        "        outline-offset: 2px !important;",
        "    }",
        "",
        "    /* Nova aba e about:home. */",
        "    #newtab-search-text, .search-wrapper input, #search-handoff-button {",
        "        background-color: var(--luna-content-bg) !important;",
        "        color: var(--luna-content-text) !important;",
        "        border: 1px solid var(--luna-content-line) !important;",
        "    }",
        "",
        "    .top-site-outer .tile, .card, .info, .addon, .addon-card,",
        "    #categories, .category {",
        "        background-color: var(--luna-content-bg) !important;",
        "        color: var(--luna-content-text) !important;",
        "        border-color: var(--luna-content-line) !important;",
        "    }",
        "",
        "    .top-site-outer .title, .section-title, .addon-name {",
        "        color: var(--luna-content-text) !important;",
        "    }",
        "",
        "    @media (prefers-color-scheme: light) {",
        "        :root {",
        f"            --luna-content-bg: {light['bg']};",
        f"            --luna-content-text: {light['text']};",
        f"            --luna-content-muted: {light['muted']};",
        f"            --luna-content-line: {light['line']};",
        f"            --luna-content-link: {light['accent']};",
        f"            --luna-content-accent: {light['accent']};",
        "        }",
        "    }",
        "}",
        "",
        "/* about:blank continua chapado, só na cor do tema. */",
        "@-moz-document url('about:blank') {",
        "    html, body {",
        f"        background-color: {f['contentBackground']} !important;",
        f"        color: {f['contentText']} !important;",
        "    }",
        "}",
        "",
        "/* Nova aba e about:home: o mesmo papel de parede do desktop, com a cor do",
        "   tema por baixo. A imagem fica ao lado deste arquivo, no chrome do perfil. */",
        "@-moz-document url('about:newtab'), url('about:home') {",
        "    /* O papel de parede é sempre navy: mantém o texto claro mesmo quando o",
        "       sistema pede o esquema claro. */",
        "    :root {",
        f"        --luna-content-text: {f['contentText']};",
        f"        --luna-content-muted: {f['muted']};",
        f"        --luna-content-line: {f['line']};",
        f"        --luna-content-link: {f['contentLink']};",
        "    }",
        "",
        "    body {",
        f"        background-color: {tokens['wallpaper']['background']} !important;",
        "        background-image: var(--luna-wallpaper) !important;",
        "        background-size: cover !important;",
        "        background-position: center center !important;",
        "        background-repeat: no-repeat !important;",
        "        background-attachment: fixed !important;",
        f"        color: {f['contentText']} !important;",
        "    }",
        "",
        "    /* A imagem fica no body; as camadas internas da nova aba não a cobrem. */",
        "    html, #root, .outer-wrapper, .activity-stream, .main-content, main {",
        "        background-color: transparent !important;",
        "        background-image: none !important;",
        "    }",
        "}",
        "",
    ]
    return "\n".join(lines)


def firefox_user_js(tokens: dict) -> str:
    lines = [
        header("//"),
        "",
        "// Liga o userChrome/userContent e mantém chrome e conteúdo no tema escuro.",
        "user_pref(\"toolkit.legacyUserProfileCustomizations.stylesheets\", true);",
        "user_pref(\"browser.theme.toolbar-theme\", 0);",
        "user_pref(\"browser.theme.content-theme\", 0);",
        "user_pref(\"layout.css.prefers-color-scheme.content-override\", 0);",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Yazi
# --------------------------------------------------------------------------- #

def toml_style(*, fg: str | None = None, bg: str | None = None,
               bold: bool | None = None, underline: bool | None = None) -> str:
    """Tabela inline do tema do yazi: { fg = "#...", bg = "#...", bold = true }."""
    parts: list[str] = []
    if fg is not None:
        parts.append(f'fg = "{fg}"')
    if bg is not None:
        parts.append(f'bg = "{bg}"')
    if bold is not None:
        parts.append(f"bold = {'true' if bold else 'false'}")
    if underline is not None:
        parts.append(f"underline = {'true' if underline else 'false'}")
    return "{ " + ", ".join(parts) + " }"


def toml_rule(color: str, *, url: str | None = None, mime: str | None = None) -> str:
    selector = f'url = "{url}"' if url is not None else f'mime = "{mime}"'
    return f'    {{ {selector}, fg = "{color}" }},'


def yazi_theme(tokens: dict) -> str:
    """Tema do yazi 26.x no esquema `theme.toml`.

    Em yazi 26.x o antigo `[manager]` virou `[mgr]` e a lista de escolha é
    `[pick]`; o arquivo segue esses nomes para o yazi aceitar o tema.
    """
    dark = tokens["theme"]["dark"]
    term = tokens["terminal"]
    bg = term["bg"]
    text = term["fg"]
    surface = dark["surface"]
    muted = dark["muted"]
    line = dark["line"]
    accent = dark["accent"]
    on_accent = dark["onAccent"]
    primary = dark["primary"]
    hover = dark["hover"]
    ok = dark["ok"]
    warn = dark["warn"]
    bad = dark["bad"]
    lines = [
        header("#"),
        "# Tema do yazi 26.x; copie para ~/.config/yazi/theme.toml.",
        "",
        "[app]",
        f"overall = {toml_style(bg=bg)}",
        "",
        "[mgr]",
        f"cwd = {toml_style(fg=accent)}",
        f"find_keyword = {toml_style(fg=warn, bg=hover, bold=True)}",
        f"find_position = {toml_style(fg=on_accent, bg=warn, bold=True)}",
        f"symlink_target = {toml_style(fg=accent)}",
        f"marker_copied = {toml_style(fg=on_accent, bg=ok)}",
        f"marker_cut = {toml_style(fg=on_accent, bg=bad)}",
        f"marker_marked = {toml_style(fg=on_accent, bg=accent)}",
        f"marker_selected = {toml_style(fg=on_accent, bg=primary)}",
        f"count_copied = {toml_style(fg=on_accent, bg=ok)}",
        f"count_cut = {toml_style(fg=on_accent, bg=bad)}",
        f"count_selected = {toml_style(fg=on_accent, bg=primary)}",
        'border_symbol = "│"',
        f"border_style = {toml_style(fg=line)}",
        "",
        "[tabs]",
        f"active = {toml_style(fg=on_accent, bg=accent, bold=True)}",
        f"inactive = {toml_style(fg=muted, bg=surface)}",
        'sep_inner = { open = "|", close = "|" }',
        'sep_outer = { open = "", close = "" }',
        "",
        "[mode]",
        f"normal_main = {toml_style(fg=on_accent, bg=accent, bold=True)}",
        f"normal_alt = {toml_style(fg=text, bg=line)}",
        f"select_main = {toml_style(fg=on_accent, bg=warn, bold=True)}",
        f"select_alt = {toml_style(fg=text, bg=line)}",
        f"unset_main = {toml_style(fg=on_accent, bg=bad, bold=True)}",
        f"unset_alt = {toml_style(fg=text, bg=line)}",
        "",
        "[status]",
        f"overall = {toml_style(fg=text, bg=bg)}",
        'sep_left = { open = "", close = "" }',
        'sep_right = { open = "", close = "" }',
        f"perm_type = {toml_style(fg=accent)}",
        f"perm_read = {toml_style(fg=ok)}",
        f"perm_write = {toml_style(fg=warn)}",
        f"perm_exec = {toml_style(fg=bad)}",
        f"perm_sep = {toml_style(fg=line)}",
        f"progress_label = {toml_style(fg=text, bold=True)}",
        f"progress_normal = {toml_style(fg=primary, bg=surface)}",
        f"progress_error = {toml_style(fg=bad, bg=surface)}",
        "",
        "[pick]",
        f"border = {toml_style(fg=line)}",
        f"active = {toml_style(fg=on_accent, bg=primary)}",
        f"inactive = {toml_style(fg=text, bg=surface)}",
        "",
        "[input]",
        f"border = {toml_style(fg=accent)}",
        f"title = {toml_style(fg=text)}",
        f"value = {toml_style(fg=text)}",
        f"selected = {toml_style(fg=on_accent, bg=primary)}",
        "",
        "[notify]",
        f"title_info = {toml_style(fg=accent)}",
        f"title_warn = {toml_style(fg=warn)}",
        f"title_error = {toml_style(fg=bad)}",
        "",
        "[filetype]",
        "rules = [",
        toml_rule(accent, url="*/"),
        toml_rule(ok, mime="image/*"),
        toml_rule(warn, mime="video/*"),
        toml_rule(warn, mime="audio/*"),
        toml_rule(bad, mime="application/zip"),
        toml_rule(bad, mime="application/gzip"),
        toml_rule(bad, mime="application/x-tar"),
        toml_rule(bad, mime="application/x-bzip2"),
        toml_rule(bad, mime="application/x-7z-compressed"),
        toml_rule(bad, mime="application/x-rar"),
        toml_rule(bad, mime="application/pdf"),
        toml_rule(text, mime="text/*"),
        toml_rule(muted, url="*"),
        "]",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Dunst
# --------------------------------------------------------------------------- #

def dunst_theme(tokens: dict) -> str:
    """Config do dunst 1.13 para os toasts do desktop (substitui o mako).

    As três urgências usam o mesmo timeout de 5 s e o `[experimental]
    pause_on_mouse_over` congela a contagem com o ponteiro em cima; ao sair,
    os 5 s recomeçam do zero. A regra final vence o timeout que o app mandar,
    inclusive 0 (nunca expirar), então o toast sempre some em 5 s.
    """
    bar = tokens["platform"]["waybar"]
    lines = [
        header("#"),
        "# Copie para ~/.config/dunst/dunstrc.",
        "#",
        "# No dunst as regras casam por glob em `summary` (a sintaxe com til é",
        "# do mako, não do dunst). A regra [timeout-5s] vale para toda notificação e",
        "# vence o timeout do app, inclusive 0 = nunca expirar.",
        "",
        "[global]",
        "monitor = 0",
        "follow = mouse",
        "width = 360",
        "height = (0, 120)",
        "origin = top-right",
        "offset = (12, 12)",
        "notification_limit = 5",
        "progress_bar = true",
        "progress_bar_height = 4",
        "progress_bar_frame_width = 1",
        "progress_bar_min_width = 320",
        "progress_bar_max_width = 360",
        "indicate_hidden = yes",
        "transparency = 0",
        "separator_height = 1",
        "padding = 10",
        "horizontal_padding = 12",
        "text_icon_padding = 10",
        "frame_width = 1",
        "gap_size = 6",
        "separator_color = frame",
        "sort = yes",
        "idle_threshold = 0",
        "font = Noto Sans Mono 10",
        "markup = full",
        'format = "<b>%s</b>\\n%b"',
        "alignment = left",
        "vertical_alignment = center",
        "show_age_threshold = -1",
        "ellipsize = middle",
        "ignore_newline = no",
        "stack_duplicates = true",
        "hide_duplicate_count = false",
        "show_indicators = yes",
        "icon_position = left",
        "min_icon_size = 22",
        "max_icon_size = 22",
        "enable_recursive_icon_lookup = true",
        "sticky_history = yes",
        "history_length = 20",
        "always_run_script = true",
        "title = Dunst",
        "class = Dunst",
        "corner_radius = 8",
        "ignore_dbusclose = false",
        "force_xwayland = false",
        "",
        "[experimental]",
        "per_monitor_dpi = false",
        "pause_on_mouse_over = true",
        "",
        "[urgency_low]",
        f'background = "{bar["background"]}"',
        f'foreground = "{bar["muted"]}"',
        f'frame_color = "{bar["separator"]}"',
        f'highlight = "{bar["icon"]}"',
        "timeout = 5s",
        "",
        "[urgency_normal]",
        f'background = "{bar["background"]}"',
        f'foreground = "{bar["text"]}"',
        f'frame_color = "{bar["separator"]}"',
        f'highlight = "{bar["icon"]}"',
        "timeout = 5s",
        "",
        "[urgency_critical]",
        f'background = "{bar["background"]}"',
        f'foreground = "{bar["focused"]["text"]}"',
        f'frame_color = "{bar["critical"]}"',
        f'highlight = "{bar["critical"]}"',
        "timeout = 5s",
        "",
        "# Catch-all: o toast some em 5 s mesmo quando o app manda outro",
        "# timeout (inclusive 0, que sem esta regra significaria nunca).",
        "[timeout-5s]",
        'summary = "*"',
        "override_dbus_timeout = 5s",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Herdr
# --------------------------------------------------------------------------- #

HERDR_ROLES = (
    "accent", "panel_bg", "sidebar_bg", "active_row_bg", "selection_bg",
    "surface0", "surface1", "surface_dim", "overlay0", "overlay1", "text",
    "subtext0", "green", "yellow", "red", "blue", "teal", "mauve", "peach",
)


def herdr_palette(tokens: dict, mode: str) -> dict[str, str]:
    """Papéis do Herdr a partir dos tokens Luna (escuro por padrão)."""
    theme = tokens["theme"][mode]
    term = tokens["terminal"]
    if mode == "light":
        roles = {
            "accent": theme["accent"],
            "panel_bg": theme["surface"],
            "sidebar_bg": theme["bg"],
            "active_row_bg": theme["active"],
            "selection_bg": theme["primary"],
            "surface0": theme["surface"],
            "surface1": theme["track"],
            "surface_dim": theme["hover"],
            "overlay0": theme["line"],
            "overlay1": theme["muted"],
            "text": theme["text"],
            "subtext0": theme["muted"],
            "green": theme["ok"],
            "yellow": theme["warn"],
            "red": theme["bad"],
            "blue": theme["primary"],
            "teal": tokens["palette"]["teal"],
            "mauve": term["ansi"][5],
            "peach": theme["warn"],
        }
    else:
        roles = {
            "accent": theme["accent"],
            "panel_bg": theme["surface"],
            "sidebar_bg": theme["bg"],
            "active_row_bg": theme["active"],
            "selection_bg": theme["primary"],
            "surface0": theme["surface"],
            "surface1": theme["track"],
            "surface_dim": theme["hover"],
            "overlay0": theme["line"],
            "overlay1": theme["muted"],
            "text": theme["text"],
            "subtext0": theme["muted"],
            "green": theme["ok"],
            "yellow": theme["warn"],
            "red": theme["bad"],
            "blue": term["ansi"][4],
            "teal": term["ansi"][6],
            "mauve": term["ansi"][13],
            "peach": term["ansi"][11],
        }
    return {role: roles[role].lower() for role in HERDR_ROLES}


def herdr_theme(tokens: dict) -> str:
    """Fragmento TOML mesclado em ~/.config/herdr/config.toml pelo install_herdr.py.

    O `[theme.custom]` usa o tema escuro (superfície padrão da marca); o claro só
    entra com `auto_switch = true`, por isso vem também em `[theme.custom.light]`.
    Não mexe em `[ui]`: o merge preserva o resto do config.
    """
    dark = herdr_palette(tokens, "dark")
    light = herdr_palette(tokens, "light")
    lines = [
        header("#"),
        "# Aplicado por brand/install_herdr.py; recarregue com `herdr server reload-config`.",
        "",
        "[theme]",
        'name = "catppuccin"',
        "",
    ]
    for title, roles in (
        ("theme.custom", dark),
        ("theme.custom.dark", dark),
        ("theme.custom.light", light),
    ):
        lines.append(f"[{title}]")
        for role in HERDR_ROLES:
            lines.append(f'{role} = "{roles[role]}"')
        lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# OpenCode (tema V2)
# --------------------------------------------------------------------------- #

OPENCODE_HUES = ("gray", "red", "orange", "yellow", "green", "cyan", "blue", "purple")
OPENCODE_HUE_ALIASES = ("accent", "interactive", "neutral")

# Passos da rampa: no escuro, 100 é o mais claro; no claro, 100 é o mais escuro.
OPENCODE_RAMP = {
    "dark": {100: 0.62, 200: 0.44, 300: 0.24, 400: 0.0,
             500: 0.14, 600: 0.30, 700: 0.47, 800: 0.64, 900: 0.80},
    "light": {100: 0.48, 200: 0.30, 300: 0.13, 400: 0.0,
              500: 0.18, 600: 0.36, 700: 0.54, 800: 0.72, 900: 0.88},
}


def opencode_hue_anchors(tokens: dict, mode: str) -> dict[str, str]:
    """Cor central (passo 400) de cada família, derivada dos tokens Luna."""
    palette = tokens["palette"]
    theme = tokens["theme"][mode]
    ansi = tokens["terminal"]["ansi"]
    orange = mix_hex(theme["warn"], theme["bad"], 0.42)
    if mode == "dark":
        return {
            "gray": palette["steel-soft"],
            "red": theme["bad"],
            "orange": orange,
            "yellow": ansi[11],
            "green": theme["ok"],
            "cyan": ansi[6],
            "blue": palette["blue-bright"],
            "purple": ansi[13],
        }
    return {
        "gray": palette["steel"],
        "red": theme["bad"],
        "orange": orange,
        "yellow": mix_hex(ansi[3], palette["navy-deep"], 0.28),
        "green": theme["ok"],
        "cyan": mix_hex(ansi[6], palette["navy-deep"], 0.42),
        "blue": palette["blue-deep"],
        "purple": mix_hex(ansi[5], palette["navy-deep"], 0.42),
    }


def opencode_hue_palette(tokens: dict, mode: str) -> dict[str, dict[str, str] | str]:
    """As oito famílias de hue com os nove passos exigidos pelo tema V2."""
    moon = tokens["palette"]["moon"]
    navy = tokens["palette"]["navy-deep"]
    ramp = OPENCODE_RAMP[mode]
    palette: dict[str, dict[str, str]] = {}
    for hue, core in opencode_hue_anchors(tokens, mode).items():
        steps: dict[str, str] = {}
        for step, weight in ramp.items():
            if weight == 0:
                steps[str(step)] = core
            else:
                target = moon if (mode == "dark") == (step < 500) else navy
                steps[str(step)] = mix_hex(core, target, weight)
        palette[hue] = steps
    palette.update({
        "accent": "$hue.cyan" if mode == "dark" else "$hue.blue",
        "interactive": "$hue.cyan" if mode == "dark" else "$hue.blue",
        "neutral": "$hue.gray",
    })
    return palette


def opencode_tokens(tokens: dict, mode: str) -> dict:
    """Grupos semânticos do tema V2 para um modo, com as cores Luna."""
    palette = tokens["palette"]
    theme = tokens["theme"][mode]
    ansi = tokens["terminal"]["ansi"]
    text = theme["text"]
    bg = theme["bg"]
    muted = theme["muted"]
    line = theme["line"]
    accent = theme["accent"]
    ok = theme["ok"]
    warn = theme["warn"]
    bad = theme["bad"]
    info = accent if mode == "light" else ansi[4]
    link_alt = palette["blue-deep"] if mode == "light" else ansi[6]
    keyword = mix_hex(ansi[13], palette["navy-deep"], 0.42) if mode == "light" else ansi[13]
    faint = palette["steel"] if mode == "dark" else palette["steel-soft"]
    subtle = palette["steel"] if mode == "light" else palette["steel-soft"]
    function = theme["primary"] if mode == "light" else ansi[4]
    variable = theme["bad"] if mode == "light" else ansi[1]
    return {
        "text": {
            "base": text,
            "muted": muted,
            "faint": faint,
            "action": {
                "primary": {
                    "base": accent,
                    "$hovered": palette["blue-bright"] if mode == "light" else text,
                    "$focused": accent,
                    "$selected": theme["onAccent"],
                    "$disabled": muted,
                },
                "secondary": {"base": muted, "$hovered": text},
                "destructive": {"base": bad, "$disabled": muted},
            },
            "formfield": {
                "base": text,
                "$hovered": accent,
                "$focused": accent,
                "$pressed": accent,
                "$disabled": muted,
                "$selected": accent,
            },
            "feedback": {
                "error": {"base": bad},
                "warning": {"base": warn},
                "success": {"base": ok},
                "info": {"base": info},
            },
        },
        "background": {
            "base": bg,
            "raised": {
                "base": theme["surface"],
                "high": theme["hover"],
                "max": theme["active"],
            },
            "action": {
                "primary": {
                    "base": "transparent",
                    "$hovered": theme["hover"],
                    "$focused": accent,
                    "$selected": "transparent",
                },
                "secondary": {"base": "transparent"},
                "destructive": {"base": bad},
            },
            "formfield": {"base": bg},
            "feedback": {
                "error": {"base": bg},
                "warning": {"base": bg},
                "success": {"base": bg},
                "info": {"base": bg},
            },
        },
        "border": {"base": line},
        "scrollbar": {"base": palette["steel-dark"] if mode == "dark" else palette["steel"]},
        "diff": {
            "text": {
                "added": ok,
                "removed": bad,
                "context": muted,
                "hunkHeader": subtle,
            },
            "background": {
                "added": mix_hex(bg, ok, 0.16),
                "removed": mix_hex(bg, bad, 0.16),
                "context": theme["surface"],
            },
            "highlight": {
                "added": mix_hex(ok, text, 0.30),
                "removed": mix_hex(bad, text, 0.30),
            },
            "lineNumber": {
                "text": muted,
                "background": {
                    "added": mix_hex(bg, ok, 0.07),
                    "removed": mix_hex(bg, bad, 0.07),
                },
            },
        },
        "syntax": {
            "comment": muted,
            "keyword": keyword,
            "function": function,
            "variable": variable,
            "string": ok,
            "number": warn,
            "type": accent,
            "operator": link_alt,
            "punctuation": text,
        },
        "markdown": {
            "text": text,
            "heading": accent,
            "link": info,
            "linkText": link_alt,
            "code": ok,
            "blockQuote": warn,
            "emphasis": warn,
            "strong": accent,
            "horizontalRule": muted,
            "listItem": info,
            "listEnumeration": link_alt,
            "image": info,
            "imageText": link_alt,
            "codeBlock": text,
        },
        "@dialog": {
            "background": {
                "base": "$background.raised.base",
                "action": {
                    "primary": {"$hovered": "$background.raised.high"},
                    "secondary": {"$hovered": "$background.raised.high"},
                },
            },
        },
    }


def opencode_theme(tokens: dict) -> str:
    """Tema V2 completo em JSON, no formato de ~/.config/opencode/themes/.

    O `base` já é o escuro da marca; o modo claro substitui os grupos
    semânticos e traz a própria paleta de hues. Referências `$` seguem o
    formato do OpenCode e são resolvidas na leitura.
    """
    categorical = ["accent", "cyan", "green", "orange", "red", "blue", "purple"]
    theme = {
        "$schema": "https://opencode.ai/theme.json",
        "base": {"categorical": categorical, **opencode_tokens(tokens, "dark")},
        "light": {
            "hue": opencode_hue_palette(tokens, "light"),
            "categorical": categorical,
            **opencode_tokens(tokens, "light"),
        },
        "dark": {"hue": opencode_hue_palette(tokens, "dark")},
    }
    return json.dumps(theme, indent=2, ensure_ascii=False) + "\n"


# --------------------------------------------------------------------------- #
# Claude Code (tema custom + status line)
# --------------------------------------------------------------------------- #

def claude_theme(tokens: dict) -> str:
    """Tema custom do Claude Code (`~/.claude/themes/redemoinho.json`).

    O `base` é o preset escuro e os `overrides` cobrem texto, estado, entrada,
    diff, medidor de uso e cores dos subagentes com os tokens Luna.
    """
    theme = tokens["theme"]["dark"]
    palette = tokens["palette"]
    ansi = tokens["terminal"]["ansi"]
    bg = theme["bg"]
    orange = mix_hex(theme["warn"], theme["bad"], 0.42)
    pink = mix_hex(theme["bad"], palette["moon"], 0.35)
    warning_shimmer = mix_hex(theme["warn"], palette["moon"], 0.35)
    subagents = {
        "red": theme["bad"],
        "blue": ansi[4],
        "green": theme["ok"],
        "yellow": ansi[11],
        "purple": ansi[13],
        "orange": orange,
        "pink": pink,
        "cyan": ansi[6],
    }
    overrides = {
        # Texto e acento
        "claude": theme["accent"],
        "text": theme["text"],
        "inverseText": theme["onAccent"],
        "inactive": theme["muted"],
        "subtle": palette["steel-deep"],
        "suggestion": palette["blue-bright"],
        "permission": theme["accent"],
        "remember": ansi[6],
        # Estado
        "success": theme["ok"],
        "error": theme["bad"],
        "warning": theme["warn"],
        "merged": ansi[13],
        # Entrada e modos
        "promptBorder": palette["steel-dark"],
        "planMode": theme["accent"],
        "autoAccept": theme["ok"],
        "bashBorder": theme["warn"],
        "ide": ansi[6],
        "fastMode": theme["warn"],
        "effortUltra": ansi[13],
        # Diff
        "diffAdded": mix_hex(bg, theme["ok"], 0.22),
        "diffRemoved": mix_hex(bg, theme["bad"], 0.22),
        "diffAddedDimmed": mix_hex(bg, theme["ok"], 0.10),
        "diffRemovedDimmed": mix_hex(bg, theme["bad"], 0.10),
        "diffAddedWord": mix_hex(bg, theme["ok"], 0.38),
        "diffRemovedWord": mix_hex(bg, theme["bad"], 0.38),
        # Mensagens e seleção
        "userMessageBackground": theme["surface"],
        "userMessageBackgroundHover": theme["hover"],
        "bashMessageBackgroundColor": mix_hex(bg, palette["teal"], 0.20),
        "memoryBackgroundColor": mix_hex(bg, theme["primary"], 0.22),
        "selectionBg": theme["primary"],
        "composerSidebarBackground": mix_hex(bg, theme["surface"], 0.55),
        # Medidor de uso e rótulos
        "rate_limit_fill": theme["accent"],
        "rate_limit_empty": theme["track"],
        "briefLabelYou": ansi[4],
        "briefLabelClaude": theme["accent"],
        # Shimmer dos indicadores
        "claudeShimmer": palette["moon"],
        "warningShimmer": warning_shimmer,
        "permissionShimmer": palette["moon"],
        "promptBorderShimmer": theme["accent"],
        "inactiveShimmer": palette["steel-soft"],
        "fastModeShimmer": warning_shimmer,
    }
    for hue, color in subagents.items():
        overrides[f"{hue}_FOR_SUBAGENTS_ONLY"] = color
    data = {"name": "Redemoinho", "base": "dark", "overrides": overrides}
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


# --------------------------------------------------------------------------- #
# Rofi / Wofi
# --------------------------------------------------------------------------- #

def rofi_theme(tokens: dict) -> str:
    launcher = tokens["platform"]["launcher"]
    selected = launcher["selected"]
    lines = [
        header("/*"),
        " * Copie para ~/.config/rofi/redemoinho.rasi e use com -theme.",
        " */",
        "",
        "* {",
        f"    bg: {launcher['background']};",
        f"    fg: {launcher['text']};",
        f"    muted: {launcher['muted']};",
        f"    line: {launcher['line']};",
        f"    sel-bg: {selected['background']};",
        f"    sel-fg: {selected['text']};",
        f"    urgent: {launcher['urgent']};",
        f"    font: \"{launcher['font']}\";",
        f"    radius: {launcher['radius']}px;",
        f"    pad: {launcher['padding']}px;",
        "}",
        "",
        "window {",
        f"    transparency: \"{launcher['opacity']}%\";",
        "    background-color: @bg;",
        "    border: 1px;",
        "    border-color: @line;",
        "    border-radius: @radius;",
        "    padding: @pad;",
        f"    width: {launcher['width']}px;",
        "}",
        "",
        "mainbox {",
        "    spacing: 8px;",
        "    background-color: @bg;",
        "}",
        "",
        "inputbar {",
        "    children: [ prompt, entry ];",
        "    spacing: 8px;",
        "    padding: 8px 10px;",
        "    border: 1px;",
        "    border-color: @line;",
        "    border-radius: 6px;",
        "    background-color: @bg;",
        "}",
        "",
        "prompt {",
        "    text-color: @muted;",
        "}",
        "",
        "entry {",
        "    text-color: @fg;",
        "    background-color: @bg;",
        "    placeholder-color: @muted;",
        "    cursor: text;",
        "}",
        "",
        "listview {",
        "    lines: 10;",
        "    spacing: 2px;",
        "    padding: 2px 0 0 0;",
        "    background-color: @bg;",
        "}",
        "",
        "element {",
        "    padding: 6px 8px;",
        "    border-radius: 6px;",
        "    background-color: @bg;",
        "    text-color: @fg;",
        "}",
        "",
        "element-text {",
        "    background-color: inherit;",
        "    text-color: inherit;",
        "}",
        "",
        "element-icon {",
        "    background-color: transparent;",
        "}",
        "",
        "textbox {",
        "    background-color: @bg;",
        "    text-color: @fg;",
        "}",
        "",
        "element.normal.normal {",
        "    background-color: @bg;",
        "    text-color: @fg;",
        "}",
        "",
        "element.alternate.normal {",
        "    background-color: @bg;",
        "    text-color: @fg;",
        "}",
        "",
        "element selected {",
        "    background-color: @sel-bg;",
        "    text-color: @sel-fg;",
        "}",
        "",
        "element.selected.normal {",
        "    background-color: @sel-bg;",
        "    text-color: @sel-fg;",
        "}",
        "",
        "element urgent {",
        "    text-color: @urgent;",
        "}",
        "",
    ]
    return "\n".join(lines)


def wofi_style(tokens: dict) -> str:
    launcher = tokens["platform"]["launcher"]
    selected = launcher["selected"]
    opacity = launcher["opacity"] / 100
    lines = [
        header("/*"),
        " * Copie para ~/.config/wofi/style.css.",
        " */",
        "",
        "window {",
        f"    background-color: {rgba_css(launcher['background'], opacity)};",
        f"    border: 1px solid {launcher['line']};",
        f"    border-radius: {launcher['radius']}px;",
        f"    padding: {launcher['padding']}px;",
        f"    color: {launcher['text']};",
        f"    font-family: \"JetBrains Mono\";",
        "    font-size: 10pt;",
        "}",
        "",
        "#input {",
        f"    background-color: {launcher['background']};",
        f"    color: {launcher['text']};",
        f"    border: 1px solid {launcher['line']};",
        f"    border-radius: {launcher['radius']}px;",
        "    padding: 8px 10px;",
        "    margin-bottom: 8px;",
        "}",
        "",
        "#input:focus {",
        f"    border-color: {selected['background']};",
        "}",
        "",
        "#input::placeholder {",
        f"    color: {launcher['muted']};",
        "}",
        "",
        "#entry {",
        "    padding: 8px 12px;",
        "    border-radius: 8px;",
        f"    color: {launcher['text']};",
        "}",
        "",
        "#entry:hover {",
        f"    background-color: {launcher['selected']['background']};",
        f"    color: {launcher['selected']['text']};",
        "}",
        "",
        "#entry:selected, #text:selected {",
        f"    background-color: {selected['background']};",
        f"    color: {selected['text']};",
        "}",
        "",
        "#entry.urgent {",
        f"    color: {launcher['urgent']};",
        "}",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# CSS web
# --------------------------------------------------------------------------- #

def web_tokens(tokens: dict) -> str:
    light = tokens["theme"]["light"]
    dark = tokens["theme"]["dark"]
    typo = tokens["type"]
    motion = tokens["motion"]
    radius = tokens["radius"]

    def theme_block(theme: dict, indent: str = "    ") -> list[str]:
        keys = (
            "bg", "surface", "text", "muted", "line", "track", "hover", "active",
            "accent", "onAccent", "primary", "onPrimary", "glow", "ok", "warn", "bad",
        )
        return [f"{indent}--luna-{kebab_case(key)}: {theme[key]};" for key in keys]

    lines = [
        header("/*"),
        " * Tokens Luna em CSS. `:root` é o claro; o escuro entra por prefers-color-scheme.",
        " */",
        "",
        ":root {",
        "    color-scheme: light dark;",
        *theme_block(light),
        f"    --luna-font-ui: {typo['family']};",
        f"    --luna-font-mono: {typo['mono']};",
        f"    --luna-text-base: {typo['base']['size']}px;",
        f"    --luna-line-base: {typo['base']['lineHeight']};",
        f"    --luna-text-display: {typo['display']['size']}px;",
        f"    --luna-weight-display: {typo['display']['weight']};",
        f"    --luna-text-section: {typo['section']['size']}px;",
        f"    --luna-weight-section: {typo['section']['weight']};",
        f"    --luna-text-title: {typo['title']['size']}px;",
        f"    --luna-weight-title: {typo['title']['weight']};",
        f"    --luna-text-body: {typo['body']['size']}px;",
        f"    --luna-weight-body: {typo['body']['weight']};",
        f"    --luna-text-label: {typo['label']['size']}px;",
        f"    --luna-weight-label: {typo['label']['weight']};",
        f"    --luna-tracking-label: {typo['label']['tracking']}em;",
        f"    --luna-text-caption: {typo['caption']['size']}px;",
        f"    --luna-weight-caption: {typo['caption']['weight']};",
        f"    --luna-text-state: {typo['state']['size']}px;",
        f"    --luna-weight-state: {typo['state']['weight']};",
        f"    --luna-text-metric: {typo['metric']['size']}px;",
        f"    --luna-weight-metric: {typo['metric']['weight']};",
        f"    --luna-text-button: {typo['button']['size']}px;",
        f"    --luna-weight-button: {typo['button']['weight']};",
        f"    --luna-text-heading: {typo['heading']['size']}px;",
        f"    --luna-weight-heading: {typo['heading']['weight']};",
        f"    --luna-text-hero: {typo['hero']['size']}px;",
        f"    --luna-weight-hero: {typo['hero']['weight']};",
    ]
    for role in (
        "base", "display", "section", "title", "body", "label", "caption",
        "state", "metric", "button", "heading", "hero",
    ):
        lines.append(f"    --luna-line-{role}: {typo[role]['lineHeight']};")
    for space in tokens["space"]:
        lines.append(f"    --luna-space-{space}: {space}px;")
    lines += [
        f"    --luna-radius-control: {radius['control']}px;",
        f"    --luna-radius-card: {radius['card']}px;",
        f"    --luna-bar-height: {tokens['bar']['height']}px;",
        f"    --luna-action-hover: {tokens['palette']['blue-bright']};",
        f"    --luna-focus-halo: {rgba_css(light['glow'], 0.35)};",
        f"    --luna-motion-fast: {motion['fast']}ms;",
        f"    --luna-motion-base: {motion['base']}ms;",
        f"    --luna-motion-slow: {motion['slow']}ms;",
        f"    --luna-ease: {motion['easing']};",
        "    --luna-max-width: 560px;",
        "}",
        "",
        "@media (prefers-color-scheme: dark) {",
        "    :root {",
        *theme_block(dark, "        "),
        f"        --luna-focus-halo: {rgba_css(dark['glow'], 0.35)};",
        "    }",
        "}",
        "",
        "body {",
        "    margin: 0;",
        "    background-color: var(--luna-bg);",
        "    color: var(--luna-text);",
        "    font-family: var(--luna-font-ui);",
        "    font-size: var(--luna-text-base);",
        "    line-height: var(--luna-line-base);",
        "}",
        "",
        "code, pre, kbd, samp {",
        "    font-family: var(--luna-font-mono);",
        "}",
        "",
        "a {",
        "    color: var(--luna-accent);",
        "}",
        "",
        ":focus-visible {",
        "    outline: 2px solid var(--luna-accent);",
        "    outline-offset: 2px;",
        "    box-shadow: 0 0 0 4px var(--luna-focus-halo);",
        "}",
        "",
        "@media (prefers-reduced-motion: reduce) {",
        "    :root {",
        "        --luna-motion-fast: 0ms;",
        "        --luna-motion-base: 80ms;",
        "        --luna-motion-slow: 80ms;",
        "    }",
        "}",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Android
# --------------------------------------------------------------------------- #

def android_colors(tokens: dict, mode: str) -> str:
    android = tokens["platform"]["android"][mode]
    roles = (
        "bg", "surface", "elevated", "text", "muted", "line", "track", "hover",
        "active", "accent", "onAccent", "primary", "onPrimary", "ok", "warn",
        "bad", "systemBar", "systemBarIcons",
    )
    lines = [
        header("<!--", " -->"),
        "<resources>",
    ]
    for role in roles:
        lines.append(
            f'    <color name="luna_{snake_case(role)}">{android_color(android[role])}</color>'
        )
    lines += [
        "</resources>",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Papéis de parede
# --------------------------------------------------------------------------- #

def wallpaper_svg(tokens: dict, width: int, height: int, paths: list[str]) -> str:
    wall = tokens["wallpaper"]
    halo = wall["halo"]
    center_x = width / 2
    center_y = height / 2
    halo_radius = min(width, height) * halo["radius"]
    scale = min(width, height) * wall["spiralScale"] / 108
    lines = [
        header("<!--", " -->"),
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        "  <defs>",
        '    <radialGradient id="luna-halo" cx="50%" cy="50%" r="50%">',
        f'      <stop offset="0%" stop-color="{halo["color"]}" stop-opacity="{halo["opacity"]}"/>',
        f'      <stop offset="55%" stop-color="{halo["color"]}" stop-opacity="{halo["opacity"] * 0.4:g}"/>',
        f'      <stop offset="100%" stop-color="{wall["background"]}" stop-opacity="0"/>',
        "    </radialGradient>",
        "  </defs>",
        f'  <rect width="{width}" height="{height}" fill="{wall["background"]}"/>',
        f'  <circle cx="{center_x:g}" cy="{center_y:g}" r="{halo_radius:g}" fill="url(#luna-halo)"/>',
        f'  <g transform="translate({center_x:g} {center_y:g}) scale({scale:.4f}) '
        'translate(-54 -54)" fill="none" '
        f'stroke="{wall["stroke"]}" stroke-width="7" stroke-linecap="round" '
        f'stroke-linejoin="round" opacity="{wall["strokeOpacity"]}">',
    ]
    for path in paths:
        lines.append(f'    <path d="{path}"/>')
    lines += [
        "  </g>",
        "</svg>",
        "",
    ]
    return "\n".join(lines)


def rasterize(svg_text: str, width: int, height: int) -> bytes:
    if shutil.which("rsvg-convert") is None:
        raise RuntimeError("rsvg-convert não encontrado (pacote librsvg)")
    with tempfile.TemporaryDirectory() as tmp:
        source = pathlib.Path(tmp, "wallpaper.svg")
        source.write_text(svg_text, encoding="utf-8")
        proc = subprocess.run(
            ["rsvg-convert", "-w", str(width), "-h", str(height), str(source)],
            capture_output=True,
            check=False,
        )
    if proc.returncode != 0:
        raise RuntimeError(f"rsvg-convert falhou: {proc.stderr.decode(errors='replace')}")
    return proc.stdout


# --------------------------------------------------------------------------- #
# Prévia HTML
# --------------------------------------------------------------------------- #

def preview_html(tokens: dict) -> str:
    light = tokens["theme"]["light"]
    dark = tokens["theme"]["dark"]
    typo = tokens["type"]
    motion = tokens["motion"]
    radius = tokens["radius"]
    roles = (
        ("bg", "fundo"), ("surface", "superfície"), ("text", "texto"),
        ("muted", "apoio"), ("line", "linha"), ("track", "trilho"),
        ("hover", "realce"), ("active", "ativo"), ("accent", "acento"),
        ("primary", "ação"), ("ok", "ok"), ("warn", "aviso"), ("bad", "ruim"),
    )

    def swatches(theme: dict) -> str:
        return "".join(
            f'<figure class="swatch"><span style="background:{theme[key]}"></span>'
            f'<figcaption>{label}<code>{theme[key]}</code></figcaption></figure>'
            for key, label in roles
        )

    def ramp_rows() -> str:
        parts = []
        for name, steps in tokens["ramps"].items():
            chips = "".join(
                f'<span class="chip" style="background:{color}" title="{name} {step}">'
                f'<b>{step}</b><code>{color}</code></span>'
                for step, color in steps.items()
            )
            parts.append(f'<div class="ramp"><h3>{name}</h3><div class="chips">{chips}</div></div>')
        return "".join(parts)

    def type_rows() -> str:
        parts = []
        for role in (
            "hero", "display", "metric", "heading", "title", "base", "body",
            "caption", "state", "label", "button", "section",
        ):
            if role not in typo:
                continue
            spec = typo[role]
            size = spec.get("size")
            weight = spec.get("weight", 400)
            line = spec.get("lineHeight", 1.3)
            extra = ""
            if spec.get("uppercase"):
                extra += " text-transform:uppercase;letter-spacing:%sem;" % spec.get("tracking", 0)
            parts.append(
                f'<div class="type-row"><span class="type-name">{role}</span>'
                f'<span class="type-sample" style="font-size:{size}px;font-weight:{weight};'
                f'line-height:{line};{extra}">Texto de exemplo 0123456789</span>'
                f'<code>{size}/{weight}</code></div>'
            )
        return "".join(parts)

    platforms = "".join(
        f'<span class="platform">{name}</span>'
        for name in ("Sway", "Ghostty", "GTK 3/4", "KDE/Dolphin", "Firefox", "Rofi", "Wofi", "Android", "Web")
    )

    html = f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Luna — prévia do sistema de design</title>
<style>
{header("/*", " */")}
:root {{
    color-scheme: light dark;
    --bg: {light['bg']}; --surface: {light['surface']}; --text: {light['text']};
    --muted: {light['muted']}; --line: {light['line']}; --track: {light['track']};
    --hover: {light['hover']}; --active: {light['active']}; --accent: {light['accent']};
    --on-accent: {light['onAccent']}; --primary: {light['primary']}; --ok: {light['ok']};
    --warn: {light['warn']}; --bad: {light['bad']}; --glow: {light['glow']};
    --radius-control: {radius['control']}px; --radius-card: {radius['card']}px;
    --font-ui: {typo['family']}; --font-mono: {typo['mono']};
    --fast: {motion['fast']}ms; --base: {motion['base']}ms; --slow: {motion['slow']}ms;
    --ease: {motion['easing']};
}}
@media (prefers-color-scheme: dark) {{
    :root {{
        --bg: {dark['bg']}; --surface: {dark['surface']}; --text: {dark['text']};
        --muted: {dark['muted']}; --line: {dark['line']}; --track: {dark['track']};
        --hover: {dark['hover']}; --active: {dark['active']}; --accent: {dark['accent']};
        --on-accent: {dark['onAccent']}; --primary: {dark['primary']}; --ok: {dark['ok']};
        --warn: {dark['warn']}; --bad: {dark['bad']}; --glow: {dark['glow']};
    }}
}}
* {{ box-sizing: border-box; }}
body {{
    margin: 0; padding: 32px 20px 64px;
    background: var(--bg); color: var(--text);
    font-family: var(--font-ui); font-size: {typo['base']['size']}px;
    line-height: {typo['base']['lineHeight']};
}}
main {{ max-width: 1080px; margin: 0 auto; }}
header {{ max-width: 620px; margin-bottom: 40px; }}
.label {{
    margin: 0 0 8px; color: var(--accent); font-size: {typo['label']['size']}px;
    font-weight: {typo['label']['weight']}; text-transform: uppercase;
    letter-spacing: {typo['label']['tracking']}em;
}}
h1 {{ margin: 0 0 12px; font-size: {typo['hero']['size']}px; font-weight: {typo['hero']['weight']};
     line-height: {typo['hero']['lineHeight']}; }}
h2 {{ margin: 40px 0 16px; font-size: {typo['section']['size']}px; font-weight: {typo['section']['weight']};
     text-transform: uppercase; letter-spacing: {typo['section']['tracking']}em; color: var(--muted); }}
h3 {{ margin: 0 0 8px; font-size: {typo['title']['size']}px; font-weight: {typo['title']['weight']}; }}
code {{ font-family: var(--font-mono); font-size: .82em; color: var(--muted); }}
.panels {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px; }}
.panel {{
    background: var(--surface); border: 1px solid var(--line);
    border-radius: var(--radius-card); padding: 16px;
}}
.panel h3 {{ margin-bottom: 12px; }}
.swatches {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(120px, 1fr)); gap: 10px; }}
.swatch {{ margin: 0; }}
.swatch span {{ display: block; height: 44px; border: 1px solid var(--line); border-radius: 8px; }}
.swatch figcaption {{ display: flex; flex-direction: column; gap: 1px; padding-top: 6px; font-size: 12px; }}
.swatch code {{ font-size: 11px; }}
.ramp {{ margin-bottom: 16px; }}
.chips {{ display: flex; flex-wrap: wrap; gap: 6px; }}
.chip {{
    display: flex; flex-direction: column; justify-content: space-between;
    width: 92px; height: 56px; padding: 6px; border-radius: 8px;
    border: 1px solid var(--line); font-size: 11px; color: #f7fbfd;
    text-shadow: 0 1px 2px rgba(0, 0, 0, .45);
}}
.chip b {{ font-weight: 600; }}
.type-row {{
    display: grid; grid-template-columns: 92px 1fr auto; align-items: baseline; gap: 12px;
    padding: 8px 0; border-bottom: 1px solid var(--line);
}}
.type-row:last-child {{ border-bottom: 0; }}
.type-name {{ color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: .08em; }}
.components {{ display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }}
.btn {{
    min-height: 48px; padding: 0 16px; border-radius: var(--radius-control);
    font: inherit; font-size: {typo['button']['size']}px; font-weight: {typo['button']['weight']};
    border: 1px solid transparent; cursor: pointer;
    transition: background var(--fast) var(--ease), color var(--fast) var(--ease);
}}
.btn-primary {{ background: var(--primary); color: var(--on-primary); }}
.btn-primary:hover {{ background: {tokens['palette']['blue-bright']}; }}
.btn-secondary {{ background: var(--surface); color: var(--accent); border-color: var(--line); }}
.btn-secondary:hover {{ background: var(--hover); }}
.btn-ghost {{ background: transparent; color: var(--accent); }}
.card {{
    max-width: 320px; background: var(--surface); border: 1px solid var(--line);
    border-radius: var(--radius-card); padding: 16px;
}}
.card p {{ margin: 4px 0 0; color: var(--muted); font-size: {typo['caption']['size']}px; }}
.bar {{ height: {tokens['bar']['height']}px; background: var(--track); border-radius: 3px; overflow: hidden; }}
.bar span {{ display: block; height: 100%; width: 64%; background: var(--ok); }}
.state {{ display: inline-flex; align-items: center; gap: 8px; font-size: {typo['state']['size']}px; font-weight: {typo['state']['weight']}; }}
.dot {{ width: 8px; height: 8px; border-radius: 999px; background: var(--ok); }}
.state.warn .dot {{ background: var(--warn); }}
.state.bad .dot {{ background: var(--bad); }}
.platforms {{ display: flex; flex-wrap: wrap; gap: 8px; }}
.platform {{
    padding: 6px 12px; border: 1px solid var(--line); border-radius: 999px;
    background: var(--surface); color: var(--muted); font-size: 13px;
}}
.wallpapers {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 16px; }}
.wallpapers img {{ display: block; width: 100%; border: 1px solid var(--line); border-radius: var(--radius-card); }}
footer {{ margin-top: 48px; color: var(--muted); font-size: {typo['caption']['size']}px; }}
</style>
</head>
<body>
<main>
<header>
    <p class="label">Sistema de design</p>
    <h1>Luna</h1>
</header>

<section>
    <h2>Paleta</h2>
    <div class="panels">
        <div class="panel"><h3>Claro</h3><div class="swatches">{swatches(light)}</div></div>
        <div class="panel"><h3>Escuro</h3><div class="swatches">{swatches(dark)}</div></div>
    </div>
</section>

<section>
    <h2>Rampas</h2>
    {ramp_rows()}
</section>

<section>
    <h2>Tipografia</h2>
    <div class="panel">{type_rows()}</div>
</section>

<section>
    <h2>Componentes</h2>
    <div class="panel">
        <div class="components">
            <button class="btn btn-primary">Ação primária</button>
            <button class="btn btn-secondary">Ação secundária</button>
            <button class="btn btn-ghost">Fantasma</button>
            <div class="card">
                <h3>Cartão</h3>
                <p>Superfície com borda de 1 px, raio 16 e sem sombra.</p>
            </div>
        </div>
        <div style="margin-top:20px;display:grid;gap:12px;max-width:420px">
            <div class="bar"><span></span></div>
            <div class="state"><span class="dot"></span>Operacional</div>
            <div class="state warn"><span class="dot"></span>Atenção</div>
            <div class="state bad"><span class="dot"></span>Fora do ar</div>
        </div>
    </div>
</section>

<section>
    <h2>Plataformas</h2>
    <div class="platforms">{platforms}</div>
</section>

<section>
    <h2>Papéis de parede</h2>
    <div class="wallpapers">
        <img src="wallpapers/redemoinho-1080x2400.png" alt="Papel de parede 1080 por 2400, fundo navy com a espiral em glow">
    </div>
</section>

<footer>Gerado por brand/make_theme.py a partir de brand/tokens.json; não editar à mão.</footer>
</main>
</body>
</html>
"""
    return html


# --------------------------------------------------------------------------- #
# Montagem, --check e CLI
# --------------------------------------------------------------------------- #

def render(tokens: dict, source: pathlib.Path) -> dict[str, str | bytes]:
    paths = spiral_paths(source)
    files: dict[str, str | bytes] = {
        "sway/redemoinho-colors.conf": sway_colors(tokens),
        "sway/redemoinho-bar-colors.snippet": sway_bar_snippet(tokens),
        "waybar/style.css": waybar_style(tokens),
        "ghostty/redemoinho": ghostty_theme(tokens),
        "gtk-3.0/gtk.css": gtk_css(tokens, "dark", 3),
        "gtk-3.0/gtk-light.css": gtk_css(tokens, "light", 3),
        "gtk-3.0/settings.ini": gtk_settings(tokens, 3),
        "gtk-4.0/gtk.css": gtk_css(tokens, "dark", 4),
        "gtk-4.0/gtk-light.css": gtk_css(tokens, "light", 4),
        "gtk-4.0/settings.ini": gtk_settings(tokens, 4),
        "kde/Redemoinho.colors": kde_colors(tokens, "dark"),
        "kde/RedemoinhoLight.colors": kde_colors(tokens, "light"),
        "firefox/userChrome.css": firefox_user_chrome(tokens),
        "firefox/userContent.css": firefox_user_content(tokens),
        "firefox/user.js": firefox_user_js(tokens),
        "rofi/redemoinho.rasi": rofi_theme(tokens),
        "wofi/style.css": wofi_style(tokens),
        "yazi/theme.toml": yazi_theme(tokens),
        "dunst/dunstrc": dunst_theme(tokens),
        "herdr/redemoinho.toml": herdr_theme(tokens),
        "opencode/redemoinho.json": opencode_theme(tokens),
        "claude/redemoinho.json": claude_theme(tokens),
        "web/tokens.css": web_tokens(tokens),
        "android/values/colors.xml": android_colors(tokens, "light"),
        "android/values-night/colors.xml": android_colors(tokens, "dark"),
        "preview.html": preview_html(tokens),
    }
    for name in ACTION_ICONS:
        files[f"rofi/actions/{name}.svg"] = action_icon(tokens, name)
    rsvg = shutil.which("rsvg-convert") is not None
    if not rsvg:
        print("aviso: rsvg-convert ausente; só o SVG dos papéis de parede foi gerado (PNG pendente).",
              file=sys.stderr)
    for variant in tokens["wallpaper"]["variants"]:
        name = variant["name"]
        width = variant["width"]
        height = variant["height"]
        svg = wallpaper_svg(tokens, width, height, paths)
        files[f"wallpapers/{name}.svg"] = svg
        if rsvg:
            files[f"wallpapers/{name}.png"] = rasterize(svg, width, height)
    return files


def render_mono(tokens: dict) -> dict[str, str | bytes]:
    """Variante preto e branco: mesmos caminhos, cores desaturadas pela luminância.

    O papel de parede fica fora da variante nesta fatia.
    """
    mono = mono_tokens(tokens)
    return {
        "sway/redemoinho-colors.conf": sway_colors(mono),
        "waybar/style.css": waybar_style(mono),
        "rofi/redemoinho.rasi": rofi_theme(mono),
        "ghostty/redemoinho": ghostty_theme(mono),
        "gtk-3.0/gtk.css": gtk_css(mono, "dark", 3),
        "gtk-3.0/gtk-light.css": gtk_css(mono, "light", 3),
        "gtk-4.0/gtk.css": gtk_css(mono, "dark", 4),
        "gtk-4.0/gtk-light.css": gtk_css(mono, "light", 4),
        "kde/Redemoinho.colors": kde_colors(mono, "dark"),
        "kde/RedemoinhoLight.colors": kde_colors(mono, "light"),
        "firefox/userChrome.css": firefox_user_chrome(mono),
        "firefox/userContent.css": firefox_user_content(mono),
        "firefox/user.js": firefox_user_js(mono),
        "yazi/theme.toml": yazi_theme(mono),
    }


def build(out: pathlib.Path = DEFAULT_OUT, tokens_path: pathlib.Path = DEFAULT_TOKENS,
          source: pathlib.Path = DEFAULT_SOURCE) -> list[pathlib.Path]:
    tokens = load_tokens(tokens_path)
    written = write_files(out, render(tokens, source))
    written += write_files(out / "mono", render_mono(tokens))
    return written


def check(out: pathlib.Path = DEFAULT_OUT, tokens_path: pathlib.Path = DEFAULT_TOKENS,
          source: pathlib.Path = DEFAULT_SOURCE) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = pathlib.Path(tmp)
        files = build(tmpdir, tokens_path, source)
        problems: list[str] = []
        for path in files:
            rel = path.relative_to(tmpdir)
            target = out / rel
            if not target.exists():
                problems.append(f"falta: {rel}")
            elif target.read_bytes() != path.read_bytes():
                problems.append(f"difere: {rel}")
    if problems:
        print(f"dist desatualizado em {out}:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        print("rode: python3 brand/make_theme.py", file=sys.stderr)
        return 1
    print(f"{len(files)} arquivos conferem em {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT,
                        help="pasta de saída (padrão: brand/dist)")
    parser.add_argument("--check", action="store_true",
                        help="gera num diretório temporário e compara com a saída")
    parser.add_argument("--tokens", type=pathlib.Path, default=DEFAULT_TOKENS)
    parser.add_argument("--source", type=pathlib.Path, default=DEFAULT_SOURCE)
    args = parser.parse_args(argv)
    if args.check:
        return check(args.out, args.tokens, args.source)
    files = build(args.out, args.tokens, args.source)
    for path in files:
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
