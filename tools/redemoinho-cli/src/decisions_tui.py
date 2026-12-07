"""The `redemoinho decisions review` screen (Textual, in the person's terminal).

Same standard as `redemoinho backlog`: brand colors from `brand/tokens.json`, keyboard only,
`?`/footer hints, no window, and the files are read again when they change. The first level lists
the data files, Enter opens a file, Enter on a decision opens every field; `a` approves and `r`
rejects with a note. The review is appended to `docs/decisions/reviews.jsonl` by `decisions.py`,
never written into the canonical JSONL.

The app follows the files: once every couple of seconds it compares the data files and the review
ledger and reads again only when one of them changed. A decision edited after its review becomes
stale and is asked again.
"""
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.widgets import Input, Label, ListItem, ListView, Static

import decisions as core
import decisions_view as view
from i18n import t
from tui_common import CSS, FLOOR, POLL_SECONDS, Styles, brand_theme, palette, refill

POLL_SECONDS = 2.0


def _row(st, title, detail, color="text", detail_color="muted"):
    body = st.text((title + "\n", color, True), ("  " + detail, detail_color, False))
    return ListItem(Static(body))


def _empty(st, key):
    return ListItem(Static(st.text((t(key), "muted", False))), disabled=True)


def _text(st, pairs):
    """Every (label, value) pair as a label line and a value block; long values wrap."""
    out = Text()
    for label, value in pairs:
        out.append(st.text((label + "\n", "muted", True), (str(value) + "\n\n", "text", False)))
    return out


class NoteScreen(ModalScreen[str]):
    """The note that makes a rejection actionable; an empty note does nothing."""

    BINDINGS = [Binding("escape", "cancel", t("sessions.confirm.cancel"))]

    def __init__(self, decision, st):
        super().__init__()
        self.decision, self.st = decision, st

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(self.st.text((t("decisions.reject.title", id=self.decision.id) + "\n",
                                       "text", True), (self.decision.text, "muted", False)))
            yield Input(placeholder=t("decisions.reject.placeholder"), id="note",
                        max_length=core.NOTE_MAX)
            yield Label(self.st.text((t("decisions.reject.hint"), "muted", False)))

    def on_mount(self):
        self.query_one("#note", Input).focus()

    def on_input_submitted(self, event):
        note = event.value.strip()
        if note:
            self.dismiss(note)
            return
        self.notify(t("decisions.reject.empty"), severity="error")

    def action_cancel(self):
        self.dismiss("")


class DecisionScreen(Screen):
    """Every field of one decision, in the file's words, with the review state and the note."""

    BINDINGS = [Binding("a", "approve", t("decisions.footer.approve")),
                Binding("r", "reject", t("decisions.footer.reject")),
                Binding("escape,q", "back", t("sessions.footer.back"))]

    def __init__(self, decision_id):
        super().__init__()
        self.decision_id = decision_id

    def compose(self) -> ComposeResult:
        yield Static(id="head")
        yield VerticalScroll(Static(id="decision-text"))
        yield Static(self.app.st.text((t("decisions.detail.hint"), "muted", False)), id="hint")

    def on_mount(self):
        self.fill()

    def on_data(self):
        self.fill()

    def _current(self):
        return next((d for d in self.app.decisions if d.id == self.decision_id), None)

    def fill(self):
        decision = self._current()
        if decision is None:
            self.app.pop_screen()
            return
        st, color = self.app.st, view.verdict_color(decision.verdict)
        self.query_one("#head", Static).update(st.text(
            (f"{decision.id} · {view.verdict_word(decision.verdict)}\n", color, True),
            (f"{view.kind_word(decision.kind)} · {decision.topic} · {decision.source_label}",
             "muted", False)))
        self.query_one("#decision-text", Static).update(_text(st, view.detail_pairs(decision)))

    def action_approve(self):
        decision = self._current()
        if decision is not None:
            self.app.approve(decision)

    def action_reject(self):
        decision = self._current()
        if decision is not None:
            self.app.ask_reject(decision)

    def action_back(self):
        if len(self.app.screen_stack) <= FLOOR:
            self.app.exit()
        else:
            self.app.pop_screen()


