"""The `redemoinho backlog` screen (Textual, in the person's terminal): spaces, then a space, then a sessions.

Three levels, Enter goes down and Esc goes up:

1. Spaces: one row per own repo (`spaces.py`) that merits a look (`view.merits_attention`: an open
   task or a session not finished), with its open tasks, open sessions, failures and idle sessions. `a`
   shows every space too, and the head says how many are hidden. With one space that merits a look, or
   with `--repo`, the app starts one level below (Esc still goes up when there is more than one space).
2. A space's main menu: Sessions (session files, with what is left to decide and run, failures and how
   long each has been idle) and Tasks (BACKLOG.md items by priority and pillar, with type, size, who
   holds the item and what blocks it). Tab moves between the two lists. Enter on a session opens it;
   Enter on a task opens its fields. `x` on a session asks to discard it.
3. The session (summary and queue) and the task detail.

The app follows the files: once a second it compares each space's fingerprint (session folder and
BACKLOG.md) and reads again only what changed. A new failure is said in red and the screen stays where
it is. Discarding asks for the typed word in a red popup listing the files that go (the log and the
answers stay). `o` on a space calls the optional opener (an extension point: none is wired by default,
so the core depends on no session tool). Session screens live in `tui/screens.py`; words in i18n.
"""
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import Screen
from textual.widgets import Input, Label, ListItem, ListView, Static, TabbedContent, TabPane

from redemoinho_cli.features.backlog import view
from redemoinho_cli.features.backlog import model as sessions
from redemoinho_cli.features.backlog.tui import screens as session_ui
from redemoinho_cli.features.backlog.tui.diff import DiffScreen
from redemoinho_cli.base.i18n import t

POLL_SECONDS = 1.0


def _row(st, title, detail, color="text", detail_color="muted"):
    return ListItem(Static(st.text((title + "\n", color, True), ("  " + detail, detail_color, False))))


def _empty(st, key):
    return ListItem(Static(st.text((t(key), "muted", False))), disabled=True)


def _section(st, title):
    """A section title in a list: disabled, so the cursor skips it."""
    return ListItem(Static(st.text((title, "accent", True))), disabled=True)


class DiscardScreen(session_ui.DangerScreen):
    """Red popup before discarding a session: what goes, what stays, and the typed word."""

    def __init__(self, entry, colors):
        super().__init__({"command": ""}, colors)
        self.entry = entry

    def compose(self) -> ComposeResult:
        files = ", ".join(p.name for p in sessions.discard_files(self.entry))
        with Vertical(id="danger"):
            yield Label(Text("⚠ " + t("backlog.discard.title", session=sessions.session_of(self.entry)),
                             style="bold"))
            yield Static(Text(t("backlog.discard.files", files=files), style="bold"), id="danger-command")
            yield Label(Text(t("backlog.discard.keeps")))
            yield Label(Text(t("sessions.danger.hint", word=t("sessions.danger.word"))))
            yield Input(placeholder=t("sessions.danger.word"), id="danger-input")


class SpacesScreen(Screen):
    """The first level: one row per space that merits a look (`view.merits_attention`), or every space
    after `a`. The head says how many are hidden; with none to look at, it says so and shows the key."""
    BINDINGS = [Binding("o", "open_space", t("backlog.footer.open")),
                Binding("a", "toggle_all", t("backlog.footer.all")),
                Binding("q,escape", "app.quit", t("sessions.footer.quit"))]

    def __init__(self):
        super().__init__()
        self.listed = []            # the spaces in the rows, in order; the cursor indexes this list

    def compose(self) -> ComposeResult:
        yield Static(id="head")
        yield ListView(id="spaces")
        yield Static(self.app.st.text((t("backlog.spaces.hint"), "muted", False)), id="hint")

    def on_mount(self):
        self.fill()

    def on_screen_resume(self):
        self.fill()

    def on_entries(self):
        self.fill()

    def fill(self):
        st, app = self.app.st, self.app
        self.listed = app.shown_spaces()
        status = t("backlog.spaces.all") if app.show_all else t("backlog.spaces.hidden", n=len(app.hidden_spaces()))
        self.query_one("#head", Static).update(st.text((t("backlog.spaces.title"), "accent", True),
                                                       ("\n" + status, "muted", False)))
        box = self.query_one("#spaces", ListView)
        rows = []
        for space in self.listed:
            current = app.views[space.name]
            counts = view.counts(current, app.hours)
            color = "bad" if counts["failed"] else ("warn" if counts["open"] or counts["stale"] else "text")
            rows.append(_row(st, space.name, view.space_line(current, app.hours), color))
        session_ui.refill(box, rows, None if rows else _empty(st, "backlog.spaces.nothing"))
        if self.is_current:
            box.focus()

    def on_list_view_selected(self, event):
        index = event.list_view.index
        if index is not None and index < len(self.listed):
            self.app.push_screen(HomeScreen(self.listed[index]))

    def action_open_space(self):
        index = self.query_one("#spaces", ListView).index
        if index is not None and index < len(self.listed):
            self.app.open_space(self.listed[index])

    def action_toggle_all(self):
        self.app.show_all = not self.app.show_all
        self.fill()


