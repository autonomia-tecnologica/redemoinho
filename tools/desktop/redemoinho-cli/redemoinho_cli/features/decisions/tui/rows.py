"""How one row of the decision review is drawn: a plain row, or a decision under its chain."""
from textual.widgets import ListItem, Static

from redemoinho_cli.features.decisions import layers
from redemoinho_cli.features.decisions import view
from redemoinho_cli.base.i18n import t


def row(st, title, detail, color="text", detail_color="muted", bold=True):
    """The indent becomes padding, so a long line wraps under its own start, not at column zero."""
    indent = len(title) - len(title.lstrip(" "))
    body = st.text((title[indent:] + "\n", color, bold),
                   ("  " + detail[indent:], detail_color, False))
    static = Static(body)
    static.styles.padding = (0, 0, 0, indent)
    return ListItem(static)


def indented(body, indent):
    static = Static(body)
    static.styles.padding = (0, 0, 0, indent)
    return static


def chain_row(st, decision, decisions):
    """One decision under every line it comes from, each in the color of its own review state."""
    return ListItem(*[indented(body, indent)
                      for body, indent in chain_lines(st, decision, decisions)])


def chain_lines(st, decision, decisions):
    """The text and indent of each line of a chain row."""
    above = layers.context(decision, decisions)
    lines = [(st.text((view.chain_line(node), view.verdict_color(node.verdict), False)), 2 * depth)
             for depth, node in enumerate(above)]
    parts = [(view.chain_line(decision, current=True), view.verdict_color(decision.verdict),
              view.verdict_bold(decision.verdict)),
             ("  " + decision.id, "muted", False)]
    note = view.rejection_note(decision)
    if note:
        parts.append(("\n" + t("decisions.review.note", note=note), "error", False))
    lines.append((st.text(*parts), 2 * len(above)))
    return lines


def empty(st, key):
    return ListItem(Static(st.text((t(key), "muted", False))), disabled=True)
