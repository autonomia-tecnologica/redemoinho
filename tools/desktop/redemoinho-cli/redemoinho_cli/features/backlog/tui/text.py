"""Pure texts of the session screen (tui/text.py): the words, their order and their colors, no widget.

A part is `(text, color, bold)`: `color` is a brand token name (`text`, `muted`, `accent`, `ok`, `warn`,
`bad`) or "", and the screen turns the parts into styled text. A `Section` is a titled block, a list of
`(label, parts)` rows; `tui/layout.py` draws it. Words come from i18n; the links come from relations.py and
the order of the single queue from queue.py. No file, no terminal, no clock.

Every queue entry reads in the same fixed order: the question, what was done, how to see it, why the
person's opinion matters, the recommended answer and the options. What is only support (position, links,
basis, the whole command, paths, ids) goes last, in a dimmed "Detalhes" section.
"""
import shlex
from dataclasses import dataclass, field

from redemoinho_cli.features.backlog import model as sessions
from redemoinho_cli.features.backlog import queue
from redemoinho_cli.features.backlog import relations as rel
from redemoinho_cli.base.i18n import t

GAP = "  "
SUMMARY_ITEMS = 5        # queue entries the summary lists; the rest is in the queue tab
SUMMARY_DONE = 3         # deliveries the summary lists when the session wrote no summary
KIND_WIDTH, STATUS_WIDTH = 7, 12      # cells of the fixed columns of a queue line


@dataclass
class Section:
    """A titled block: `title` (parts) and `rows` of `(label, parts)`; a label may be empty."""
    title: list
    rows: list = field(default_factory=list)


def _count(number, key):
    return t(key + (".one" if number == 1 else ".many"), n=number)


def _question(state, key):
    return next((item["question"] for item in state.get("decisions", []) if item["key"] == key), key)


def _labels(state, names):
    by = {task["name"]: sessions.task_label(task) for task in state.get("tasks", [])}
    return [by.get(name, name) for name in names]


def _failed_questions(state):
    return ", ".join(f"“{item['question']}”" for item in sessions.failed_decisions(state))


def state_line(state):
    """The one line under the title: failed, closed with success, or what still needs the person."""
    broken = sessions.failed_labels(state)
    if broken:
        return t("sessions.state.failed", tasks=", ".join(broken)), "bad"
    if sessions.failed_decisions(state):
        return t("sessions.decision.failed_summary", decisions=_failed_questions(state)), "bad"
    if sessions.ready_to_close(state):
        return t("sessions.session.banner"), "ok"
    counts = sessions.summary(state)
    left = [_count(number, key) for number, key in (
        (counts["missing"], "sessions.count.answer"),
        (counts["tasks"] - counts["ok"], "sessions.count.command")) if number]
    return t("sessions.state.yours", items=t("sessions.state.and").join(left)), "warn"


# -- the queue list -----------------------------------------------------------------------------------
def groups(entries):
    """[(title, entries)] of the queue list, empty groups left out: what needs the person first, then
    what waits for another entry, then what is answered or ran. Each group keeps the queue's order."""
    chosen = (("sessions.group.yours", ("ready", "failed")), ("sessions.group.waiting", ("waiting",)),
              ("sessions.group.done", ("done",)))
    found = [(key, [e for e in entries if e["status"] in statuses]) for key, statuses in chosen]
    return [(t(key, n=len(group)), group) for key, group in found if group]


def warning(item):
    """The word in front of a security question or of a danger command; "" for the others."""
    if item.get("risk") == sessions.SECURITY:
        return t("sessions.row.security")
    return t("sessions.row.danger") if item.get("danger") else ""


def row_status(entry, now=False):
    """(words, color) of the last column; `now` marks the one entry the strict order lets the person act on."""
    status = entry["status"]
    if status == "done":
        return t("sessions.row.ran" if entry["kind"] == "command" else "sessions.row.answered"), "muted"
    if status == "ready":
        return (t("sessions.row.now"), "accent") if now else (t("sessions.row.later"), "muted")
    return t("sessions.row." + status), "bad" if status == "failed" else "warn"


def fit(content, width):
    """`content` in exactly `width` cells: padded, or cut with an ellipsis. Never more than one line."""
    from rich.cells import cell_len, set_cell_size       # comes with Textual, loaded only when a screen opens
    content = " ".join(content.split())
    if cell_len(content) > width > 0:
        return set_cell_size(content, width - 1) + "…"
    return set_cell_size(content, max(width, 0))