class HomeScreen(session_ui.TabNavigation, Screen):
    """A space's main menu: Sessions, Refined tasks and Unrefined tasks, with the same tab navigation
    as a session."""
    BINDINGS = [*session_ui.TAB_BINDINGS,
                Binding("x", "discard", t("backlog.footer.discard")),
                Binding("delete", "delete_finished", t("backlog.footer.delete")),
                Binding("escape,q", "back", t("sessions.footer.back"))]

    def __init__(self, space):
        super().__init__()
        self.space = space
        self.sessions, self.tasks = [], []
        self.refined, self.unrefined = [], []
        self.session_rows = []      # one per row of the sessions list: its entry, or None for a section title

    def compose(self) -> ComposeResult:
        yield Static(id="head")
        with TabbedContent(id="home-tabs"):
            with TabPane(t("backlog.home.sessions", n=0), id="sessions-tab"):
                yield ListView(id="sessions")
            with TabPane(t("backlog.home.refined", n=0), id="refined-tab"):
                yield ListView(id="tasks-refined")
            with TabPane(t("backlog.home.unrefined", n=0), id="unrefined-tab"):
                yield ListView(id="tasks-unrefined")
        yield Static(self.app.st.text((t("backlog.home.hint"), "muted", False)), id="hint")

    def on_mount(self):
        self.fill()
        self.call_after_refresh(self._first_focus)

    def _first_focus(self):
        tabs = self.query_one(TabbedContent)
        if self.sessions:
            tabs.active = "sessions-tab"
        elif self.refined:
            tabs.active = "refined-tab"
        else:
            tabs.active = "unrefined-tab"
        self.focus_tab()

    def focus_tab(self):
        active = self.query_one(TabbedContent).active
        selector = {"sessions-tab": "#sessions", "refined-tab": "#tasks-refined"}.get(
            active, "#tasks-unrefined")
        self.query_one(selector, ListView).focus()

    def on_screen_resume(self):
        self.fill()

    def on_entries(self):
        self.fill()

    def fill(self):
        st, app = self.app.st, self.app
        current = app.views[self.space.name]
        self.query_one("#head", Static).update(st.text(
            (self.space.name + "\n", "accent", True), (view.space_line(current, app.hours), "muted", False)))
        self.tasks = current.items
        self.refined, self.unrefined = view.split_tasks(self.tasks)
        opened = [e for e in current.entries if not view.is_finished(e)]
        finished = [e for e in current.entries if view.is_finished(e)]
        self.sessions = opened + finished
        tabs = self.query_one(TabbedContent)
        for pane, key, count in (("sessions-tab", "backlog.home.sessions", len(self.sessions)),
                                 ("refined-tab", "backlog.home.refined", len(self.refined)),
                                 ("unrefined-tab", "backlog.home.unrefined", len(self.unrefined))):
            tabs.get_tab(pane).label = t(key, n=count)
        rows, self.session_rows = [], []
        for key, group in (("backlog.home.open", opened), ("backlog.home.finished", finished)):
            if group:
                rows.append(_section(st, t(key, n=len(group))))
                self.session_rows.append(None)
            for entry in group:
                rows.append(self._session_row(entry))
                self.session_rows.append(entry)
        box = self.query_one("#sessions", ListView)
        empty = None if rows else _empty(st, current.problem and "backlog.home.folder" or "backlog.home.no_sessions")
        session_ui.refill(box, rows, empty)
        box.index = self._valid_row(box.index)     # the cursor never starts on a section title
        empty = "backlog.home.no_tasks" if current.doc is not None else "backlog.space.no_backlog"
        for selector, items in (("#tasks-refined", self.refined), ("#tasks-unrefined", self.unrefined)):
            rows = []
            for item in items:
                title, detail = view.task_line(item)
                rows.append(_row(st, title, detail, "bad" if item.get("pillar") == "segurança" else "text"))
            self._fill(selector, rows, empty)

    def _session_row(self, entry):
        st, app = self.app.st, self.app
        title, detail = view.session_line(entry, app.hours)
        failed = view.failed_session(entry)
        stale = sessions.stale(entry, app.hours)
        done = entry.readable and not failed and sessions.ready_to_close(entry.state)
        return _row(st, title, detail, "bad" if failed else "ok" if done else "text",
                    "warn" if stale else "muted")

    def _valid_row(self, index):
        """The row to highlight: the one asked for when it is an entry, else the first entry (None if none)."""
        rows = self.session_rows
        if index is not None and 0 <= index < len(rows) and rows[index] is not None:
            return index
        return next((i for i, entry in enumerate(rows) if entry is not None), None)

    def _fill(self, selector, rows, empty_key):
        session_ui.refill(self.query_one(selector, ListView), rows, _empty(self.app.st, empty_key))

    def _selected_session(self):
        box = self.query_one("#sessions", ListView)
        if box.index is not None and 0 <= box.index < len(self.session_rows):
            return self.session_rows[box.index]
        return None

    def action_discard(self):
        entry = self._selected_session()
        if entry is not None and self.focused is self.query_one("#sessions", ListView):
            self.app.ask_discard(entry)

    def action_delete_finished(self):
        """Del deletes a finished session, through the same discard (the typed word, what goes). Any other
        session is not deleted by Del: open or failed ones stay for `x`, which is the discard that existed."""
        entry = self._selected_session()
        if entry is None or self.focused is not self.query_one("#sessions", ListView):
            return
        if view.is_finished(entry):
            self.app.ask_discard(entry)
        else:
            self.app.notify(t("backlog.delete.not_finished"), severity="warning")

    def action_back(self):
        if len(self.app.screen_stack) <= session_ui.FLOOR:
            self.app.exit()
        else:
            self.app.pop_screen()

    def on_list_view_selected(self, event):
        index = event.list_view.index
        if index is None:
            return
        if event.list_view.id == "sessions" and index < len(self.session_rows):
            entry = self.session_rows[index]
            if entry is not None and entry.readable:
                self.app.push_screen(session_ui.DetailScreen(entry, self.app.st))
        elif event.list_view.id in ("tasks-refined", "tasks-unrefined"):
            items = self.refined if event.list_view.id == "tasks-refined" else self.unrefined
            if index < len(items):
                self.app.push_screen(TaskScreen(self.space, items[index]["id"]))