class DecisionsScreen(Screen):
    """The decisions of one data file, in canonical order, with the current filter."""

    BINDINGS = [Binding("a", "approve", t("decisions.footer.approve")),
                Binding("r", "reject", t("decisions.footer.reject")),
                Binding("f", "filter", t("decisions.footer.filter")),
                Binding("escape,q", "back", t("sessions.footer.back"))]

    def __init__(self, file_name):
        super().__init__()
        self.file_name = file_name
        self.entries = []

    def compose(self) -> ComposeResult:
        yield Static(id="head")
        yield ListView(id="decisions")
        yield Static(self.app.st.text((t("decisions.list.hint"), "muted", False)), id="hint")

    def on_mount(self):
        self.fill()
        self.query_one("#decisions", ListView).focus()

    def on_screen_resume(self):
        self.fill()

    def on_data(self):
        self.fill()

    def fill(self):
        st, app = self.app.st, self.app
        entire = [d for d in app.decisions if d.file == self.file_name]
        self.entries = [d for d in entire if core.matches(d, app.filter_name)]
        self.query_one("#head", Static).update(st.text(
            (self.file_name + "\n", "accent", True),
            (view.counts_line(core.counts(entire)), "muted", False),
            (" · " + t("decisions.filter.label", name=view.filter_word(app.filter_name)), "muted",
             False)))
        rows = []
        for decision in self.entries:
            title, detail = view.decision_line(decision)
            rows.append(_row(st, title, detail, view.verdict_color(decision.verdict)))
        empty = ("decisions.empty.pending" if app.filter_name == "pending"
                 else "decisions.empty.filter")
        refill(self.query_one("#decisions", ListView), rows, _empty(st, empty))
        if self.is_current:
            self.query_one("#decisions", ListView).focus()

    def _selected(self):
        box = self.query_one("#decisions", ListView)
        if box.index is not None and 0 <= box.index < len(self.entries):
            return self.entries[box.index]
        return None

    def action_approve(self):
        decision = self._selected()
        if decision is not None:
            self.app.approve(decision)

    def action_reject(self):
        decision = self._selected()
        if decision is not None:
            self.app.ask_reject(decision)

    def action_filter(self):
        self.app.cycle_filter()
        self.fill()

    def action_back(self):
        if len(self.app.screen_stack) <= FLOOR:
            self.app.exit()
        else:
            self.app.pop_screen()

    def after_review(self, decision_id):
        """Keep the cursor moving: under `all`, step to the next row; other filters refill it."""
        if self.app.filter_name == "pending":
            return
        index = next((i for i, d in enumerate(self.entries) if d.id == decision_id), None)
        box = self.query_one("#decisions", ListView)
        if index is not None and index + 1 < len(self.entries):
            box.index = index + 1

    def on_list_view_selected(self, event):
        decision = self._selected()
        if decision is not None:
            self.app.push_screen(DecisionScreen(decision.id))


class DocumentsScreen(Screen):
    """The first level: one row per data file, with its review counts."""

    BINDINGS = [Binding("f", "filter", t("decisions.footer.filter")),
                Binding("escape,q", "back", t("sessions.footer.back"))]

    def __init__(self):
        super().__init__()
        self.entries = []

    def compose(self) -> ComposeResult:
        yield Static(id="head")
        yield ListView(id="documents")
        yield Static(self.app.st.text((t("decisions.documents.hint"), "muted", False)), id="hint")

    def on_mount(self):
        self.fill()
        self.query_one("#documents", ListView).focus()

    def on_screen_resume(self):
        self.fill()

    def on_data(self):
        self.fill()

    def fill(self):
        st, app = self.app.st, self.app
        self.entries = app.visible_documents()
        self.query_one("#head", Static).update(st.text(
            (t("decisions.title") + "\n", "accent", True),
            (view.counts_line(core.counts(app.decisions)), "muted", False),
            (" · " + t("decisions.filter.label", name=view.filter_word(app.filter_name)), "muted",
             False)))
        rows = []
        for file_name, group in self.entries:
            color = ("bad" if any(d.verdict == core.REJECTED for d in group) else
                     "warn" if any(d.verdict == core.STALE for d in group) else
                     "text" if any(d.verdict == core.PENDING for d in group) else "ok")
            rows.append(_row(st, file_name, view.document_line(group), color))
        refill(self.query_one("#documents", ListView), rows,
               _empty(st, "decisions.documents.nothing"))
        if self.is_current:
            self.query_one("#documents", ListView).focus()

    def action_filter(self):
        self.app.cycle_filter()
        self.fill()

    def action_back(self):
        if len(self.app.screen_stack) <= FLOOR:
            self.app.exit()
        else:
            self.app.pop_screen()

    def on_list_view_selected(self, event):
        index = event.list_view.index
        if index is not None and index < len(self.entries):
            self.app.push_screen(DecisionsScreen(self.entries[index][0]))


