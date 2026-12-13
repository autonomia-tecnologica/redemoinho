"""The one TUI standard of the CLI: brand colors, styles, list refill, tab navigation and CSS.

`tui/app.py` (with the session screens of `tui/screens.py`) and `features/decisions/tui/app.py` draw with
this module and `brand_palette`, so every screen has the same look, the same keys and the same
color rule. Textual (and Rich, which comes with it) is optional: this module imports it only inside
functions, and `TAB_BINDINGS` is built on first access.
"""
import json
from pathlib import Path

from redemoinho_cli.base import colors as cli_colors
from redemoinho_cli.base.i18n import t

TOKENS = Path(__file__).resolve().parents[5] / "brand" / "tokens.json"
GAP = "  "
POLL_SECONDS = 1.0
FLOOR = 2          # the default screen and the first screen of the app: Esc there leaves the app


def palette(path=TOKENS):
    """The dark theme block of the brand tokens, or {} when the file is missing."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))["theme"]["dark"]
    except (OSError, ValueError, KeyError):
        return {}


# Styles of the CLI scheme (`redemoinho_cli/base/colors.py`, the one owner of color) that a screen
# may take on top of the token surfaces: the brand accent, text and the states with their universal
# meaning (green ok, orange warning, red error). The screens are dark only, so the dark palette.
CLI_STYLES = ("brand", "text", "muted", "ok", "warn", "error")


def brand_palette(path=TOKENS):
    """The token surfaces with the CLI scheme on top for text and states.

    A screen drawn with it prints the same brand, green, orange and red as the command line. `bad`
    stays as the alias of `error` that the older screens use."""
    colors = dict(palette(path))
    scheme = cli_colors.PALETTES["dark"]
    colors.update({name: scheme[name] for name in CLI_STYLES})
    colors["bad"] = scheme["error"]
    return colors


def brand_theme(colors):
    if not colors or "primary" not in colors:
        return None
    from textual.theme import Theme
    return Theme(name="redemoinho", dark=True, primary=colors["primary"], accent=colors["accent"],
                 foreground=colors["text"], background=colors["bg"], surface=colors["surface"],
                 panel=colors["hover"], warning=colors["warn"], error=colors["bad"],
                 success=colors["ok"], secondary=colors["muted"],
                 variables={"border": colors["line"], "footer-key-foreground": colors["accent"]})


class Styles:
    """Rich styles from the tokens; plain when no tokens (the text is never markup)."""

    def __init__(self, colors):
        self.c = colors

    def _style(self, name, bold=False):
        color = self.c.get(name, "")
        return " ".join(part for part in ("bold" if bold else "", color) if part) or None

    def text(self, *parts):
        from rich.text import Text
        out = Text()
        for content, name, bold in parts:
            out.append(content, style=self._style(name, bold) if name or bold else None)
        return out


def refill(box, items, empty=None):
    """The one way to (re)fill a ListView of any screen, keeping the selection. Textual leaves the new
    items without the highlight when the index does not change (always so with a single item), so the
    index is released and set again, once the items are mounted, when the highlight is missing. `empty` is the placeholder item shown
    (and not selectable) when there are no `items`."""
    index = box.index
    box.clear()
    if not items:
        if empty is not None:
            box.append(empty)
        box.index = None
        return
    for item in items:
        box.append(item)
    target = min(index or 0, len(items) - 1)
    box.index = target          # at once, so a key pressed right now already acts on the right row

    def highlight():
        rows = box.children
        current = box.index      # whoever moved the selection meanwhile (`focus_item`) wins over `target`
        if current is not None and current < len(rows) and not rows[current].has_class("-highlight"):
            box.index = None
            box.index = current
    box.call_after_refresh(highlight)


# The one way to move between the tabs of any screen: Tab or right goes forward, Shift+Tab or left goes back.
def __getattr__(name):
    """`TAB_BINDINGS`, created once when a screen module first asks for it (it needs Textual)."""
    if name != "TAB_BINDINGS":
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    from textual.binding import Binding
    bindings = [Binding("tab,right", "tab(1)", t("sessions.footer.tab"), priority=True, show=False),
                Binding("shift+tab,left", "tab(-1)", t("sessions.footer.tab"), priority=True, show=False)]
    globals()[name] = bindings
    return bindings


class TabNavigation:
    """Mixin for a Screen with one TabbedContent: `action_tab` is the single tab navigation. The screen
    lists `*TAB_BINDINGS` in its BINDINGS and defines `focus_tab` (what takes the focus on the new tab)."""

    def action_tab(self, step):
        from textual.widgets import TabbedContent, TabPane
        tabs = self.query_one(TabbedContent)
        ids = [pane.id for pane in tabs.query(TabPane)]
        tabs.active = ids[(ids.index(tabs.active) + step) % len(ids)]
        self.call_after_refresh(self.focus_tab)


CSS = """
    Screen { background: $background; color: $foreground; }
    #head { padding: 1 2; height: auto; }
    #hint { dock: bottom; padding: 0 2; height: 1; }
    ListView { background: $background; height: 1fr; }
    ListView:focus { background-tint: $background 0%; }
    TabbedContent { height: 1fr; }
    TabPane { height: 1fr; padding: 0; }
    ListItem { padding: 1 2; background: $background; }
    ListView > ListItem.-highlight { background: $panel; }
    ListView:focus > ListItem.-highlight { background: $panel; }
    #summary-text { padding: 1 2; }
    ModalScreen { align: center middle; }
    #dialog { width: 80%; height: auto; max-height: 90%; padding: 1 2; background: $surface;
              border: round $border; }
    #dialog > * { margin-bottom: 1; height: auto; }
    #command { padding: 1; background: $background; }
    #rel { padding: 0 1; }
    #danger { width: 80%; height: auto; max-height: 90%; padding: 1 2; background: $error;
              color: $background; border: heavy $background; }
    #danger > * { margin-bottom: 1; height: auto; }
    #danger-command { padding: 1; text-style: bold; }
    OptionList { height: auto; max-height: 12; background: $background; }
    """