class TaskScreen(Screen):
    """Every field of one task, as the file says it: the title in the head and one labelled row per
    field, the same structure as the decision detail."""
    BINDINGS = [Binding("escape,q", "app.pop_screen", t("sessions.footer.back"))]

    def __init__(self, space, item_id):
        super().__init__()
        self.space, self.item_id = space, item_id
        self.item = None

    def compose(self) -> ComposeResult:
        yield Static(id="head")
        yield ListView(id="task-fields")
        yield Static(self.app.st.text((t("backlog.task.hint"), "muted", False)), id="hint")

    def on_mount(self):
        self.on_entries()
        self.query_one("#task-fields", ListView).focus()

    def on_entries(self):
        current = self.app.views[self.space.name]
        self.item = next((i for i in current.items if i["id"] == self.item_id), None)
        st = self.app.st
        box = self.query_one("#task-fields", ListView)
        if self.item is None:
            self.query_one("#head", Static).update(st.text(
                (t("backlog.task.gone", id=self.item_id), "muted", False)))
            session_ui.refill(box, [])
            return
        title, detail = view.task_line(self.item)
        color = "bad" if self.item.get("pillar") == "segurança" else "accent"
        self.query_one("#head", Static).update(st.text(
            (title + "\n", color, True), (detail, "muted", False)))
        rows = [_row(st, label, "  " + value) for label, value in view.task_pairs(self.item)]
        session_ui.refill(box, rows, _empty(st, "backlog.task.no_fields"))


