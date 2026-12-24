"""The session screens of `redemoinho backlog`, drawn with Textual in the person's terminal.

Keyboard only. The screen reads and acts through `model.py`, which talks to the engine; it never parses
the log or the answers file. Colors come from `brand/tokens.json` (dark theme); `NO_COLOR` turns Textual
monochrome and every state also has a word. A command runs only after the person confirms it, with the
screen suspended so a password prompt works, and the engine writes the log line. A danger task opens a red
popup first and runs only after the person types the confirmation word; a single Enter never runs it.

`tui/app.py` owns the app, the spaces menu and a space's main menu and opens a session here on Enter; Esc
goes back up. A session has three tabs: the summary (what needs the person and in what order, then what was
done), the queue and what is done. The queue is a list with one line per entry, in groups (needs the
person, waiting, answered), and the selected entry in full next to it: under the list on a narrow terminal,
beside it on a wide one; PgUp and PgDn scroll it. `tui/text.py` holds the words and their order,
`tui/layout.py` how they are drawn and `tui/diff.py` the diff of a review, which `d` opens.
Answering moves the focus to the first command the answer releases, or to the next item of the queue.

The app follows the files while it is open (`tui/app.py`) and calls `on_entries` here when they
change. `x` asks to discard the session (red popup, typed word; the app does it).
"""
from rich.text import Text
from textual.actions import SkipAction
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.widgets import (Input, Label, ListItem, ListView, OptionList, Static,
                             TabbedContent, TabPane)
from textual.widgets.option_list import Option

from rich.console import Group

from redemoinho_cli.features.backlog import diff as reader
from redemoinho_cli.features.backlog import model as sessions
from redemoinho_cli.features.backlog import queue
from redemoinho_cli.features.backlog import relations as rel
from redemoinho_cli.features.backlog.tui import diff as diff_view, layout, text
from redemoinho_cli.base.i18n import t
from redemoinho_cli.ui.screen import (CSS as SHARED_CSS, FLOOR, GAP, POLL_SECONDS, TAB_BINDINGS, Styles, TabNavigation,
                        brand_palette, brand_theme, palette, refill)

__all__ = ["CSS", "FLOOR", "GAP", "POLL_SECONDS", "TAB_BINDINGS", "Styles", "TabNavigation",
           "brand_palette", "brand_theme", "palette", "refill"]