class DecisionsApp(App):
    TITLE = "redemoinho decisions"
    CSS = CSS + """
    #decision-text { padding: 1 2; }
    """

    def __init__(self, data_dir=None, reviews_path=None, filter_name="pending", topic=None,
                 file_name=None, start_file=None, colors=None):
        super().__init__()
        self.data_dir = data_dir
        self.reviews_path = reviews_path
        self.filter_name = filter_name if filter_name in core.FILTERS else "pending"
        self.topic = topic
        self.file_name = file_name
        self.start_file = start_file
        colors = palette() if colors is None else colors
        self.st = Styles(colors)
        theme = brand_theme(colors)
        if theme:
            self.register_theme(theme)
            self.theme = "redemoinho"
        self.decisions = []
        self.marks = ()
        self.busy = False
        self.reload()

    def reload(self):
        found = core.load_decisions(self.data_dir)
        reviews = core.load_reviews(self.reviews_path)
        for decision in found:
            decision.review = reviews.get(decision.id)
        if self.topic:
            found = [decision for decision in found if decision.topic == self.topic]
        if self.file_name:
            found = [decision for decision in found if core.file_matches(decision, self.file_name)]
        self.decisions = found
        self.marks = self.fingerprint()

    def fingerprint(self):
        paths = core.data_files(self.data_dir)
        if self.reviews_path:
            paths = [*paths, self.reviews_path]
        return core.fingerprint_of_files(paths)

    def on_mount(self):
        if self.start_file:
            self.push_screen(DecisionsScreen(self.start_file))
        else:
            self.push_screen(DocumentsScreen())
        self.set_interval(POLL_SECONDS, self.poll)

    def poll(self):
        if (not self.busy and not isinstance(self.screen, ModalScreen)
                and self.fingerprint() != self.marks):
            self.sync()

    def sync(self):
        try:
            self.reload()
        except core.ReviewError as refused:
            self.marks = self.fingerprint()
            self.notify(t(refused.key, **refused.values), severity="error", timeout=20)
            return
        for screen in list(self.screen_stack):
            if hasattr(screen, "on_data"):
                screen.on_data()

    def visible_documents(self):
        return core.groups(self.decisions)

    def cycle_filter(self):
        index = core.FILTERS.index(self.filter_name)
        self.filter_name = core.FILTERS[(index + 1) % len(core.FILTERS)]

    def _after_review(self, decision_id):
        for screen in list(self.screen_stack):
            if hasattr(screen, "after_review"):
                screen.after_review(decision_id)

    def approve(self, decision):
        self._record(decision, core.APPROVED, "")

    def ask_reject(self, decision):
        self.busy = True

        def done(note):
            self.busy = False
            if note:
                self._record(decision, core.REJECTED, note)

        self.push_screen(NoteScreen(decision, self.st), done)

    def _record(self, decision, verdict, note):
        try:
            review = core.record_review(self.reviews_path, decision, verdict, note)
        except core.ReviewError as refused:
            self.notify(t(refused.key, **refused.values), severity="error")
            return
        decision_id = decision.id
        decision.review = review
        saved = ("decisions.review.rejected_now" if verdict == core.REJECTED
                 else "decisions.review.approved_now")
        self.notify(t(saved, id=decision_id))
        self.sync()
        self._after_review(decision_id)


def run(data_dir=None, reviews_path=None, filter_name="pending", topic=None, file_name=None,
        start_file=None):
    DecisionsApp(data_dir=data_dir, reviews_path=reviews_path, filter_name=filter_name,
                 topic=topic, file_name=file_name, start_file=start_file).run()
    return 0