def row_parts(entry, state, width, now=False):
    """One queue line of at most `width` cells: position, kind, question and status, in fixed columns."""
    status, color = row_status(entry, now)
    done = entry["status"] == "done"
    position = f"{entry['position']:>2}"
    tag = "" if done else warning(entry["item"])
    room = width - len(position) - KIND_WIDTH - STATUS_WIDTH - 3 * len(GAP)
    title = fit(queue.title(state, entry["node"]), max(room - len(tag), 0))
    main = "muted" if done else "text"
    return [(position + GAP, "muted", False),
            (fit(t("sessions.kind." + entry["kind"]), KIND_WIDTH) + GAP, "muted", False),
            (tag, "bad", True), (title + GAP, main, now),
            (fit(status, STATUS_WIDTH), color, now or entry["status"] == "failed")]


# -- one entry ----------------------------------------------------------------------------------------
def ordered_options(item):
    """The options as the person reads them: the recommended one first."""
    options = list(item.get("options") or [])
    if item.get("recommended") in options:
        options.remove(item["recommended"])
        options.insert(0, item["recommended"])
    return options


def option_parts(item, option):
    """An option with its mark: the one that means failure in red, the recommended one in the accent."""
    if option in (item.get("bad") or []):
        return [(option, "bad", True), (GAP + t("sessions.failure_mark"), "bad", False)]
    if option == item.get("recommended"):
        return [(option, "text", True), (GAP + t("sessions.recommended_mark"), "accent", False)]
    return [(option, "text", False)]


def _waiting_parts(entry, state, failed):
    """Why a waiting entry cannot be acted on yet."""
    item = entry["item"]
    if entry["kind"] == "command":
        links = rel.task_links(state, item)
        if links["status"] == "waiting":
            return [(t("sessions.rel.task_waits", question=_question(state, links["key"]),
                       value=links["value"]), "warn", False)]
        names = item.get("waiting_tasks") or []
        shown = _labels(state, names)
    else:
        names = item.get("waiting") or []
        shown = item.get("waiting_labels") or names
    broke = [label for name, label in zip(names, shown) if name in failed]
    if broke:
        return [("✘ " + t("sessions.waiting_failed", tasks=", ".join(broke)), "bad", True)]
    return [(t("sessions.waiting", tasks=", ".join(shown)), "warn", False)]


def _question_section(entry, state, failed):
    """The question (or the command's label) and, under it, only what changes how the person acts."""
    item, command = entry["item"], entry["kind"] == "command"
    rows = []
    if item.get("risk") == sessions.SECURITY:
        rows.append([("⚠ " + t("sessions.security"), "bad", True)])
    if command and sessions.is_danger(item):
        rows.append([("⚠ " + t("sessions.danger.tag"), "bad", True)])
    if command and item.get("admin"):
        rows.append([("⚠ " + t("sessions.admin_warning"), "warn", False)])
    if command and item.get("description"):
        rows.append([(item["description"], "text", False)])
    if command and item.get("result"):
        result = item["result"]
        rows.append([(t("sessions.result.ok"), "ok", False)] if result.get("ok")
                    else [(t("sessions.result.failed", code=result.get("exit")), "bad", True)])
    elif not command and sessions.decision_failed(item):
        rows.append([("✘ " + t("sessions.decision.failed", answer=item["answer"]), "bad", True)])
        rows.append([(t("sessions.decision.failed_hint"), "warn", False)])
    elif not command and item.get("answer"):
        shown = "sessions.answered_open" if item.get("answer_open") else "sessions.answered"
        rows.append([("✔ " + t(shown, answer=item["answer"]), "ok", False)])
    elif entry["status"] == "waiting":
        rows.append(_waiting_parts(entry, state, failed))
    return Section([(queue.title(state, entry["node"]), "text", True)], [("", parts) for parts in rows])


def _said(title, content, extra=()):
    """One of the three parts every entry has; a file written before them says that it is missing."""
    rows = [("", [(content, "text", False)])] if content else []
    rows += [("", [(line, "accent", False)]) for line in extra]
    return Section([(t(title), "accent", True)], rows or [("", [(t("sessions.block.unsaid"), "muted", False)])])


def entry_sections(entry, state, failed=()):
    """What the person needs to answer: the question, what was done, how to see it and why it matters. Of an
    entry already answered, only the parts the session wrote."""
    item = entry["item"]
    review = entry["kind"] == "review"
    parts = (("why_review" if review else "done", item.get("done")), ("matters", item.get("consequence")))
    return [_question_section(entry, state, failed),
            *[_said("sessions.block." + key, content) for key, content in parts
              if content or (entry["status"] != "done" and not (review and key == "matters"))]]


def answer_sections(entry):
    """The recommended answer and the options; nothing for a command or once it is answered."""
    item = entry["item"]
    if entry["kind"] == "command" or entry["status"] == "done":
        return []
    out = []
    if item.get("recommended"):
        out.append(Section([(t("sessions.block.recommended"), "accent", True)],
                           [("", [(item["recommended"], "text", True)])]))
    options = ordered_options(item)
    rows = [(f"{i}.", option_parts(item, option)) for i, option in enumerate(options, start=1)]
    out.append(Section([(t("sessions.block.options"), "accent", True)],
                       rows or [("", [(t("sessions.block.free_answer"), "muted", False)])]))
    return out


