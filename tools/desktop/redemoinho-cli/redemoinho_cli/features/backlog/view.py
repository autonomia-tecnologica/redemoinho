"""What `redemoinho backlog` shows, as data and plain words: the spaces, a space's tasks and sessions.

`load` reads one space (its BACKLOG.md through `items.py`, its sessions through `model.py`); the
rest are pure functions that turn that into counts and lines. The screen (`tui/app.py`) and the
plain text (`command.py`) both use them, so the words are the same in both.
"""
import time
from dataclasses import dataclass, field

from redemoinho_cli.features.backlog import items as backlog
from redemoinho_cli.features.backlog import model as sessions
from redemoinho_cli.features.backlog import runner as core
from redemoinho_cli.features.backlog import queue
from redemoinho_cli.base.i18n import t

STALE_HOURS = 72      # default; `--stale-hours` changes it


@dataclass
class SpaceView:
    space: object
    doc: dict = None                       # None when the space has no readable BACKLOG.md
    entries: list = field(default_factory=list)
    problem: str = ""                      # the session folder cannot be trusted

    @property
    def items(self):
        return [] if self.doc is None else backlog.ordered(self.doc["items"])


def split_tasks(items):
    """The open tasks in the two file sections: `## Refinadas` and `## A refinar`. The section is the
    item's `section`, not its `status`: an item under `## A refinar` with `Status: ready` is still
    unrefined and belongs to the second tab."""
    refined = [item for item in items if item.get("section") != "refine"]
    unrefined = [item for item in items if item.get("section") == "refine"]
    return refined, unrefined


def is_finished(entry):
    """Everything closed and nothing failed: the session goes in the finished section and Del may delete it."""
    return entry.readable and sessions.finished(entry.state)


def failed_session(entry):
    """A failed task or a decision answered with a `bad` option: shown in red as failed."""
    return entry.readable and bool(sessions.failed_tasks(entry.state) or sessions.failed_decisions(entry.state))


def merits_attention(view):
    """The one rule of "worth a look" for a space, pure over its view: it has an open task, or a session that
    is not finished (open, failed, idle, with a decision or a command left, or unreadable). A finished
    session does not count (item 394: it only shows under Sessões). A session folder that cannot be trusted
    counts too, since its sessions cannot be seen. The core is judged by this same rule as any own repo."""
    if view.items or view.problem:
        return True
    return any(not is_finished(entry) for entry in view.entries)


def load(space):
    problem = sessions.folder_problem(space.sessions) or ""
    entries = [] if problem else sessions.discover(space.sessions)
    return SpaceView(space, backlog.document(space.backlog), entries, problem)


def fingerprint(space):
    """Change marker of a space: its session folder and its BACKLOG.md (name, mtime, size)."""
    marks = list(sessions.fingerprint(space.sessions))
    try:
        info = space.backlog.stat()
        marks.append(("BACKLOG.md", info.st_mtime_ns, info.st_size))
    except OSError:
        pass
    return tuple(marks)


