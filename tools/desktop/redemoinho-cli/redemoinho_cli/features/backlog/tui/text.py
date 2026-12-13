"""Pure texts of the session screen (tui/text.py): the words and their colors, no widget.

A part is `(text, color, bold)`: `color` is a brand token name (`text`, `muted`, `accent`, `ok`, `warn`,
`bad`) or "", and the screen turns the parts into styled text. Words come from i18n; the links come from
relations.py and the order of the single queue from queue.py. No file, no terminal, no clock.
"""
from redemoinho_cli.features.backlog import model as sessions
from redemoinho_cli.features.backlog import queue
from redemoinho_cli.features.backlog import relations as rel
from redemoinho_cli.base.i18n import t

GAP = "  "


def _count(number, key):
    return t(key + (".one" if number == 1 else ".many"), n=number)


def _question(state, key):
    return next((item["question"] for item in state.get("decisions", []) if item["key"] == key), key)


def _labels(state, names):
    by = {task["name"]: sessions.task_label(task) for task in state.get("tasks", [])}
    return [by.get(name, name) for name in names]


def task_status(task):
    result = task.get("result")
    if not result:
        return t("sessions.result.none"), "muted"
    if result.get("ok"):
        return t("sessions.result.ok"), "ok"
    return t("sessions.result.failed", code=result.get("exit")), "bad"


def _failed_questions(state):
    return ", ".join(f"“{item['question']}”" for item in sessions.failed_decisions(state))


def state_line(state):
    """The one line under the title: failed, closed with success, or what is still open."""
    broken = sessions.failed_labels(state)
    if broken:
        return t("sessions.state.failed", tasks=", ".join(broken)), "bad"
    if sessions.failed_decisions(state):
        return t("sessions.decision.failed_summary", decisions=_failed_questions(state)), "bad"
    counts = sessions.summary(state)
    if sessions.ready_to_close(state):
        return t("sessions.session.banner"), "ok"
    left = counts["tasks"] - counts["ok"]
    return t("sessions.state.open", missing=counts["missing"], left=left), "warn"


def session_parts(state):
    """The session summary: what happened, what to decide (security first), what is left, what failed,
    and the closing banner when everything is ok. Lines are separated by a newline."""
    counts = sessions.summary(state)
    lines = [[(t("sessions.session.happened", done=_count(len(state.get("done", [])), "sessions.count.done"),
                 ran=_count(counts["ok"], "sessions.count.ran")), "text", False)]]
    if counts["missing"]:
        line = [(t("sessions.session.decide", count=_count(counts["missing"], "sessions.count.decision")),
                 "warn", False)]
        if counts["missing_security"]:
            line.append((GAP + t("sessions.session.security", n=counts["missing_security"]), "bad", True))
        lines.append(line)
    else:
        lines.append([(t("sessions.session.decide_none"), "muted", False)])
    left = _labels(state, rel.open_commands(state))
    lines.append([(t("sessions.session.left", tasks=", ".join(left)), "text", False)] if left
                 else [(t("sessions.session.left_none"), "muted", False)])
    broken = sessions.failed_labels(state)
    if broken:
        lines.append([(t("sessions.session.failed", tasks=", ".join(broken)), "bad", True)])
    if sessions.failed_decisions(state):
        lines.append([(t("sessions.decision.failed_summary", decisions=_failed_questions(state)), "bad", True)])
    first = queue.next_entry(state)
    lines.append([(t("sessions.session.next", item=queue.title(state, first["node"])), "accent", True)] if first
                 else [(t("sessions.session.next_none"), "muted", False)])
    if sessions.ready_to_close(state):
        lines.append([(t("sessions.session.banner"), "ok", True)])
    out = []
    for number, line in enumerate(lines):
        out.extend(line)
        out.append(("\n" if number < len(lines) - 1 else "", "", False))
    return out


def decision_parts(item, state, failed=(), option=None, with_links=True):
    """A decision: question, consequence, recommendation, state, and what it affects: `libera` (the
    commands it releases; only `option`'s when given), `espera` (its `after`), `descarta` once answered."""
    parts = []
    if item.get("risk") == sessions.SECURITY:
        parts.append(("⚠ " + t("sessions.security") + "\n", "bad", True))
    parts.append((item["question"] + "\n", "text", True))
    if item.get("consequence"):
        parts.append((item["consequence"] + "\n", "muted", False))
    if item.get("kind") == "review":
        parts.extend(review_parts(item))
    if item.get("recommended"):
        parts.append((t("sessions.recommended", option=item["recommended"]) + "\n", "accent", False))
        if item.get("basis"):
            parts.append((t("sessions.recommended_basis", basis=item["basis"]) + "\n", "muted", False))
    if sessions.decision_failed(item):
        parts.append(("✘ " + t("sessions.decision.failed", answer=item["answer"]) + "\n", "bad", True))
        parts.append((t("sessions.decision.failed_hint"), "warn", False))
    elif item.get("answer"):
        shown = "sessions.answered_open" if item.get("answer_open") else "sessions.answered"
        parts.append(("✔ " + t(shown, answer=item["answer"]), "ok", False))
    if item.get("answer"):
        dropped = _labels(state, rel.discards(state, item["key"], item["answer"]))
        if dropped:
            parts.append(("\n" + t("sessions.rel.discards", tasks=", ".join(dropped)), "muted", False))
    elif item.get("locked"):
        names = item.get("waiting", [])
        shown = item.get("waiting_labels") or names
        broke = [label for name, label in zip(names, shown) if name in failed]
        if broke:
            parts.append(("✘ " + t("sessions.waiting_failed", tasks=", ".join(broke)), "bad", True))
        else:
            parts.append(("● " + t("sessions.waiting", tasks=", ".join(shown)), "warn", False))
    else:
        parts.append(("● " + t("sessions.unanswered"), "warn", False))
    if not with_links:          # the queue's order lines say what it waits for and what it unlocks
        return parts
    return parts + relation_parts(state, item, option)