def detail_rows(entry, state):
    """(label, text) of the support of an entry: its place in the queue, its links, the basis of the
    recommendation, the whole command or what the diff compares, and the reference the person can quote."""
    item = entry["item"]
    pairs = [("why", entry["why"]),
             ("after", ", ".join(queue.title(state, n) for n in entry["before"])),
             ("unlocks", ", ".join(queue.title(state, n) for n in entry["unlocks"]))]
    if entry["kind"] == "command":
        pairs += [("command", "$ " + item["command"]), ("folder", item.get("cwd")),
                  ("verify", shlex.join(item["verify"]) if item.get("verify") else "")]
    else:
        if item.get("answer"):
            pairs.append(("discards", ", ".join(_labels(state, rel.discards(state, item["key"], item["answer"])))))
        pairs.append(("basis", item.get("basis")))
    if entry["kind"] == "review":
        pairs += [("paths", ", ".join(item.get("paths") or [])),
                  ("compares", item.get("ref") or t("sessions.detail.worktree")), ("folder", item.get("cwd"))]
    session = state.get("session", "")
    pairs.append(("id", f"{session}/{entry['id']}" if session else entry["id"]))
    return [(t("sessions.detail." + key), value) for key, value in pairs if value]


def support_sections(entry, state):
    """What comes after the diff of a review: the answer and the options, then the support, dimmed."""
    rows = [(label, [(value, "muted", False)]) for label, value in detail_rows(entry, state)]
    return [*answer_sections(entry), Section([(t("sessions.block.details"), "muted", True)], rows)]


def detail_sections(entry, state, failed=()):
    """The whole entry, in the fixed order, with the support last and dimmed."""
    return [*entry_sections(entry, state, failed), *support_sections(entry, state)]


def relation_parts(state, item, option=None):
    """What the decision affects: the commands it releases (for `option` when given) and what it waits for."""
    links = rel.decision_links(state, item, option)
    parts = []
    for key, color in (("releases", "accent"), ("waits", "warn")):
        names = _labels(state, links[key])
        if names:
            parts.append((("\n" if parts else "") + t("sessions.rel." + key, tasks=", ".join(names)), color, False))
    return parts


def done_section(title, note):
    """One line of the Done tab: what was done and, under it, where it is."""
    return Section([], [("✔", [(title, "text", False), ("\n" + note if note else "", "muted", False)])])


# -- the summary --------------------------------------------------------------------------------------
def _reason(entry):
    """A few words on why the entry sits there: the session's own, or what the links say."""
    if entry["status"] == "failed":
        return t("sessions.summary.failed"), "bad"
    if entry["why"]:
        return entry["why"], "muted"
    if entry["unlocks"]:
        return t("sessions.summary.unlocks", count=_count(len(entry["unlocks"]), "sessions.count.item")), "muted"
    return "", "muted"


def summary_sections(state):
    """The session in one look: first what needs the person, with the count and the reading order, then
    what was done. Everything else is in the other two tabs."""
    entries = queue.entries(state)
    yours = [e for e in entries if e["status"] in ("ready", "failed")]
    waiting = [e for e in entries if e["status"] == "waiting"]
    if yours:
        one = len(yours) == 1
        title = t("sessions.summary.yours_one" if one else "sessions.summary.yours",
                  count=_count(len(yours), "sessions.count.item"))
        rows = [] if one else [("", [(t("sessions.summary.order"), "muted", False)])]
        for entry in yours[:SUMMARY_ITEMS]:
            reason, color = _reason(entry)
            rows.append((f"{entry['position']}", [(warning(entry["item"]), "bad", True),
                                                  (queue.title(state, entry["node"]), "text", True),
                                                  ("\n" + reason if reason else "", color, False)]))
        if yours[SUMMARY_ITEMS:]:
            more = _count(len(yours) - SUMMARY_ITEMS, "sessions.count.item")
            rows.append(("", [(t("sessions.summary.more", count=more), "muted", False)]))
        first = Section([(title, "warn", True)], rows)
    else:
        first = Section([(t("sessions.summary.nothing"), "muted", True)])
    if waiting:
        count = _count(len(waiting), "sessions.count.item")
        first.rows.append(("", [(t("sessions.summary.waiting", count=count), "muted", False)]))
    done = state.get("done", [])
    total = len(done) + sum(1 for e in entries if e["status"] == "done")
    said = [p for p in (state.get("summary") or "").split("\n\n") if p.strip()]
    rows = [("✔", [(line, "text", False)]) for line in said or [d["text"] for d in done[:SUMMARY_DONE]]]
    rows.append(("", [(t("sessions.summary.done_list", n=total) if total else t("sessions.done.empty"),
                       "muted", False)]))
    return [first, Section([(t("sessions.summary.done"), "accent", True)], rows)]
