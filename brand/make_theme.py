#!/usr/bin/env python3
"""Gera os temas de plataforma da identidade Luna a partir de brand/tokens.json.

Saída padrão em brand/dist/ (fora do git): include do Sway, tema do Ghostty, GTK 3/4,
esquema KDE, Firefox, Rofi, Wofi, CSS do nwg-menu, tokens CSS, o artefato Android (colors.xml e Luna.java), temas do Herdr,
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
import pathlib
import sys

from theme.android import android_colors, luna_java
from theme.claude import claude_theme
from theme.core import (
    CANONICAL_NAMES,
    CANONICAL_ROLES,
    DEFAULT_OUT,
    DEFAULT_SOURCE,
    DEFAULT_TOKENS,
    GENERIC_FAMILIES,
    HEADER,
    HEX_COLOR,
    REQUIRED_SECTIONS,
    android_color,
    android_font,
    canonical,
    css_font_family,
    font_families,
    header,
    hex_rgb,
    kebab_case,
    load_tokens,
    mix_hex,
    mono_hex,
    mono_tokens,
    rasterize,
    relative_luminance,
    rgba_css,
    rgb_decimal,
    snake_case,
    spiral_paths,
    validate_tokens,
    write_files,
)
from theme.dunst import dunst_theme
from theme.firefox import firefox_user_chrome, firefox_user_content, firefox_user_js
from theme.generate import build, check, render, render_mono
from theme.ghostty import ghostty_theme
from theme.gtk import gtk_css, gtk_settings
from theme.herdr import HERDR_ROLES, herdr_palette, herdr_theme
from theme.kde import kde_colors, kde_section
from theme.nwg_menu import nwg_menu_style, split_font
from theme.opencode import (
    OPENCODE_HUE_ALIASES,
    OPENCODE_HUES,
    OPENCODE_RAMP,
    opencode_hue_anchors,
    opencode_hue_palette,
    opencode_theme,
    opencode_tokens,
)
from theme.preview import preview_html
from theme.rofi import rofi_theme
from theme.sway import sway_bar_snippet, sway_colors
from theme.vlc import VLC_SLIDER_STOPS, vlc_config, vlc_slider_colours
from theme.wallpaper import wallpaper_svg
from theme.waybar import waybar_style
from theme.web import web_tokens
from theme.wofi import wofi_style
from theme.yazi import toml_rule, toml_style, yazi_theme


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
