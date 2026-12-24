"""The diff of a review in one continuous screen (tui/diff.py): every change, file after file.

It opens with the list of files in reading order; each file then has its own heading with how much was
added and removed. The sign stays at the start of each line, so nothing depends on the color. `n` and `p`
jump between files; Esc goes back to where the person was. The text comes from `diff.py`; nothing here
runs git or writes a file.
"""
from rich.cells import cell_len
from textual.app import ComposeResult
from textual.binding import Binding
from textual.screen import Screen
from textual.widgets import RichLog, Static

from redemoinho_cli.features.backlog import diff as reader
from redemoinho_cli.features.backlog.tui.layout import TEXT_WIDTH
from redemoinho_cli.base.i18n import t

SIGNS = {"+": "ok", "-": "bad"}


def _state(file):
    return t("sessions.diff.state." + file.state, old=file.old)


def _counts(added, removed):
    return f"+{added} −{removed}"


def _signed(sign, content):
    """[(hanging indent, parts)] of one changed value; a line break in it starts another line."""
    return [(2, [(f"{sign} {line}", SIGNS[sign], False)]) for line in content.split("\n")]


def _record_lines(records):
    """A JSONL file record by record: the id, each text that changed (old, then new) and the other fields
    in short lines; last, the records that only changed place."""
    out = []
    for record in records:
        if not record.fields and record.moved:
            continue
        state = record.state if record.fields else "same"
        out.append((0, [(record.id, "text", True), (" · " + t("sessions.diff.record." + state), "muted", False)]))
        short = []
        for name, old, new, prose in record.fields:
            if prose:
                out.append((0, [("  " + name, "muted", False)]))
                out += _signed("-", old) if old is not None else []
                out += _signed("+", new) if new is not None else []
            else:
                sign = "+" if old is None else "-" if new is None else "~"
                short.append((sign, f"{name}: " + " → ".join(v for v in (old, new) if v is not None)))
        for sign in "~-+":
            found = [content for mark, content in short if mark == sign]
            if found:
                out.append((2, [(f"{sign} " + " · ".join(found), "muted", False)]))
        out.append((0, []))
    moved = [record.id for record in records if record.moved]
    if moved:
        out.append((0, [(t("sessions.diff.record.moved", n=len(moved), ids=", ".join(moved)), "muted", False)]))
    return out


def _file_lines(file):
    out = [(0, [(note, "muted", False)]) for note in file.notes]
    records = reader.records(file)
    if records is not None:
        return out + _record_lines(records)
    for number, (start, body) in enumerate(file.hunks):
        if file.state in ("changed", "renamed"):
            out += [(0, [])] * bool(number) + [(0, [(t("sessions.diff.line", n=start), "muted", True)])]
        out += [(2, [(line[:1] + " " + line[1:], SIGNS.get(line[:1], "text"), False)]) for line in body]
    return out


def lines(diff, index=True):
    """The whole diff as `(hanging indent, parts)` lines, and the line where each file starts. `index` puts
    the list of files first; the entry of the queue leaves it out, as the files are right below."""
    out, starts = [(0, [(line, "warn", False)]) for line in diff.loose], []
    if not diff.files:
        return out or [(0, [(t("sessions.review.empty"), "muted", False)])], starts
    if index:
        out.append((0, [(t("sessions.diff.index"), "accent", True)]))
        for number, file in enumerate(diff.files, start=1):
            out.append((5, [(f"{number:>3}  ", "muted", False), (file.path, "text", False),
                            (f"  {_state(file)}  {_counts(file.added, file.removed)}", "muted", False)]))
    for number, file in enumerate(diff.files, start=1):
        out += [(0, []), (0, [])] if index or number > 1 else [(0, [])]
        starts.append(len(out))
        out.append((0, [(f"━━ {number}/{len(diff.files)}  {file.path}", "accent", True),
                        (f"  {_state(file)}  {_counts(file.added, file.removed)}", "muted", False)]))
        out.append((0, []))
        out += _file_lines(file)
    return out, starts


def wrapped(st, console, diff_lines, width):
    """Each line cut to `width`, as `(index of the line, text)`, with the continuation under the text and
    not under the sign."""
    for number, (indent, parts) in enumerate(diff_lines):
        line = st.text(*parts)
        if cell_len(line.plain) <= width:
            yield number, line
            continue
        for i, piece in enumerate(line.wrap(console, width - indent)):
            if i:
                piece.pad_left(indent)
            yield number, piece


class DiffScreen(Screen):
    BINDINGS = [Binding("n", "file(1)", t("sessions.diff.key.next")),
                Binding("p", "file(-1)", t("sessions.diff.key.previous")),
                Binding("escape,q", "app.pop_screen", t("sessions.footer.back"))]

    def __init__(self, title, raw, paths, st):
        super().__init__()
        self.question, self.st = title, st
        self.diff = reader.parse(raw, paths)
        self.lines, self.starts = lines(self.diff)
        self.rows = []           # the drawn row where each file starts, for the current width
        self.drawn = 0           # the width of the last drawing

    def compose(self) -> ComposeResult:
        files = self.diff.files
        count = t("sessions.diff.files." + ("one" if len(files) == 1 else "many"), n=len(files))
        total = _counts(sum(f.added for f in files), sum(f.removed for f in files))
        yield Static(self.st.text((t("sessions.diff.title") + " · ", "muted", False),
                                  (self.question, "accent", True), (f"\n{count}  {total}", "muted", False)),
                     id="head")
        yield RichLog(id="diff-log", min_width=0, auto_scroll=False)
        yield Static(self.st.text((t("sessions.diff.hint"), "muted", False)), id="hint")

    def on_mount(self):
        self.query_one("#diff-log").focus()
        self.call_after_refresh(self.redraw)

    def on_resize(self):
        self.call_after_refresh(self.redraw)

    def _wrapped(self, width):
        """Each line cut to `width`, with the continuation under the text and not under the sign."""
        yield from wrapped(self.st, self.app.console, self.lines, width)

    def redraw(self):
        """Writes every line for the width there is; a new width keeps the person on the same file."""
        log = self.query_one("#diff-log", RichLog)
        width = min(log.scrollable_content_region.width, TEXT_WIDTH)
        if width <= 0 or width == self.drawn:
            return
        here = self.current(log)
        self.drawn, first_row = width, {}
        log.clear()
        for row, (number, line) in enumerate(self._wrapped(width)):
            first_row.setdefault(number, row)
            log.write(line, width=width, scroll_end=False)
        self.rows = [first_row[start] for start in self.starts]
        if here >= 0:
            log.scroll_to(y=self.rows[here], animate=False)

    def current(self, log):
        """The index of the file at the top of the screen; -1 above the first one."""
        return sum(1 for row in self.rows if row <= log.scroll_offset.y) - 1

    def action_file(self, step):
        log = self.query_one("#diff-log", RichLog)
        target = self.current(log) + step
        if step < 0 and self.rows and target < 0:
            log.scroll_home(animate=False)
        elif 0 <= target < len(self.rows):
            log.scroll_to(y=self.rows[target], animate=False)
