"""ANSI colors and SGR helpers for the whole workspace.

This is the only module with raw color escape sequences. Panels, popups and icons import the
names from here (viewer re-exports the base ones), so a palette change is a change in one file.
"""

import os
import sys

R, B, DIM, REV = "\x1b[0m", "\x1b[1m", "\x1b[2m", "\x1b[7m"
GREEN, YELLOW, RED, BLUE, GRAY = "\x1b[32m", "\x1b[33m", "\x1b[31m", "\x1b[38;5;75m", "\x1b[38;5;244m"
ORANGE = "\x1b[38;5;208m"
CODE = "\x1b[38;5;215m"          # inline code in the help viewer: soft orange
GRAY_DARK = "\x1b[38;5;238m"     # git icons when the repo is clean
BG = "\x1b[48;5;237m"
MENU_BG = "\x1b[48;5;239m"

# top tab bar of each panel (panel_tabs)
TAB_ACTIVE = "\x1b[48;5;75;38;5;16;1m"
TAB_IDLE = "\x1b[48;5;238;38;5;250m"


def fg(n, dim=False):
    """Foreground from the 256-color palette; dim adds the SGR 2 attribute."""
    return f"\x1b[{'2;' if dim else ''}38;5;{n}m"


# --- Redemoinho theme -------------------------------------------------------------------------
# Styles are named by what they are for, never by color; `PALETTES` decides how each one looks.
# Brand colors come from brand/tokens.json (Luna). State colors keep the universal meaning
# (green ok, orange warning, red error) with the lightness tuned for contrast. Every color is at
# least 4.5:1 on its background (tests/tools/desktop/redemoinho-cli/test_theme.py checks it).

STYLES = (
    "brand",    # the product name and the accent of a screen
    "text",     # primary text, when it must stand out from the terminal default
    "heading",  # section titles
    "command",  # something the person can type: command names, flags, examples
    "link",     # URLs and paths
    "muted",    # secondary text: descriptions, hints, timestamps
    "ok", "warn", "error",
)

PALETTES = {
    # for a dark terminal background (default): navy-deep #061b31 .. black
    "dark": {
        "brand": "#8fd0f0",    # glow-300
        "text": "#e6f3fa",     # moon-200
        "heading": "#8fd0f0",
        "command": "#5fb6e0",  # glow-400
        "link": "#5fb6e0",
        "muted": "#93b3c7",    # steel-soft
        "ok": "#6fcf8a",
        "warn": "#ff9f43",
        "error": "#ff6b6b",
        "logo_edge": "#4a9ac8",  # blue-400
        "logo_core": "#e6f3fa",  # moon-200
    },
    # for a light background (white, moon-50)
    "light": {
        "brand": "#1d5f8a",    # blue-600
        "text": "#10304b",     # navy-700
        "heading": "#164b6e",  # blue-700
        "command": "#164b6e",
        "link": "#1d5f8a",
        "muted": "#45677e",    # steel-500
        "ok": "#1e7a3c",
        "warn": "#a3510a",
        "error": "#b42318",
        "logo_edge": "#164b6e",  # blue-700
        "logo_core": "#2a7fb0",  # blue-500
    },
}
BACKGROUNDS = {"dark": "#061b31", "light": "#ffffff"}


def hex_rgb(value):
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def theme_name(environ=None):
    """`dark` unless `REDEMOINHO_THEME` says so or `COLORFGBG` reports a light background."""
    env = os.environ if environ is None else environ
    forced = env.get("REDEMOINHO_THEME", "").strip().lower()
    if forced in PALETTES:
        return forced
    background = env.get("COLORFGBG", "").rsplit(";", 1)[-1]
    return "light" if background in ("7", "15") else "dark"


def color_depth(stream, environ=None):
    """0 (no color), 8 (256 colors) or 24 (truecolor). Honors NO_COLOR, TERM=dumb and non-ttys."""
    env = os.environ if environ is None else environ
    if env.get("NO_COLOR") or env.get("TERM", "") == "dumb":
        return 0
    forced = env.get("FORCE_COLOR") not in (None, "", "0")
    if not forced and not (hasattr(stream, "isatty") and stream.isatty()):
        return 0
    if env.get("COLORTERM", "").lower() in ("truecolor", "24bit"):
        return 24
    return 8


def _cube(level):
    return 0 if level < 48 else 1 if level < 115 else (level - 35) // 40


def rgb_fg(rgb, depth=24):
    """Foreground escape for an (r, g, b) tuple; 256-color approximation below truecolor."""
    r, g, b = rgb
    if depth >= 24:
        return f"\x1b[38;2;{r};{g};{b}m"
    return f"\x1b[38;5;{16 + 36 * _cube(r) + 6 * _cube(g) + _cube(b)}m"


class Theme:
    """Paints text by style name; with no color the text comes back unchanged."""

    def __init__(self, stream=None, environ=None):
        self.name = theme_name(environ)
        self.depth = color_depth(sys.stdout if stream is None else stream, environ)
        self.palette = PALETTES[self.name]

    def style(self, name):
        if not self.depth:
            return ""
        weight = B if name in ("brand", "heading", "text") else ""
        return weight + rgb_fg(hex_rgb(self.palette[name]), self.depth)

    def paint(self, name, text):
        code = self.style(name)
        return f"{code}{text}{R}" if code else text
