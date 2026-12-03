"""The `redemoinho pending` screen, drawn with Textual in the person's terminal.

Keyboard only: arrows, Enter, Tab, Esc and q. The screen reads and acts through `pending.py`, which
talks to the pending script; it never parses the log or the answers file. Colors come from
`brand/tokens.json` (dark theme); `NO_COLOR` turns Textual monochrome and every state also has a word.
A command runs only after the person confirms it, with the screen suspended so a password prompt
works, and the script writes the log line. A danger task opens a red popup first and runs only after
the person types the confirmation word; a single Enter never runs it.
"""
import json
from pathlib import Path

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.theme import Theme
from textual.widgets import (Footer, Input, Label, ListItem, ListView, OptionList, Static,
                             TabbedContent, TabPane)
from textual.widgets.option_list import Option

import pending
from i18n import t

TOKENS = Path(__file__).resolve().parents[3] / "brand" / "tokens.json"
TABS = ("summary", "done", "decisions", "commands")
GAP = "  "


def palette(path=TOKENS):
    """The dark theme block of the brand tokens, or {} when the file is missing."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))["theme"]["dark"]
    except (OSError, ValueError, KeyError):
        return {}


def brand_theme(colors):
    if not colors:
        return None
    return Theme(name="redemoinho", dark=True, primary=colors["primary"], accent=colors["accent"],
                 foreground=colors["text"], background=colors["bg"], surface=colors["surface"],
                 panel=colors["hover"], warning=colors["warn"], error=colors["bad"],
                 success=colors["ok"], secondary=colors["muted"],
                 variables={"border": colors["line"], "footer-key-foreground": colors["accent"]})


class Styles:
    """Rich styles from the tokens; plain when no tokens (the session text is never markup)."""

    def __init__(self, colors):
        self.c = colors

    def _style(self, name, bold=False):
        color = self.c.get(name, "")
        return " ".join(part for part in ("bold" if bold else "", color) if part) or None

    def text(self, *parts):
        out = Text()
        for content, name, bold in parts:
            out.append(content, style=self._style(name, bold) if name or bold else None)
        return out


def task_status(task):
    result = task.get("result")
    if not result:
        return t("pending.result.none"), "muted"
    if result.get("ok"):
        return t("pending.result.ok"), "ok"
    return t("pending.result.failed", code=result.get("exit")), "bad"


def decision_text(item, st):
    parts = []
    if item.get("risk") == pending.SECURITY:
        parts.append(("⚠ " + t("pending.security") + "\n", "bad", True))
    parts.append((item["question"] + "\n", "text", True))
    if item.get("consequence"):
        parts.append((item["consequence"] + "\n", "muted", False))
    if item.get("recommended"):
        parts.append((t("pending.recommended", option=item["recommended"]) + "\n", "accent", False))
    if item.get("answer"):
        parts.append(("✔ " + t("pending.answered", answer=item["answer"]), "ok", False))
    elif item.get("locked"):
        parts.append(("● " + t("pending.waiting", tasks=", ".join(item.get("waiting", []))), "warn", False))
    else:
        parts.append(("● " + t("pending.unanswered"), "warn", False))
    return st.text(*parts)


def task_text(task, st):
    status, color = task_status(task)
    parts = [(task["name"], "text", True)]
    if task.get("admin"):
        parts.append((GAP + t("pending.admin"), "warn", True))
    parts.append((GAP + status + "\n", color, False))
    parts.append((task["description"] + "\n", "muted", False))
    parts.append(("$ " + task["command"], "accent", False))
    if task.get("cwd"):
        parts.append((GAP + "(" + task["cwd"] + ")", "muted", False))
    if pending.is_danger(task):
        key = "pending.danger.tag" if "danger" in task else "pending.manual"   # older template
        parts.append(("\n⚠ " + t(key), "bad", True))
    if task.get("blocked"):
        parts.append(("\n" + t("pending.blocked", needs=task.get("needs")), "warn", False))
    return st.text(*parts)


def state_line(state):
    counts = pending.summary(state)
    if pending.ready_to_close(state):
        return t("pending.state.ready"), "ok"
    left = counts["tasks"] - counts["ok"]
    return t("pending.state.open", missing=counts["missing"], left=left), "warn"


class ConfirmScreen(ModalScreen[bool]):
    BINDINGS = [Binding("enter", "confirm", t("pending.confirm.run")),
                Binding("escape,q", "cancel", t("pending.confirm.cancel"))]

    def __init__(self, task, st):
        super().__init__()
        self.task_data, self.st = task, st

    def compose(self) -> ComposeResult:
        task = self.task_data
        with Vertical(id="dialog"):
            yield Label(self.st.text((t("pending.confirm.title"), "text", True)))
            if task.get("admin"):
                yield Label(self.st.text(("⚠ " + t("pending.admin_warning"), "warn", True)))
            yield Static(self.st.text(("$ " + task["command"], "accent", False)), id="command")
            yield Label(self.st.text((t("pending.confirm.hint"), "muted", False)))

    def action_confirm(self):
        self.dismiss(True)

    def action_cancel(self):
        self.dismiss(False)


class DangerScreen(ModalScreen[bool]):
    """Red popup before a danger task: the whole command, the irreversible warning and a typed
    confirmation (`pending.danger.word`). Enter on anything else does nothing; Esc cancels."""
    BINDINGS = [Binding("escape", "cancel", t("pending.confirm.cancel"))]

    def __init__(self, task, colors):
        super().__init__()
        self.task_data, self.palette = task, colors

    def compose(self) -> ComposeResult:
        task = self.task_data
        with Vertical(id="danger"):
            yield Label(Text("⚠ " + t("pending.danger.title"), style="bold"))
            yield Label(Text(t("pending.danger.irreversible"), style="bold"))
            if task.get("admin"):
                yield Label(Text(t("pending.admin_warning")))
            command = "$ " + task["command"] + (GAP + "(" + task["cwd"] + ")" if task.get("cwd") else "")
            yield Static(Text(command, style="bold"), id="danger-command")
            yield Label(Text(t("pending.danger.hint", word=t("pending.danger.word"))))
            yield Input(placeholder=t("pending.danger.word"), id="danger-input")

    def on_mount(self):
        box = self.query_one("#danger")
        if self.palette.get("bad"):
            box.styles.background = self.palette["bad"]
            box.styles.border = ("heavy", self.palette.get("onAccent", "black"))
        if self.palette.get("onAccent"):
            box.styles.color = self.palette["onAccent"]
        self.query_one("#danger-input", Input).focus()

    def on_input_submitted(self, event):
        if event.value.strip() == t("pending.danger.word"):
            self.dismiss(True)
            return
        event.input.value = ""
        if event.value.strip():
            self.notify(t("pending.danger.wrong", word=t("pending.danger.word")), severity="error")

    def action_cancel(self):
        self.dismiss(False)


class DecideScreen(ModalScreen[str]):
    BINDINGS = [Binding("escape", "cancel", t("pending.confirm.cancel"))]

    def __init__(self, item, st):
        super().__init__()
        self.item, self.st = item, st

    def compose(self) -> ComposeResult:
        item = self.item
        with Vertical(id="dialog"):
            yield Static(decision_text(item, self.st))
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
                yield Input(placeholder=t("pending.decide.input"), id="answer")
            yield Label(self.st.text((t("pending.decide.hint"), "muted", False)))

    def _label(self, option, rec):
        if option == rec:
            return self.st.text((option, "text", True), (GAP + t("pending.recommended_mark"), "accent", False))
        return Text(option)

    def on_option_list_option_selected(self, event):
        self.dismiss(self.choices[int(event.option.id)])

    def on_input_submitted(self, event):
        value = event.value.strip()
        if value:
            self.dismiss(value)

    def action_cancel(self):
        self.dismiss("")


class DetailScreen(Screen):
    BINDINGS = [Binding("tab,right", "tab(1)", t("pending.footer.tab"), priority=True, show=False),
                Binding("shift+tab,left", "tab(-1)", t("pending.footer.tab"), priority=True, show=False),
                Binding("escape,q", "back", t("pending.footer.back"))]

    def __init__(self, entry, st):
        super().__init__()
        self.entry, self.st = entry, st

    @property
    def state(self):
        return self.entry.state

    def compose(self) -> ComposeResult:
        yield Static(id="head")
        with TabbedContent(id="tabs"):
            with TabPane(t("pending.tab.summary"), id="summary"):
                yield VerticalScroll(Static(id="summary-text"))
            with TabPane(t("pending.tab.done"), id="done"):
                yield ListView(id="done-list")
            with TabPane(t("pending.tab.decisions"), id="decisions"):
                yield ListView(id="decision-list")
            with TabPane(t("pending.tab.commands"), id="commands"):
                yield ListView(id="task-list")
        yield Static(self.st.text((t("pending.detail.hint"), "muted", False)), id="hint")

    def on_mount(self):
        self.refresh_state()
        # Decisions first when one is a security risk and still open.
        if any(i.get("risk") == pending.SECURITY and not i.get("answer")
               for i in self.state.get("decisions", [])):
            self.query_one(TabbedContent).active = "decisions"
            self.call_after_refresh(self._focus_pane)

    def refresh_state(self):
        st, state = self.st, self.state
        line, color = state_line(state)
        self.query_one("#head", Static).update(st.text(
            (t("pending.title") + " · ", "muted", False), (self.entry.title + "\n", "accent", True),
            (line, color, False)))
        summary = state.get("summary") or t("pending.summary.empty")
        self.query_one("#summary-text", Static).update(st.text((summary, "text", False)))
        self._fill("#done-list", [st.text(("✔ " + d["text"], "ok", False),
                                          (("\n  " + t("pending.ref", ref=d["ref"])) if d.get("ref") else "",
                                           "muted", False))
                                  for d in state.get("done", [])], "pending.done.empty")
        self.decisions = pending.decisions(state)
        self._fill("#decision-list", [decision_text(i, st) for i in self.decisions],
                   "pending.decisions.empty", classes=[
                       "security" if i.get("risk") == pending.SECURITY else "" for i in self.decisions])
        self.tasks = state.get("tasks", [])
        self._fill("#task-list", [task_text(task, st) for task in self.tasks],
                   "pending.commands.empty")

    def _fill(self, selector, texts, empty_key, classes=None):
        view = self.query_one(selector, ListView)
        index = view.index
        view.clear()
        if not texts:
            view.append(ListItem(Static(self.st.text((t(empty_key), "muted", False))), disabled=True))
            return
        for i, text in enumerate(texts):
            view.append(ListItem(Static(text), classes=(classes or [""] * len(texts))[i]))
        view.index = min(index or 0, len(texts) - 1)

    def _focus_pane(self):
        active = self.query_one(TabbedContent).active
        views = {"done": "#done-list", "decisions": "#decision-list", "commands": "#task-list"}
        if active in views:
            self.query_one(views[active], ListView).focus()
        else:
            self.query_one("#summary-text").parent.focus()

    def action_tab(self, step):
        tabs = self.query_one(TabbedContent)
        tabs.active = TABS[(TABS.index(tabs.active) + step) % len(TABS)]
        self.call_after_refresh(self._focus_pane)

    def action_back(self):
        self.app.pop_screen()

    def reload(self):
        self.entry = pending.read_state(self.entry.path)
        if self.entry.readable:
            self.refresh_state()

    def on_list_view_selected(self, event):
        index = event.list_view.index
        if index is None:
            return
        if event.list_view.id == "decision-list" and index < len(self.decisions):
            item = self.decisions[index]
            if item.get("locked"):
                self.notify(t("pending.waiting", tasks=", ".join(item.get("waiting", []))),
                            severity="warning")
                return
            self.app.push_screen(DecideScreen(item, self.st),
                                 lambda value, item=item: self._answer(item, value))
        elif event.list_view.id == "task-list" and index < len(self.tasks):
            task = self.tasks[index]
            if not pending.runnable(task):
                self.notify(t("pending.blocked", needs=task.get("needs")) if task.get("blocked")
                            else t("pending.manual"), severity="warning")
                return
            admin = bool(task.get("admin"))
            if pending.is_danger(task):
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
        if self.app.record(self.entry.path, item["key"], value):
            self.notify(t("pending.decide.saved", name=item["key"], value=value))
        else:
            self.notify(t("pending.decide.failed"), severity="error")
        self.reload()

    def _run(self, name, admin=False, danger=False):
        code = self.app.execute(self.entry.path, name, admin, danger)
        self.notify(t("pending.run.done", name=name, code=code),
                    severity="information" if code == 0 else "error")
        self.reload()


class ListScreen(Screen):
    BINDINGS = [Binding("q,escape", "app.quit", t("pending.footer.quit"))]

    def compose(self) -> ComposeResult:
        yield Static(id="head")
        yield ListView(id="entries")
        yield Static(self.app.st.text((t("pending.list.hint"), "muted", False)), id="hint")

    def on_mount(self):
        self.fill()

    def on_screen_resume(self):
        self.app.entries = [pending.read_state(e.path) if e.path.exists() else e
                            for e in self.app.entries]
        self.fill()

    def fill(self):
        st = self.app.st
        self.query_one("#head", Static).update(st.text((t("pending.list.title"), "accent", True)))
        view = self.query_one("#entries", ListView)
        view.clear()
        entries = self.app.entries
        if not entries:
            view.append(ListItem(Static(st.text((t("pending.none"), "ok", False))), disabled=True))
        for entry in entries:
            view.append(ListItem(Static(self._entry_text(entry, st)), disabled=not entry.readable))
        view.index = 0
        view.focus()

    @staticmethod
    def _entry_text(entry, st):
        if not entry.readable:
            return st.text((entry.title + "\n", "muted", True), ("  " + t(entry.problem), "muted", False))
        counts = pending.summary(entry.state)
        line, color = state_line(entry.state)
        parts = [(entry.title, "text", True), (GAP + entry.session + "\n", "muted", False)]
        if counts["missing_security"]:
            parts.append(("⚠ " + t("pending.security") + GAP, "bad", True))
        parts.append((line, color, False))
        return st.text(*parts)

    def on_list_view_selected(self, event):
        index = event.list_view.index
        if index is not None and index < len(self.app.entries) and self.app.entries[index].readable:
            self.app.push_screen(DetailScreen(self.app.entries[index], self.app.st))


class PendingApp(App):
    TITLE = "redemoinho pending"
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
    #danger { width: 80%; height: auto; max-height: 90%; padding: 1 2; background: $error;
              color: $background; border: heavy $background; }
    #danger > * { margin-bottom: 1; height: auto; }
    #danger-command { padding: 1; text-style: bold; }
    OptionList { height: auto; max-height: 12; background: $background; }
    """

    def __init__(self, entries, colors=None):
        super().__init__()
        self.entries = list(entries)
        colors = palette() if colors is None else colors
        self.st = Styles(colors)
        theme = brand_theme(colors)
        if theme:
            self.register_theme(theme)
            self.theme = "redemoinho"

    def on_mount(self):
        self.push_screen(ListScreen())

    # Effects go through these two methods, so tests replace them without a terminal.
    def record(self, path, key, value):
        return pending.record_answer(path, key, value)

    def execute(self, path, name, admin=False, danger=False):
        with self.suspend():
            return pending.run_and_wait(path, name, admin=admin, danger=danger)


def run(entries):
    PendingApp(entries).run()
    return 0
