"""The `redemoinho decisions review` screen (Textual, in the person's terminal).

Same standard as `redemoinho backlog`: surfaces from `brand/tokens.json` and the text and state
colors of the CLI scheme (`tui_common.brand_palette`), keyboard only,
`?`/footer hints, no window, and the files are read again when they change. The first level lists
the data files, Enter opens a file, Enter on a decision opens every field; `a` approves and `r`
rejects with a note. Inside the detail, left and right walk the same file's queue, so the review
runs as a list without going back; another file is another queue. The list draws the parent tree
with the pending count of each subtree, and the detail shows the path and the children. The review
is appended to `docs/decisions/reviews.jsonl` by `decisions.py`, never written into the canonical
JSONL.

The app follows the files: once every couple of seconds it compares the data files and the review
ledger and reads again only when one of them changed. A decision edited after its review becomes
stale and is asked again.
"""
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen, Screen
from textual.widgets import Input, Label, ListItem, ListView, Static, TextArea

import decisions as core
import decisions_edit as edit
import decisions_view as view
from i18n import t
from tui_common import CSS, FLOOR, POLL_SECONDS, Styles, brand_palette, brand_theme, refill

POLL_SECONDS = 2.0


def _row(st, title, detail, color="text", detail_color="muted", bold=True):
    body = st.text((title + "\n", color, bold), ("  " + detail, detail_color, False))
    return ListItem(Static(body))


def _empty(st, key):
    return ListItem(Static(st.text((t(key), "muted", False))), disabled=True)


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


class FieldScreen(ModalScreen[str]):
    """One field being edited; long text uses a TextArea, the rest an Input."""

    BINDINGS = [Binding("escape", "cancel", t("sessions.confirm.cancel")),
                Binding("ctrl+s", "save", t("decisions.edit.save"))]

    def __init__(self, label, value, st, long=False):
        super().__init__()
        self.label = label
        self.value = "" if value is None else str(value)
        self.st = st
        self.long = long

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(self.st.text((self.label + "\n", "text", True),
                                      (self.value, "muted", False)))
            if self.long:
                yield TextArea(self.value, id="value")
            else:
                yield Input(self.value, id="value")
            hint = "decisions.edit.hint.text" if self.long else "decisions.edit.hint.input"
            yield Label(self.st.text((t(hint), "muted", False)))

    def on_mount(self):
        self.query_one("#value").focus()

    def on_input_submitted(self, event):
        self.dismiss(event.value)

    def action_save(self):
        widget = self.query_one("#value")
        self.dismiss(widget.text if isinstance(widget, TextArea) else widget.value)

    def action_cancel(self):
        self.dismiss(None)