def idle_text(seconds):
    """Time without activity, in the largest unit that fits (`5 min`, `3 h`, `2 dias`)."""
    minutes = int(seconds // 60)
    if minutes < 60:
        return t("backlog.idle.minutes", n=max(minutes, 1))
    hours = minutes // 60
    return t("backlog.idle.hours", n=hours) if hours < 48 else t("backlog.idle.days", n=hours // 24)


def counts(view, hours=STALE_HOURS, now=None):
    """Numbers for the spaces menu and the space header."""
    items = view.items
    readable = [e for e in view.entries if e.readable]
    return {
        "tasks": len(items),
        "ready": sum(1 for i in items if i["status"] == "ready" and not i["blocked"] and not i["session"]),
        "doing": sum(1 for i in items if i["session"]),
        "sessions": len(view.entries),
        "open": sum(sessions.summary(e.state)["missing"] for e in readable),
        "failed": sum(len(sessions.failed_tasks(e.state)) + len(sessions.failed_decisions(e.state)) for e in readable),
        "stale": sum(1 for e in view.entries if sessions.stale(e, hours, now)),
    }


def space_line(view, hours=STALE_HOURS, now=None):
    c = counts(view, hours, now)
    line = t("backlog.space.line", **c)
    if view.doc is None:
        line += " · " + t("backlog.space.no_backlog")
    if c["failed"]:
        line += " · " + t("backlog.space.failed", n=c["failed"])
    if c["stale"]:
        line += " · " + t("backlog.space.stale", n=c["stale"])
    return line


def task_line(item):
    """`#12 P0 segurança · Título` and, below, type, size, status, who holds it and what blocks it."""
    pillar = item.get("pillar")
    head = f"#{item['id']} {item['priority']}" + (f" {pillar}" if pillar and pillar != "nenhum" else "")
    bits = [b for b in (item.get("type"), item.get("size") and t("backlog.task.size", size=item["size"]),
                        item.get("category")) if b]
    if item.get("session"):
        bits.append(t("backlog.task.doing", session=item["session"]))
    elif item.get("blocked"):
        bits.append(t("backlog.task.blocked", deps=", ".join(map(str, item["deps"])) or "-"))
    elif item["status"] == "blocked":
        bits.append(t("backlog.task.waiting", reason=item.get("status_reason") or "-"))
    elif item["status"] == "refine":
        bits.append(t("backlog.task.refine"))
    else:
        bits.append(t("backlog.task.ready"))
    return f"{head} · {item['title']}", " · ".join(bits)


def session_line(entry, hours=STALE_HOURS, now=None):
    """The title, then the counts (or why it cannot be read) and how long it has been idle."""
    if not entry.readable:
        return entry.title, entry.why
    c = sessions.summary(entry.state)
    parts = [t("backlog.session.ok")] if sessions.ready_to_close(entry.state) else \
        [t("backlog.session.counts", open=c["missing"], tasks=c["tasks"] - c["ok"])]
    failed = sessions.failed_labels(entry.state)
    if failed:
        parts.append(t("backlog.session.failed", tasks=", ".join(failed)))
    for item in sessions.failed_decisions(entry.state):
        parts.append(t("backlog.session.decision_failed", decision=item["question"]))
    idle = sessions.idle_seconds(entry, now)
    word = "backlog.session.stale" if idle >= hours * 3600 else "backlog.session.idle"
    parts.append(t(word, idle=idle_text(idle)))
    return entry.title, " · ".join(parts)


def task_pairs(item):
    """Every field of an item as (label, value), in the file's order: the detail screen shows one row
    per pair and `show` prints the same pairs as lines."""
    return list(item.get("fields", {}).items())


def task_detail(item):
    """Every field line of an item, in the file's words, for `show`."""
    lines = [f"#{item['id']} {item['title']}"]
    lines += [f"{name}: {value}" for name, value in task_pairs(item)]
    return lines


def plain(view, hours=STALE_HOURS, now=None):
    """The whole space as text: the sessions (the old `session --plain`), then the tasks."""
    now = time.time() if now is None else now
    opened = [e for e in view.entries if not is_finished(e)]
    finished = [e for e in view.entries if is_finished(e)]
    out = [t("backlog.plain.open", count=len(opened)), sessions.plain_text(opened)]
    if view.problem:
        out = [view.problem]
    for entry in view.entries:
        if sessions.stale(entry, hours, now):
            out.append(t("backlog.plain.stale", session=sessions.session_of(entry),
                         idle=idle_text(sessions.idle_seconds(entry, now))))
    if finished and not view.problem:
        out.append(t("backlog.plain.finished", count=len(finished)))
        out.extend(f"  {entry.title}  ({entry.path})" for entry in finished)
    if view.doc is not None:
        out.append("")
        out.append(t("backlog.plain.tasks", count=len(view.items)))
        for item in view.items:
            title, detail = task_line(item)
            out.append(f"  {title}\n    {detail}")
    return "\n".join(out)


def handoff(view, hours=STALE_HOURS, now=None):
    """Plain text for the next agent tool, from the repo's files only (never a tool's transcript): every
    open session with its summary, what it holds in the backlog, the next queue item, failures and the
    answers already given; then the tasks in progress."""
    now = time.time() if now is None else now
    held = {}
    for item in view.items:
        if item.get("session"):
            held.setdefault(item["session"], []).append(f"#{item['id']} {item['title']}")
    out = [t("backlog.handoff.title", space=view.space.name, sessions=len(view.entries))]
    for entry in view.entries:
        session = sessions.session_of(entry)
        out.append("")
        out.append(f"## {session} · {entry.title}")
        if not entry.readable:
            out.append("  " + entry.why)
            continue
        summary = entry.state.get("summary") or ""
        for paragraph in summary if isinstance(summary, list) else [summary]:
            if paragraph:
                out.append("  " + paragraph.replace("\n", "\n  "))
        out.append("  " + session_line(entry, hours, now)[1])
        following = queue.next_entry(entry.state)
        if following:
            out.append("  " + t("backlog.handoff.next", item=queue.title(entry.state, following["node"])))
        for task in sessions.failed_tasks(entry.state):
            mark = core.failure_mark(entry.path.parent, session, task)
            out.append("  " + t("backlog.handoff.failed", task=task, saida=mark or "-"))
        for decision in entry.state.get("decisions", []):
            if decision.get("answer") is not None:
                out.append("  " + t("backlog.handoff.answer", decision=decision["key"], value=decision["answer"]))
        for line in held.pop(session, []):
            out.append("  " + t("backlog.handoff.holds", item=line))
    for session, lines in held.items():
        out.append("")
        out.append(t("backlog.handoff.holder", session=session))
        out.extend("  " + line for line in lines)
    out.append("")
    out.append(t("backlog.handoff.files", sessions=str(view.space.sessions), backlog=str(view.space.backlog)))
    return "\n".join(out)
