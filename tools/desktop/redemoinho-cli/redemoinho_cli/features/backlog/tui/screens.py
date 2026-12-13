"""The `redemoinho backlog` screen, drawn with Textual in the person's terminal.

Keyboard only: arrows, Enter, Tab, Esc, q and ?. The screen reads and acts through `model.py`, which
talks to the session script; it never parses the log or the answers file. Colors come from
`brand/tokens.json` (dark theme); `NO_COLOR` turns Textual monochrome and every state also has a word.
A command runs only after the person confirms it, with the screen suspended so a password prompt
works, and the script writes the log line. A danger task opens a red popup first and runs only after
the person types the confirmation word; a single Enter never runs it.

These are the session screens: `tui/app.py` owns the app, the spaces menu and a space's main menu
(tasks and sessions) and opens a session here on Enter; Esc goes back up. The session starts on its summary (what
happened, what to decide, what is left, the next item) and then the single queue: decisions, commands and
reviews in the order the session recommends, sorted by their links (`queue.py`), each with its
position, its status, why it sits there and what it unlocks (`tui/text.py` holds the words).
Answering moves the focus to the first command the answer releases, or to the next item of the queue. A
review shows its diff on `d` (read-only git, built by `runner.py`, through the pager).

The app follows the files while it is open (`tui/app.py`) and calls `on_entries` here when they
change. `x` asks to discard the session (red popup, typed word; the app does it).
"""
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.widgets import (Input, Label, ListItem, ListView, OptionList, Static,
                             TabbedContent, TabPane)
from textual.widgets.option_list import Option

from redemoinho_cli.features.backlog import model as sessions
from redemoinho_cli.features.backlog import queue
from redemoinho_cli.features.backlog import relations as rel
from redemoinho_cli.features.backlog.tui import text
from redemoinho_cli.base.i18n import t
from redemoinho_cli.ui.screen import (CSS, FLOOR, GAP, POLL_SECONDS, TAB_BINDINGS, Styles, TabNavigation,
                        brand_palette, brand_theme, palette, refill)

__all__ = ["CSS", "FLOOR", "GAP", "POLL_SECONDS", "TAB_BINDINGS", "Styles", "TabNavigation",
           "brand_palette", "brand_theme", "palette", "refill"]


class ConfirmScreen(ModalScreen[bool]):
    BINDINGS = [Binding("enter", "confirm", t("sessions.confirm.run")),
                Binding("escape,q", "cancel", t("sessions.confirm.cancel"))]

    def __init__(self, task, st):
        super().__init__()
        self.task_data, self.st = task, st

    def compose(self) -> ComposeResult:
        task = self.task_data
        with Vertical(id="dialog"):
            yield Label(self.st.text((t("sessions.confirm.title"), "text", True)))
            if task.get("admin"):
                yield Label(self.st.text(("⚠ " + t("sessions.admin_warning"), "warn", True)))
            yield Static(self.st.text(("$ " + task["command"], "accent", False)), id="command")
            yield Label(self.st.text((t("sessions.confirm.hint"), "muted", False)))

    def action_confirm(self):
        self.dismiss(True)

    def action_cancel(self):
        self.dismiss(False)


class DangerScreen(ModalScreen[bool]):
    """Red popup before a danger task: the whole command, the irreversible warning and a typed
    confirmation (`sessions.danger.word`). Enter on anything else does nothing; Esc cancels."""
    BINDINGS = [Binding("escape", "cancel", t("sessions.confirm.cancel"))]

    def __init__(self, task, colors):
        super().__init__()
        self.task_data, self.palette = task, colors

    def compose(self) -> ComposeResult:
        task = self.task_data
        with Vertical(id="danger"):
            yield Label(Text("⚠ " + t("sessions.danger.title"), style="bold"))
            yield Label(Text(t("sessions.danger.irreversible"), style="bold"))
            if task.get("admin"):
                yield Label(Text(t("sessions.admin_warning")))
            command = "$ " + task["command"] + (GAP + "(" + task["cwd"] + ")" if task.get("cwd") else "")
            yield Static(Text(command, style="bold"), id="danger-command")
            yield Label(Text(t("sessions.danger.hint", word=t("sessions.danger.word"))))
            yield Input(placeholder=t("sessions.danger.word"), id="danger-input")

    def on_mount(self):
        box = self.query_one("#danger")
        if self.palette.get("bad"):
            box.styles.background = self.palette["bad"]
            box.styles.border = ("heavy", self.palette.get("onAccent", "black"))
        if self.palette.get("onAccent"):
            box.styles.color = self.palette["onAccent"]
        self.query_one("#danger-input", Input).focus()

    def on_input_submitted(self, event):
        if event.value.strip() == t("sessions.danger.word"):
            self.dismiss(True)
            return
        event.input.value = ""
        if event.value.strip():
            self.notify(t("sessions.danger.wrong", word=t("sessions.danger.word")), severity="error")

    def action_cancel(self):
        self.dismiss(False)