def relation_parts(state, item, option=None):
    """Only what the decision affects: `libera` (for `option` when given) and `espera`."""
    links = rel.decision_links(state, item, option)
    parts = []
    released = _labels(state, links["releases"])
    if released:
        parts.append(("\n" + t("sessions.rel.releases", tasks=", ".join(released)), "accent", False))
    waits = _labels(state, links["waits"])
    if waits:
        parts.append(("\n" + t("sessions.rel.waits", tasks=", ".join(waits)), "warn", False))
    return parts


def task_parts(task, state, with_links=True):
    """A command: label, status, description, command, and what it waits for, was discarded by, or unlocks."""
    status, color = task_status(task)
    parts = [(sessions.task_label(task), "text", True)]
    if task.get("admin"):
        parts.append((GAP + t("sessions.admin"), "warn", True))
    parts.append((GAP + status + "\n", color, False))
    parts.append((task["description"] + "\n", "muted", False))
    parts.append(("$ " + task["command"], "accent", False))
    if task.get("cwd"):
        parts.append((GAP + "(" + task["cwd"] + ")", "muted", False))
    if sessions.is_danger(task):
        parts.append(("\n⚠ " + t("sessions.danger.tag"), "bad", True))
    links = rel.task_links(state, task)
    if links["status"] == "waiting":
        parts.append(("\n" + t("sessions.rel.task_waits", question=_question(state, links["key"]),
                               value=links["value"]), "warn", False))
    elif links["status"] == "discarded":
        parts.append(("\n" + t("sessions.rel.task_discarded", chosen=links["chosen"]), "muted", True))
    elif links["status"] == "released" and with_links:
        parts.append(("\n" + t("sessions.rel.task_released", question=_question(state, links["key"])),
                      "muted", False))
    if not with_links:          # the queue's order lines say what it runs after and what it unlocks
        return parts
    needed, still = rel.requires(state, task)
    if needed:
        parts.append(("\n" + t("sessions.rel.requires", tasks=", ".join(_labels(state, needed))),
                      "warn" if still else "muted", False))
    later = rel.needed_by(state, task["name"])
    if later:
        parts.append(("\n" + t("sessions.rel.needed_by", tasks=", ".join(_labels(state, later))),
                      "accent", False))
    for key in links["unlocks"]:
        parts.append(("\n" + t("sessions.rel.unlocks", question=_question(state, key)), "accent", False))
    return parts


def review_parts(item):
    """What a review compares: its paths, its ref (or the uncommitted changes) and the key that shows it."""
    where = t("sessions.review.ref", ref=item["ref"]) if item.get("ref") else t("sessions.review.worktree")
    return [(t("sessions.review.paths", paths=", ".join(item.get("paths") or [])) + "\n", "text", False),
            (where + "\n", "muted", False), (t("sessions.review.hint") + "\n", "accent", False)]


STATUS_COLOR = {"done": "ok", "ready": "accent", "waiting": "warn", "failed": "bad"}


def queue_head(entry, session=""):
    """`3. Decisão · pronto para você  ▶ próximo  sessão/chave`: the position, the kind and the status of a
    queue entry, plus its stable reference (`<session>/<id>`) that the person can quote to any sessions."""
    parts = [(f"{entry['position']}. " + t("sessions.kind." + entry["kind"]), "text", True),
             (" · " + t("sessions.status." + entry["status"]), STATUS_COLOR[entry["status"]], False)]
    if entry["next"]:
        parts.append((GAP + t("sessions.queue.next"), "accent", True))
    if session:
        parts.append((GAP + f"{session}/{entry['id']}", "muted", False))
    parts.append(("\n", "", False))
    return parts


def order_parts(entry, state):
    """Why the entry sits there: the session's `why`, what it comes after and what it unlocks."""
    parts = []
    if entry["why"]:
        parts.append(("\n" + t("sessions.queue.why", why=entry["why"]), "text", False))
    if entry["before"]:
        names = ", ".join(queue.title(state, n) for n in entry["before"])
        parts.append(("\n" + t("sessions.queue.after", items=names), "warn" if entry["open_before"] else "muted", False))
    elif not entry["why"]:
        parts.append(("\n" + t("sessions.queue.free"), "muted", False))
    if entry["unlocks"]:
        names = ", ".join(queue.title(state, n) for n in entry["unlocks"])
        parts.append(("\n" + t("sessions.queue.unlocks", items=names), "accent", False))
    return parts


def queue_parts(entry, state, failed=()):
    """One line of the queue: head, the item itself (decision, review or command) and the order lines."""
    body = (task_parts(entry["item"], state, with_links=False) if entry["kind"] == "command"
            else decision_parts(entry["item"], state, failed, with_links=False))
    return queue_head(entry, state.get("session", "")) + body + order_parts(entry, state)
