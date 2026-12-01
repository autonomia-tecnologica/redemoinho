"""Orquestração: monta os arquivos de cada plataforma, escreve e confere.

O núcleo e os geradores não se conhecem fora daqui. Este módulo é o único que
junta todos os módulos de plataforma numa rodada.
"""
from __future__ import annotations

import pathlib
import shutil
import sys
import tempfile

from .android import android_colors, luna_java
from .claude import claude_theme
from .core import (
    DEFAULT_OUT,
    DEFAULT_SOURCE,
    DEFAULT_TOKENS,
    load_tokens,
    mono_tokens,
    rasterize,
    spiral_paths,
    write_files,
)
from .dunst import dunst_theme
from .firefox import firefox_user_chrome, firefox_user_content, firefox_user_js
from .ghostty import ghostty_theme
from .gtk import gtk_css, gtk_settings
from .herdr import herdr_theme
from .kde import kde_colors
from .nwg_menu import nwg_menu_style
from .opencode import opencode_theme
from .preview import preview_html
from .qt import qt6ct_colors, qt6ct_config
from .rofi import rofi_theme
from .sway import sway_bar_snippet, sway_colors
from .vlc import vlc_config
from .wallpaper import wallpaper_svg
from .waybar import waybar_style
from .web import web_tokens
from .wofi import wofi_style
from .yazi import yazi_theme


def render(tokens: dict, source: pathlib.Path) -> dict[str, str | bytes]:
    paths = spiral_paths(source)
    files: dict[str, str | bytes] = {
        "sway/redemoinho-colors.conf": sway_colors(tokens),
        "sway/redemoinho-bar-colors.snippet": sway_bar_snippet(tokens),
        "waybar/style.css": waybar_style(tokens),
        "ghostty/redemoinho": ghostty_theme(tokens),
        "gtk-3.0/gtk.css": gtk_css(tokens, 3),
        "gtk-3.0/settings.ini": gtk_settings(tokens, 3),
        "gtk-4.0/gtk.css": gtk_css(tokens, 4),
        "gtk-4.0/settings.ini": gtk_settings(tokens, 4),
        "kde/Redemoinho.colors": kde_colors(tokens),
        "qt6ct/redemoinho.conf": qt6ct_colors(tokens),
        "qt6ct/qt6ct.conf": qt6ct_config(tokens),
        "vlc/redemoinho.conf": vlc_config(tokens),
        "firefox/userChrome.css": firefox_user_chrome(tokens),
        "firefox/userContent.css": firefox_user_content(tokens),
        "firefox/user.js": firefox_user_js(tokens),
        "rofi/redemoinho.rasi": rofi_theme(tokens),
        "nwg-menu/menu-start.css": nwg_menu_style(tokens),
        "wofi/style.css": wofi_style(tokens),
        "yazi/theme.toml": yazi_theme(tokens),
        "dunst/dunstrc": dunst_theme(tokens),
        "herdr/redemoinho.toml": herdr_theme(tokens),
        "opencode/redemoinho.json": opencode_theme(tokens),
        "claude/redemoinho.json": claude_theme(tokens),
        "web/tokens.css": web_tokens(tokens),
        "android/values/colors.xml": android_colors(tokens),
        "android/Luna.java": luna_java(tokens),
        "preview.html": preview_html(tokens),
    }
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
        "nwg-menu/menu-start.css": nwg_menu_style(mono),
        "ghostty/redemoinho": ghostty_theme(mono),
        "gtk-3.0/gtk.css": gtk_css(mono, 3),
        "gtk-4.0/gtk.css": gtk_css(mono, 4),
        "kde/Redemoinho.colors": kde_colors(mono),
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