class DecideScreen(ModalScreen[str]):
    """The decision (or review) with its options; the recommended one first. Moving over an option shows
    what that option releases (`libera`); the rest of the links are on the queue line behind it. On a
    review, `d` shows the diff (`on_diff`)."""
    BINDINGS = [Binding("escape", "cancel", t("sessions.confirm.cancel")),
                Binding("d", "diff", t("sessions.review.key"))]

    def __init__(self, item, st, state, on_diff=None):
        super().__init__()
        self.item, self.st, self.state, self.on_diff = item, st, state, on_diff
        self.choices = []

    def compose(self) -> ComposeResult:
        item = self.item
        with Vertical(id="dialog"):
            yield Static(self.st.text(*text.decision_parts(item, self.state)))
            options = list(item.get("options") or [])
            if options:
                rec = item.get("recommended")
                if rec in options:
                    options.remove(rec)
                    options.insert(0, rec)
                yield OptionList(*[Option(self._label(o, rec), id=str(i))
                                   for i, o in enumerate(options)], id="options")
                self.choices = options
            else:
                yield Input(placeholder=t("sessions.decide.input"), id="answer")
            if options:      # the open answer: any text, as the last line under the options
                yield Input(placeholder=t("sessions.decide.open_input"), id="open",
                            max_length=sessions.core.OPEN_ANSWER_MAX)
            yield Static(id="rel")
            hint = "sessions.decide.hint_review" if item.get("kind") == "review" else "sessions.decide.hint"
            yield Label(self.st.text((t(hint), "muted", False)))

    def on_mount(self):
        if self.choices:
            self.show_releases(self.choices[0])

    def show_releases(self, option):
        self.query_one("#rel", Static).update(self.st.text(*text.relation_parts(self.state, self.item, option)))

    def _label(self, option, rec):
        if option in (self.item.get("bad") or []):      # an option that means failure is shown in red
            return self.st.text((option, "bad", True), (GAP + t("sessions.failure_mark"), "bad", False))
        if option == rec:
            return self.st.text((option, "text", True), (GAP + t("sessions.recommended_mark"), "accent", False))
        return Text(option)

    def on_option_list_option_highlighted(self, event):
        index = event.option_index
        if index is not None and index < len(self.choices):
            self.show_releases(self.choices[index])

    def on_option_list_option_selected(self, event):
        self.dismiss(self.choices[int(event.option.id)])

    def on_input_submitted(self, event):
        value = event.value.strip()
        if value:
            self.dismiss(value)

    def action_cancel(self):
        self.dismiss("")

    def action_diff(self):
        if self.item.get("kind") == "review" and self.on_diff:
            self.on_diff(self.item["key"])