CSS = SHARED_CSS + layout.CSS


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
    """The decision (or review) to answer: the question and its three parts in a text that scrolls (PgUp and
    PgDn), then the options, the recommended one first, always in view. Moving over an option shows what it
    releases (`libera`). On a review, `d` shows the diff (`on_diff`)."""
    BINDINGS = [Binding("escape", "cancel", t("sessions.confirm.cancel")),
                Binding("pagedown", "read(1)", t("sessions.footer.more"), priority=True, show=False),
                Binding("pageup", "read(-1)", t("sessions.footer.more"), priority=True, show=False),
                Binding("d", "diff", t("sessions.review.key"))]

    def __init__(self, item, st, state, on_diff=None):
        super().__init__()
        self.item, self.st, self.state, self.on_diff = item, st, state, on_diff
        self.choices = text.ordered_options(item)

    def compose(self) -> ComposeResult:
        entry = next(e for e in queue.entries(self.state) if e["node"] == queue.node(self.item))
        with Vertical(id="answer"):
            with VerticalScroll(id="answer-text", can_focus=False):
                yield Static(layout.draw(self.st, text.entry_sections(entry, self.state)))
            if self.choices:
                yield OptionList(*[Option(self._label(o), id=str(i)) for i, o in enumerate(self.choices)],
                                 id="options")
                # the open answer: any text, as the last line under the options
                yield Input(placeholder=t("sessions.decide.open_input"), id="open",
                            max_length=sessions.core.OPEN_ANSWER_MAX)
            else:
                yield Input(placeholder=t("sessions.decide.input"), id="typed")
            yield Static(id="rel")
            hint = "sessions.decide.hint_review" if self.item.get("kind") == "review" else "sessions.decide.hint"
            yield Static(self.st.text((t(hint), "muted", False)), id="answer-hint")

    def on_mount(self):
        self.query_one("#options" if self.choices else "#typed").focus()
        if self.choices:
            self.show_releases(self.choices[0])
        self.call_after_refresh(self.fit)

    def on_resize(self):
        self.call_after_refresh(self.fit)

    def fit(self):
        """The text takes the height that the options leave, so they never go out of view; it scrolls."""
        box = self.query_one("#answer-text")
        rest = sum(w.outer_size.height + w.styles.margin.height for w in box.parent.children
                   if w is not box and w.display)
        free = self.size.height - rest - box.parent.gutter.height
        box.styles.height = max(3, min(box.query_one(Static).outer_size.height, free))

    def show_releases(self, option):
        box = self.query_one("#rel", Static)
        parts = text.relation_parts(self.state, self.item, option)
        box.display = bool(parts)
        box.update(self.st.text(*parts))
        self.call_after_refresh(self.fit)

    def _label(self, option):
        return self.st.text(*text.option_parts(self.item, option))

    def action_read(self, step):
        box = self.query_one("#answer-text", VerticalScroll)
        (box.scroll_page_down if step > 0 else box.scroll_page_up)(animate=False)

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
    """One session: its summary, its queue and what is done."""
    HORIZONTAL_BREAKPOINTS = [(0, "-narrow"), (layout.WIDE, "-wide")]
    BINDINGS = [*TAB_BINDINGS,
                Binding("d", "diff", t("sessions.review.key")),
                Binding("pagedown", "read(1)", t("sessions.footer.more"), priority=True, show=False),
                Binding("pageup", "read(-1)", t("sessions.footer.more"), priority=True, show=False),
                Binding("question_mark", "help", t("sessions.footer.help")),
                Binding("x", "discard", t("backlog.footer.discard")),
                Binding("escape", "back", t("sessions.footer.back")),
                Binding("q", "quit", t("sessions.footer.quit"))]

    def __init__(self, entry, st):
        super().__init__()
        self.entry, self.st = entry, st
        self.queue = []          # every queue entry, in the queue's order
        self.rows = []           # one per row of the list: its entry, or None for a group title
        self.shown = None        # the node of the entry drawn in full

    @property
    def state(self):
        return self.entry.state

    def compose(self) -> ComposeResult:
        yield Static(id="head")
        with TabbedContent(id="tabs"):
            with TabPane(t("sessions.tab.summary"), id="summary"):
                yield VerticalScroll(Static(id="summary-text"))
            with TabPane(t("sessions.tab.queue"), id="queue"):
                with Container(id="queue-box"):
                    yield ListView(id="queue-list")
                    with VerticalScroll(id="queue-detail", can_focus=False):
                        yield Static(id="queue-detail-text")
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
        self.query_one("#summary-text", Static).update(layout.draw(st, text.summary_sections(state)))
        self.queue = queue.entries(state)     # a discarded alternative is not listed; its decision says so
        self._fill_queue()
        self._fill_done([e for e in self.queue if e["status"] == "done"])

    def _fill_queue(self):
        """The list in groups. The cursor stays on the entry it was on, unless that one is done by now: then
        it goes to the entry the person can act on."""
        st, state, box = self.st, self.state, self.query_one("#queue-list", ListView)
        kept, first = self._selected(), queue.first_actionable(self.queue)
        items, self.rows = [], []
        for title, group in text.groups(self.queue):
            items.append(layout.group_item(st, title, first=not items))
            self.rows.append(None)
            for entry in group:
                items.append(layout.row_item(entry, state, st, now=first is not None and entry["node"] == first["node"]))
                self.rows.append(entry)
        refill(box, items, ListItem(Static(st.text((t("sessions.queue.empty"), "muted", False))), disabled=True))
        listed = {e["node"]: e for e in self.queue}
        stay = kept and kept["node"] in listed and (
            kept["status"] == "done" or listed[kept["node"]]["status"] != "done")
        target = kept if stay else first or next(iter(self.queue), None)
        if target:
            self.select(target["node"])

    def _fill_done(self, finished):
        st = self.st
        rows = [(d["text"], t("sessions.ref", ref=d["ref"]) if d.get("ref") else "") for d in self.state.get("done", [])]
        rows += [(queue.title(self.state, e["node"]),
                  t("sessions.done.from_queue", kind=t("sessions.kind." + e["kind"]))) for e in finished]
        items = [ListItem(Static(layout.draw(st, [text.done_section(*row)]))) for row in rows]
        refill(self.query_one("#done-list", ListView), items,
               ListItem(Static(st.text((t("sessions.done.empty"), "muted", False))), disabled=True))

    def _selected(self):
        """The entry under the cursor, or None (an empty list, a group title)."""
        index = self.query_one("#queue-list", ListView).index
        return self.rows[index] if index is not None and index < len(self.rows) else None

    def select(self, which):
        """Puts the cursor on the entry of node `which` and shows it in full."""
        index = next((i for i, e in enumerate(self.rows) if e and e["node"] == which), None)
        if index is not None:
            self.query_one("#queue-list", ListView).index = index
            self.show_entry()

    def show_entry(self):
        entry = self._selected()
        if entry is None:
            return
        failed = set(sessions.failed_tasks(self.state))
        self.query_one("#queue-detail-text", Static).update(self._entry_view(entry, failed))
        if self.shown != entry["node"]:
            self.query_one("#queue-detail").scroll_home(animate=False)
        self.shown = entry["node"]

    def _entry_view(self, entry, failed):
        """The entry in full. A review shows its own diff between the reason and the options, so the person
        reads what changed right where they answer."""
        st, state = self.st, self.state
        if entry["kind"] != "review":
            return layout.draw(st, text.detail_sections(entry, state, failed))
        return Group(layout.draw(st, text.entry_sections(entry, state, failed)),
                     self._inline_diff(entry), layout.draw(st, text.support_sections(entry, state)))

    def _inline_diff(self, entry):
        """The diff of a review as lines for the width of the pane (git only reads)."""
        found = sessions.read_review(self.entry.path, entry["id"])
        title = layout.draw(self.st, [text.Section([(t("sessions.block.diff"), "accent", True)])])
        if found is None:
            return Group(title, self.st.text((t("sessions.problem.unreadable"), "warn", False)))
        review, raw = found
        parsed = reader.parse(raw, review["paths"])
        shown, _ = diff_view.lines(parsed, index=False)
        pane = self.query_one("#queue-detail").scrollable_content_region.width
        if pane <= 0:       # not laid out yet: the pane is 55% of a wide screen, the whole width otherwise
            pane = int(self.size.width * (0.55 if self.has_class("-wide") else 1))
        width = max(20, min(pane - 6, layout.TEXT_WIDTH))
        return Group(title, *[line for _, line in diff_view.wrapped(self.st, self.app.console, shown, width)])

    def on_resize(self):
        if self.shown is not None and self.query_one(TabbedContent).active == "queue":
            self.call_after_refresh(self.show_entry)

    def on_list_view_highlighted(self, event):
        if event.list_view.id == "queue-list":
            self.show_entry()

    def focus_tab(self):
        active = self.query_one(TabbedContent).active
        views = {"done": "#done-list", "queue": "#queue-list"}
        if active in views:
            self.query_one(views[active], ListView).focus()
        else:
            self.query_one("#summary-text").parent.focus()
        hint = "sessions.queue.hint" if active == "queue" else "sessions.detail.hint"
        self.query_one("#hint", Static).update(self.st.text((t(hint), "muted", False)))

    def action_read(self, step):
        """PgUp and PgDn scroll the entry in full; in the other tabs they keep their usual effect."""
        if self.query_one(TabbedContent).active != "queue":
            raise SkipAction()
        box = self.query_one("#queue-detail", VerticalScroll)
        (box.scroll_page_down if step > 0 else box.scroll_page_up)(animate=False)

    def action_diff(self):
        entry = self._selected() if self.query_one(TabbedContent).active == "queue" else None
        if entry is None or entry["kind"] != "review":
            self.notify(t("sessions.diff.only_review"), severity="warning")
            return
        self.app.show_diff(self.entry.path, entry["id"])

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
        entry = self._selected() if event.list_view.id == "queue-list" else None
        if entry is None:
            return
        if entry["status"] == "done":
            self.notify(t("sessions.queue.already"))
            return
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
        live = [e["id"] for e in self.queue if e["kind"] == "command" and e["status"] != "done"]
        target = next((("c", name) for name in released if name in live), None)
        following = queue.next_entry(self.state)
        self.focus_item(target or (following["node"] if following else None))

    def focus_item(self, which):
        """Selects the queue entry `which` (a node: the first command an answer released, or the next item)."""
        tabs = self.query_one(TabbedContent)
        tabs.active = "queue"
        self.select(which)
        self.call_after_refresh(self.focus_tab)

    def _run(self, name, admin=False, danger=False):
        code = self.app.execute(self.entry.path, name, admin, danger)
        label = next((sessions.task_label(x) for x in self.state.get("tasks", []) if x["name"] == name), name)
        self.notify(t("sessions.run.done", name=label, code=code),
                    severity="information" if code == 0 else "error")
        self.app.sync()
