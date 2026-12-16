"""How the session screen draws what `tui/text.py` says (layout.py): blocks, the one-line row and their CSS.

`draw` turns sections into one renderable: the title in bold, the body under it with an indent that the
wrapped lines keep, and a blank line between sections. `QueueRow` is one line that fits its own width, so a
long question is cut with an ellipsis and never runs into the next row. The colors come from the brand
theme; a state always has a word too.
"""
from rich.console import Group
from rich.padding import Padding
from rich.table import Table
from textual.widget import Widget
from textual.widgets import ListItem, Static

from redemoinho_cli.features.backlog.tui import text

WIDE = 140           # cells: from here on the queue list and the entry sit side by side
TEXT_WIDTH = 120     # cells: a wider text is hard to read

CSS = f"""
    DetailScreen #head {{ padding: 0 2; }}
    DetailScreen #hint {{ padding: 0 2; }}
    #summary-text {{ padding: 1 2; max-width: {TEXT_WIDTH}; }}
    #queue-box {{ height: 1fr; layout: vertical; }}
    #queue-list {{ height: auto; max-height: 40%; }}
    #queue-detail {{ height: 1fr; border-top: solid $border; }}
    #queue-detail-text {{ padding: 0 2; height: auto; max-width: {TEXT_WIDTH}; }}
    DetailScreen.-wide #queue-box {{ layout: horizontal; }}
    DetailScreen.-wide #queue-list {{ width: 45%; height: 1fr; max-height: 100%; }}
    DetailScreen.-wide #queue-detail {{ width: 55%; border-top: none; border-left: solid $border; }}
    #queue-list > .queue-row {{ padding: 0 2; height: 1; }}
    #queue-list > .queue-group {{ padding: 1 2 0 2; height: 2; }}
    #queue-list > .queue-group.-first {{ padding: 0 2; height: 1; }}
    #done-list {{ padding: 1 0 0 0; }}
    #done-list > ListItem {{ padding: 0 2 1 0; }}
    QueueRow {{ height: 1; width: 1fr; }}
    #answer {{ width: 94%; max-width: {TEXT_WIDTH}; height: auto; max-height: 100%; padding: 0 1; background: $surface;
               border: round $border; }}
    #answer-text {{ height: auto; scrollbar-gutter: stable; }}
    #answer-text > Static {{ height: auto; padding: 0 1; }}
    #options {{ border: none; border-top: solid $border; padding: 0; background: $surface; max-height: 25vh; }}
    #answer Input {{ border: none; height: 1; padding: 0 1; margin: 1 0 0 0; }}
    #rel, #answer-hint {{ height: auto; padding: 0 1; }}
    #diff-log {{ height: 1fr; padding: 0 2; background: $background; }}
    """


def draw(st, sections):
    """One renderable with every section: title, indented body, a blank line in between."""
    blocks = []
    for number, section in enumerate(sections):
        if section.title:
            blocks.append(Padding(st.text(*section.title), (1 if number else 0, 0, 0, 0)))
        if section.rows:
            grid = Table.grid(padding=(0, 2), expand=True)
            labelled = any(label for label, _ in section.rows)
            if labelled:
                grid.add_column(no_wrap=True)
            grid.add_column(ratio=1, overflow="fold")
            for label, parts in section.rows:
                body = st.text(*parts)
                grid.add_row(*([st.text((label, "muted", False)), body] if labelled else [body]))
            blocks.append(Padding(grid, (0, 0, 0, 2)))
    return Group(*blocks)


class QueueRow(Widget):
    """One entry of the queue list, drawn for the width it has."""

    def __init__(self, entry, state, st, now=False):
        super().__init__()
        self.entry, self.state, self.st, self.now = entry, state, st, now

    def render(self):
        return self.st.text(*text.row_parts(self.entry, self.state, self.size.width, self.now))


def row_item(entry, state, st, now=False):
    return ListItem(QueueRow(entry, state, st, now), classes="queue-row")


def group_item(st, title, first=False):
    """A group title in the list: disabled, so the cursor skips it."""
    return ListItem(Static(st.text((title, "accent", True))), disabled=True,
                    classes="queue-group" + (" -first" if first else ""))