class DetailScreen(TabNavigation, Screen):
    BINDINGS = [*TAB_BINDINGS,
                Binding("question_mark", "help", t("sessions.footer.help")),
                Binding("x", "discard", t("backlog.footer.discard")),
                Binding("escape", "back", t("sessions.footer.back")),
                Binding("q", "quit", t("sessions.footer.quit"))]

    def __init__(self, entry, st):
        super().__init__()
        self.entry, self.st = entry, st

    @property
    def state(self):
        return self.entry.state

    def compose(self) -> ComposeResult:
        yield Static(id="head")
        with TabbedContent(id="tabs"):
            with TabPane(t("sessions.tab.summary"), id="summary"):
                yield VerticalScroll(Static(id="summary-text"))
            with TabPane(t("sessions.tab.queue"), id="queue"):
                yield ListView(id="queue-list")
            with TabPane(t("sessions.tab.done"), id="done"):
                yield ListView(id="done-list")
        yield Static(self.st.text((t("sessions.detail.hint"), "muted", False)), id="hint")

    def on_mount(self):
        self.refresh_state()
        self.call_after_refresh(self.focus_tab)

    def refresh_state(self):
        st, state = self.st, self.state
        line, color = text.state_line(state)
        self.query_one("#head", Static).update(st.text(
            (t("sessions.title") + " · ", "muted", False), (self.entry.title + "\n", "accent", True),
            (line, color, False)))
        summary = state.get("summary") or t("sessions.summary.empty")
        self.query_one("#summary-text", Static).update(st.text(
            (summary + "\n\n", "text", False), *text.session_parts(state)))
        entries = queue.entries(state)             # a discarded alternative is not listed; its decision says so
        finished = [e for e in entries if e["status"] == "done"]
        self._fill("#done-list", [st.text(("✔ " + d["text"], "ok", False),
                                          (("\n  " + t("sessions.ref", ref=d["ref"])) if d.get("ref") else "",
                                           "muted", False))
                                  for d in state.get("done", [])]
                   + [st.text(("✔ " + queue.title(state, e["node"]), "ok", False),
                              ("\n  " + t("sessions.done.from_queue", kind=t("sessions.kind." + e["kind"])),
                               "muted", False))
                      for e in finished], "sessions.done.empty")
        failed = set(sessions.failed_tasks(state))
        self.queue = [e for e in entries if e["status"] != "done"]   # what is done lives in the Done tab
        self._fill("#queue-list", [st.text(*text.queue_parts(e, state, failed)) for e in self.queue],
                   "sessions.queue.empty", classes=[
                       "security" if e["item"].get("risk") == sessions.SECURITY else "" for e in self.queue])

    def _fill(self, selector, texts, empty_key, classes=None):
        items = [ListItem(Static(content), classes=(classes or [""] * len(texts))[i])
                 for i, content in enumerate(texts)]
        refill(self.query_one(selector, ListView), items,
               ListItem(Static(self.st.text((t(empty_key), "muted", False))), disabled=True))

    def focus_tab(self):
        active = self.query_one(TabbedContent).active
        views = {"done": "#done-list", "queue": "#queue-list"}
        if active in views:
            self.query_one(views[active], ListView).focus()
        else:
            self.query_one("#summary-text").parent.focus()

    def action_help(self):
        self.notify(t("sessions.help.relations"), timeout=20)

    def action_back(self):
        if len(self.app.screen_stack) <= FLOOR:       # the session is the first screen: leave the app
            self.app.exit()
        else:
            self.app.pop_screen()

    def action_quit(self):
        self.app.exit()

    def action_discard(self):
        self.app.ask_discard(self.entry)

    def alive(self):
        return any(e.path == self.entry.path and e.readable for e in self.app.entries)

    def on_entries(self):
        """The app read the files again: show this entry's new state, or go back when it is gone."""
        match = next((e for e in self.app.entries if e.path == self.entry.path), None)
        if match is None or not match.readable:
            self.app.back_to_list()
            return
        self.entry = match
        self.refresh_state()

    def on_list_view_selected(self, event):
        index = event.list_view.index
        if index is None or event.list_view.id != "queue-list" or index >= len(self.queue):
            return
        entry = self.queue[index]
        first = queue.first_actionable(self.queue)
        if first is None:
            self.notify(t("sessions.strict.none"), severity="warning")
            return
        if entry["node"] != first["node"]:
            self.notify(t("sessions.strict.first", title=queue.title(self.state, first["node"])),
                        severity="warning")
            self.focus_item(first["node"])
            return
        if entry["kind"] != "command":
            item = entry["item"]
            if item.get("locked"):
                self.notify(t("sessions.waiting", tasks=", ".join(item.get("waiting_labels")
                                                              or item.get("waiting", []))),
                            severity="warning")
                return
            self.app.push_screen(DecideScreen(item, self.st, self.state,
                                              on_diff=lambda key: self.app.show_diff(self.entry.path, key)),
                                 lambda value, item=item: self._answer(item, value))
        else:
            task = entry["item"]
            if not sessions.runnable(task):
                self.notify(t("sessions.blocked", needs=task.get("needs") or ", ".join(
                    text._labels(self.state, task.get("waiting_tasks", [])))), severity="warning")
                return
            admin = bool(task.get("admin"))
            if sessions.is_danger(task):
                self.app.push_screen(DangerScreen(task, self.st.c),
                                     lambda ok, task=task: self._run(task["name"], admin, True)
                                     if ok else None)
                return
            self.app.push_screen(ConfirmScreen(task, self.st),
                                 lambda ok, task=task: self._run(task["name"], admin)
                                 if ok else None)

    def _answer(self, item, value):
        if not value:
            return
        if not self.app.record(self.entry.path, item["key"], value):
            self.notify(t("sessions.decide.failed"), severity="error")
            self.app.sync()
            return
        self.notify(t("sessions.decide.saved", name=item["key"], value=value))
        self.app.sync()
        released = rel.releases(self.state, item["key"], value)
        live = [e["id"] for e in self.queue if e["kind"] == "command"]
        target = next((("c", name) for name in released if name in live), None)
        following = queue.next_entry(self.state)
        self.focus_item(target or (following["node"] if following else None))

    def focus_item(self, which):
        """Selects the queue entry `which` (a node: the first command an answer released, or the next item)."""
        tabs = self.query_one(TabbedContent)
        tabs.active = "queue"
        nodes = [e["node"] for e in self.queue]
        if which in nodes:
            self.query_one("#queue-list", ListView).index = nodes.index(which)
        self.call_after_refresh(self.focus_tab)

    def _run(self, name, admin=False, danger=False):
        code = self.app.execute(self.entry.path, name, admin, danger)
        label = next((sessions.task_label(x) for x in self.state.get("tasks", []) if x["name"] == name), name)
        self.notify(t("sessions.run.done", name=label, code=code),
                    severity="information" if code == 0 else "error")
        self.app.sync()