class DecisionScreen(Screen):
    """Every field of one decision, selectable and editable, with the review state.

    Up and down select a field; Enter edits it and the canonical JSONL is written only when the
    whole state still validates. Left and right walk the file grouped by topic, without going back
    to the list.
    """

    BINDINGS = [Binding("a", "approve", t("decisions.footer.approve")),
                Binding("r", "reject", t("decisions.footer.reject")),
                Binding("e", "edit", t("decisions.footer.edit")),
                Binding("left", "previous", t("decisions.footer.previous"), priority=True),
                Binding("right", "next", t("decisions.footer.next"), priority=True),
                Binding("escape,q", "back", t("sessions.footer.back"))]

    def __init__(self, decision_id):
        super().__init__()
        self.decision_id = decision_id
        self.fields = []
        self.editing_field = None
        self.offsets = {}
        self.shown_id = None

    def compose(self) -> ComposeResult:
        yield Static(id="head")
        yield ListView(id="fields")
        yield Static(self.app.st.text((t("decisions.detail.hint"), "muted", False)), id="hint")

    def on_mount(self):
        self.fill()
        self.query_one("#fields", ListView).focus()

    def on_data(self):
        self.fill()

    def _current(self):
        return next((d for d in self.app.decisions if d.id == self.decision_id), None)

    def _box(self):
        return self.query_one("#fields", ListView)

    def selected_field(self):
        box = self._box()
        if box.index is not None and 0 <= box.index < len(self.fields):
            return self.fields[box.index][0]
        return None

    def _remember(self):
        """Save the scroll of the item on screen before it leaves the view."""
        if self.shown_id is not None:
            self.offsets[self.shown_id] = self._box().scroll_y

    def fill(self):
        decision = self._current()
        if decision is None:
            self.app.pop_screen()
            return
        box = self._box()
        changed = self.shown_id != decision.id
        if self.shown_id == decision.id:
            self.offsets[decision.id] = box.scroll_y
        offset = self.offsets.get(decision.id, 0) if not changed else 0
        self.shown_id = decision.id
        st, color = self.app.st, view.verdict_color(decision.verdict)
        same_file = [d for d in self.app.decisions if d.file == decision.file]
        by_id, children = core.tree_maps(same_file)
        parts = [
            (f"{decision.id} · {view.state_word(decision)}\n", color, True),
            (f"{view.kind_word(decision.kind)} · {decision.topic} · {decision.source_label}",
             "muted", False),
        ]
        order = [item for item, _depth, _shown in core.grouped_rows(same_file, "all")]
        group = [item for item in order if item.topic == decision.topic]
        position = (t("decisions.field.position", index=group.index(decision) + 1,
                      total=len(group))
                    + " · "
                    + t("decisions.header.percent",
                        percent=view.percentage(core.counts(same_file))))
        path = " › ".join(node.id for node in core.ancestors(decision, by_id))
        if path:
            parts.append(("\n" + t("decisions.field.path", path=path) + " · " + position,
                          "muted", False))
        else:
            parts.append(("\n" + position, "muted", False))
        self.query_one("#head", Static).update(st.text(*parts))
        self.fields = edit.rows(decision, children)
        rows = [_row(st, label, "  " + value, "text" if editable else "muted")
                for _name, label, value, editable in self.fields]
        refill(box, rows)
        if changed:
            box.index = next((index for index, item in enumerate(self.fields)
                              if item[0] == "text"), 0)
        self.call_after_refresh(lambda: box.scroll_to(y=offset, animate=False))

    def on_list_view_selected(self, event):
        self.action_edit()

    def action_edit(self):
        decision = self._current()
        name = self.selected_field()
        if decision is None or name is None:
            return
        row = next((item for item in self.fields if item[0] == name), None)
        if row is None or not row[3]:
            self.notify(t("decisions.edit.read_only", field=row[1] if row else name))
            return
        value = getattr(decision, name)
        self.editing_field = name
        self.app.push_screen(
            FieldScreen(row[1], "" if value is None else str(value), self.app.st,
                        long=name in edit.LONG),
            self._apply)

    def _apply(self, value):
        if value is None:
            return
        decision = self._current()
        if decision is not None and self.editing_field is not None:
            self.app.edit_field(decision, self.editing_field, value)

    def action_approve(self):
        decision = self._current()
        if decision is not None:
            self.app.approve(decision)

    def action_reject(self):
        decision = self._current()
        if decision is not None:
            self.app.ask_reject(decision)

    def _neighbors(self):
        """The previous and next decisions in the file's topic-grouped order.

        All decisions of one topic stay together, so reviewing a node never removes it from the
        walk and left always returns to the node just seen. It does not cross into another file.
        """
        current = self._current()
        if current is None:
            return None, None
        same_file = [d for d in self.app.decisions if d.file == current.file]
        order = [decision for decision, _depth, _shown in core.grouped_rows(same_file, "all")]
        index = order.index(current)
        return (order[index - 1] if index > 0 else None,
                order[index + 1] if index + 1 < len(order) else None)

    def _move(self, step):
        before, after = self._neighbors()
        target = after if step > 0 else before
        if target is None:
            return
        self._remember()
        self.decision_id = target.id
        self.fill()
        self.app.follow(target.id)

    def action_previous(self):
        self._move(-1)

    def action_next(self):
        self._move(1)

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
        self.focus_id = None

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
        focus_topic = next((d.topic for d in entire if d.id == self.focus_id), None)
        extra = {d.id for d in entire if focus_topic is not None and d.topic == focus_topic}
        tree = core.grouped_rows(entire, app.filter_name, extra_ids=extra)
        _, children = core.tree_maps(entire)
        pending = core.subtree_pending(entire)
        self.entries = [decision for decision, _depth, _shown in tree]
        self.query_one("#head", Static).update(st.text(
            (self.file_name + "\n", "accent", True),
            (view.document_line(entire), "muted", False),
            (" · " + t("decisions.filter.label", name=view.filter_word(app.filter_name)), "muted",
             False)))
        rows = []
        for decision, depth, shown in tree:
            title, detail = view.decision_line(
                decision, depth=depth, children=len(children.get(decision.id, [])),
                pending_below=pending.get(decision.id, 0), in_filter=shown)
            color = view.verdict_color(decision.verdict)
            rows.append(_row(st, title, "  " * depth + detail, color,
                             bold=view.verdict_bold(decision.verdict)))
        empty = ("decisions.empty.pending" if app.filter_name == "pending"
                 else "decisions.empty.filter")
        box = self.query_one("#decisions", ListView)
        refill(box, rows, _empty(st, empty))
        if self.focus_id is not None:
            index = next((i for i, d in enumerate(self.entries) if d.id == self.focus_id), None)
            if index is not None:
                box.index = index
        if self.is_current:
            box.focus()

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
        """With the detail on top, keep the list on the reviewed row so Esc returns to it. Reviewing
        from the list itself moves the cursor to the next row of the pending queue."""
        if isinstance(self.app.screen, DecisionScreen):
            self.focus_id = decision_id
            return
        if self.app.filter_name == "pending":
            self.focus_id = None
            self.fill()
            return
        self.focus_id = decision_id

    def follow(self, decision_id):
        """Keep the list cursor on the decision the detail screen is showing."""
        self.focus_id = decision_id
        index = next((i for i, d in enumerate(self.entries) if d.id == decision_id), None)
        if index is not None:
            self.query_one("#decisions", ListView).index = index

    def on_list_view_selected(self, event):
        decision = self._selected()
        if decision is not None:
            self.focus_id = decision.id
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
            (view.document_line(app.decisions), "muted", False),
            (" · " + t("decisions.filter.label", name=view.filter_word(app.filter_name)), "muted",
             False)))
        rows = []
        for file_name, group in self.entries:
            verdicts = {d.verdict for d in group}
            worst = next((v for v in (core.REJECTED, core.STALE, core.PENDING) if v in verdicts),
                         core.APPROVED)
            color = view.verdict_color(worst)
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
    #fields { padding: 1 0; }
    #dialog TextArea { height: 18; }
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
        colors = brand_palette() if colors is None else colors
        self.st = Styles(colors)
        theme = brand_theme(colors)
        if theme:
            self.register_theme(theme)
            self.theme = "redemoinho"
        self.decisions = []
        self.similar = {}
        self.marks = ()
        self.busy = False
        self.reload()

    def reload(self):
        found = core.load_decisions(self.data_dir)
        reviews = core.load_reviews(self.reviews_path)
        for decision in found:
            decision.review = reviews.get(decision.id)
        self.similar = core.similar_hints(found)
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

    def follow(self, decision_id):
        for screen in list(self.screen_stack):
            if hasattr(screen, "follow"):
                screen.follow(decision_id)

    def approve(self, decision):
        self._record(decision, core.APPROVED, "")

    def edit_field(self, decision, name, value):
        try:
            edit.apply_field(self.data_dir, decision, name, value)
        except core.ReviewError as error:
            self.notify(t(error.key, **error.values), severity="error")
            return
        self.notify(t("decisions.edit.saved", field=name))
        self.sync()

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