class BacklogApp(App):
    TITLE = "redemoinho backlog"
    CSS = session_ui.CSS + """
    #home-tabs { height: 1fr; }
    .section { padding: 0 2; height: 1; }
    """

    def __init__(self, spaces, colors=None, start=None, hours=view.STALE_HOURS, opener=None, show_all=False):
        super().__init__()
        self.spaces, self.start, self.hours, self.opener = list(spaces), start, hours, opener
        # The brand surfaces with the CLI scheme on top, the same colors as the decisions screen.
        colors = session_ui.brand_palette() if colors is None else colors
        self.st = session_ui.Styles(colors)
        theme = session_ui.brand_theme(colors)
        if theme:
            self.register_theme(theme)
            self.theme = "redemoinho"
        self.views, self.marks, self.entries = {}, {}, []
        self.show_all = show_all             # `a` on the spaces screen (or `--all`): every space, not only those to look at
        self._read_all()

    def _read_all(self):
        for space in self.spaces:
            self.views[space.name] = view.load(space)
            self.marks[space.name] = view.fingerprint(space)
        self.entries = [e for v in self.views.values() for e in v.entries]

    def shown_spaces(self):
        """The spaces the first level lists: those that merit a look, or all of them after `a`."""
        return [s for s in self.spaces if self.show_all or view.merits_attention(self.views[s.name])]

    def hidden_spaces(self):
        return [s for s in self.spaces if not view.merits_attention(self.views[s.name])]

    def on_mount(self):
        self.busy = False                    # a task owns the terminal: do not touch the screen
        self.seen = sessions.failures(self.entries)
        # One space that merits a look opens straight on its menu, as before; otherwise the first level shows
        # (also for a single space that is empty: the core is not special, it says "nada para olhar").
        if len(self.spaces) > 1 or (self.start is None and not self.shown_spaces()):
            self.push_screen(SpacesScreen())
        if self.start is not None or (len(self.spaces) == 1 and self.shown_spaces()):
            self.push_screen(HomeScreen(self.start or self.spaces[0]))
        self.set_interval(POLL_SECONDS, self.poll)

    def poll(self):
        if not self.busy and any(view.fingerprint(s) != self.marks[s.name] for s in self.spaces):
            self.sync()

    def sync(self):
        """Read every space again, redraw the open screens and say which task failed since the last look."""
        self._read_all()
        failed = sessions.failures(self.entries)
        new, self.seen = failed - self.seen, failed
        for screen in list(self.screen_stack):
            if hasattr(screen, "on_entries"):
                screen.on_entries()
        if new:
            labels = sessions.label_map(self.entries)
            names = sorted({labels.get((session, task), task) for session, task, _ in new})
            self.notify(t("sessions.failed", tasks=", ".join(names)), severity="error", timeout=20)

    def back_to_list(self):
        """A session is gone: go back to the menu it was opened from."""
        while len(self.screen_stack) > session_ui.FLOOR and isinstance(self.screen, session_ui.DetailScreen):
            self.pop_screen()

    def ask_discard(self, entry):
        self.push_screen(DiscardScreen(entry, self.st.c),
                         lambda ok, entry=entry: self.discard(entry) if ok else None)

    # Effects go through these methods, so tests replace them without a terminal.
    def discard(self, entry):
        removed = sessions.discard(entry)
        if removed is None:
            self.notify(t("backlog.discard.refused"), severity="error")
        else:
            self.notify(t("backlog.discard.done", count=1))
        self.back_to_list()
        self.sync()

    def open_space(self, space):
        if self.opener is None:
            self.notify(t("backlog.open.none"), severity="warning")
            return
        self.opener(space)

    def record(self, path, key, value):
        return sessions.record_answer(path, key, value)

    def execute(self, path, name, admin=False, danger=False):
        self.busy = True
        try:
            with self.suspend():
                return sessions.run_and_wait(path, name, admin=admin, danger=danger)
        finally:
            self.busy = False

    def show_diff(self, path, key):
        """A review's diff in one continuous screen; nothing is written or run but git reads."""
        found = sessions.read_review(path, key)
        if found is None:
            self.notify(t("sessions.problem.unreadable"), severity="error")
            return
        review, raw = found
        self.push_screen(DiffScreen(review["question"], raw, review["paths"], self.st))


def run(spaces, start=None, hours=view.STALE_HOURS, show_all=False):
    BacklogApp(spaces, start=start, hours=hours, show_all=show_all).run()
    return 0
