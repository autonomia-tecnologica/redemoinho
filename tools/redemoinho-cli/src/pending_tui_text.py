"""Pure texts of the pending screen (src/pending_tui_text.py): the words and their colors, no widget.

A part is `(text, color, bold)`: `color` is a brand token name (`text`, `muted`, `accent`, `ok`, `warn`,
`bad`) or "", and the screen turns the parts into styled text. Words come from i18n; the links come from
pending_relations.py and the order of the single queue from pending_queue.py. No file, no terminal, no clock.
"""
import pending
import pending_queue as queue
import pending_relations as rel
from i18n import t

GAP = "  "


def _count(number, key):
    return t(key + (".one" if number == 1 else ".many"), n=number)


def _question(state, key):
    return next((item["question"] for item in state.get("decisions", []) if item["key"] == key), key)


def _labels(state, names):
    by = {task["name"]: pending.task_label(task) for task in state.get("tasks", [])}
    return [by.get(name, name) for name in names]


def task_status(task):
    result = task.get("result")
    if not result:
        return t("pending.result.none"), "muted"
    if result.get("ok"):
        return t("pending.result.ok"), "ok"
    return t("pending.result.failed", code=result.get("exit")), "bad"


def _failed_questions(state):
    return ", ".join(f"“{item['question']}”" for item in pending.failed_decisions(state))


def state_line(state):
    """The one line under the title: failed, closed with success, or what is still open."""
    broken = pending.failed_labels(state)
    if broken:
        return t("pending.state.failed", tasks=", ".join(broken)), "bad"
    if pending.failed_decisions(state):
        return t("pending.decision.failed_summary", decisions=_failed_questions(state)), "bad"
    counts = pending.summary(state)
    if pending.ready_to_close(state):
        return t("pending.session.banner"), "ok"
    left = counts["tasks"] - counts["ok"]
    return t("pending.state.open", missing=counts["missing"], left=left), "warn"


def session_parts(state):
    """The session summary: what happened, what to decide (security first), what is left, what failed,
    and the closing banner when everything is ok. Lines are separated by a newline."""
    counts = pending.summary(state)
    lines = [[(t("pending.session.happened", done=_count(len(state.get("done", [])), "pending.count.done"),
                 ran=_count(counts["ok"], "pending.count.ran")), "text", False)]]
    if counts["missing"]:
        line = [(t("pending.session.decide", count=_count(counts["missing"], "pending.count.decision")),
                 "warn", False)]
        if counts["missing_security"]:
            line.append((GAP + t("pending.session.security", n=counts["missing_security"]), "bad", True))
        lines.append(line)
    else:
        lines.append([(t("pending.session.decide_none"), "muted", False)])
    left = _labels(state, rel.open_commands(state))
    lines.append([(t("pending.session.left", tasks=", ".join(left)), "text", False)] if left
                 else [(t("pending.session.left_none"), "muted", False)])
    broken = pending.failed_labels(state)
    if broken:
        lines.append([(t("pending.session.failed", tasks=", ".join(broken)), "bad", True)])
    if pending.failed_decisions(state):
        lines.append([(t("pending.decision.failed_summary", decisions=_failed_questions(state)), "bad", True)])
    first = queue.next_entry(state)
    lines.append([(t("pending.session.next", item=queue.title(state, first["node"])), "accent", True)] if first
                 else [(t("pending.session.next_none"), "muted", False)])
    if pending.ready_to_close(state):
        lines.append([(t("pending.session.banner"), "ok", True)])
    out = []
    for number, line in enumerate(lines):
        out.extend(line)
        out.append(("\n" if number < len(lines) - 1 else "", "", False))
    return out


def decision_parts(item, state, failed=(), option=None, with_links=True):
    """A decision: question, consequence, recommendation, state, and what it affects: `libera` (the
    commands it releases; only `option`'s when given), `espera` (its `after`), `descarta` once answered."""
    parts = []
    if item.get("risk") == pending.SECURITY:
        parts.append(("⚠ " + t("pending.security") + "\n", "bad", True))
    parts.append((item["question"] + "\n", "text", True))
    if item.get("consequence"):
        parts.append((item["consequence"] + "\n", "muted", False))
    if item.get("kind") == "review":
        parts.extend(review_parts(item))
    if item.get("recommended"):
        parts.append((t("pending.recommended", option=item["recommended"]) + "\n", "accent", False))
    if pending.decision_failed(item):
        parts.append(("✘ " + t("pending.decision.failed", answer=item["answer"]) + "\n", "bad", True))
        parts.append((t("pending.decision.failed_hint"), "warn", False))
    elif item.get("answer"):
        shown = "pending.answered_open" if item.get("answer_open") else "pending.answered"
        parts.append(("✔ " + t(shown, answer=item["answer"]), "ok", False))
    if item.get("answer"):
        dropped = _labels(state, rel.discards(state, item["key"], item["answer"]))
        if dropped:
            parts.append(("\n" + t("pending.rel.discards", tasks=", ".join(dropped)), "muted", False))
    elif item.get("locked"):
        names = item.get("waiting", [])
        shown = item.get("waiting_labels") or names
        broke = [label for name, label in zip(names, shown) if name in failed]
        if broke:
            parts.append(("✘ " + t("pending.waiting_failed", tasks=", ".join(broke)), "bad", True))
        else:
            parts.append(("● " + t("pending.waiting", tasks=", ".join(shown)), "warn", False))
    else:
        parts.append(("● " + t("pending.unanswered"), "warn", False))
    if not with_links:          # the queue's order lines say what it waits for and what it unlocks
        return parts
    return parts + relation_parts(state, item, option)


def relation_parts(state, item, option=None):
    """Only what the decision affects: `libera` (for `option` when given) and `espera`."""
    links = rel.decision_links(state, item, option)
    parts = []
    released = _labels(state, links["releases"])
    if released:
        parts.append(("\n" + t("pending.rel.releases", tasks=", ".join(released)), "accent", False))
    waits = _labels(state, links["waits"])
    if waits:
        parts.append(("\n" + t("pending.rel.waits", tasks=", ".join(waits)), "warn", False))
    return parts


def task_parts(task, state, with_links=True):
    """A command: label, status, description, command, and what it waits for, was discarded by, or unlocks."""
    status, color = task_status(task)
    parts = [(pending.task_label(task), "text", True)]
    if task.get("admin"):
        parts.append((GAP + t("pending.admin"), "warn", True))
    parts.append((GAP + status + "\n", color, False))
    parts.append((task["description"] + "\n", "muted", False))
    parts.append(("$ " + task["command"], "accent", False))
    if task.get("cwd"):
        parts.append((GAP + "(" + task["cwd"] + ")", "muted", False))
    if pending.is_danger(task):
        parts.append(("\n⚠ " + t("pending.danger.tag"), "bad", True))
    links = rel.task_links(state, task)
    if links["status"] == "waiting":
        parts.append(("\n" + t("pending.rel.task_waits", question=_question(state, links["key"]),
                               value=links["value"]), "warn", False))
    elif links["status"] == "discarded":
        parts.append(("\n" + t("pending.rel.task_discarded", chosen=links["chosen"]), "muted", True))
    elif links["status"] == "released" and with_links:
        parts.append(("\n" + t("pending.rel.task_released", question=_question(state, links["key"])),
                      "muted", False))
    if not with_links:          # the queue's order lines say what it runs after and what it unlocks
        return parts
    needed, still = rel.requires(state, task)
    if needed:
        parts.append(("\n" + t("pending.rel.requires", tasks=", ".join(_labels(state, needed))),
                      "warn" if still else "muted", False))
    later = rel.needed_by(state, task["name"])
    if later:
        parts.append(("\n" + t("pending.rel.needed_by", tasks=", ".join(_labels(state, later))),
                      "accent", False))
    for key in links["unlocks"]:
        parts.append(("\n" + t("pending.rel.unlocks", question=_question(state, key)), "accent", False))
    return parts


def review_parts(item):
    """What a review compares: its paths, its ref (or the uncommitted changes) and the key that shows it."""
    where = t("pending.review.ref", ref=item["ref"]) if item.get("ref") else t("pending.review.worktree")
    return [(t("pending.review.paths", paths=", ".join(item.get("paths") or [])) + "\n", "text", False),
            (where + "\n", "muted", False), (t("pending.review.hint") + "\n", "accent", False)]


STATUS_COLOR = {"done": "ok", "ready": "accent", "waiting": "warn", "failed": "bad"}


def queue_head(entry, session=""):
    """`3. Decisão · pronto para você  ▶ próximo  sessão/chave`: the position, the kind and the status of a
    queue entry, plus its stable reference (`<session>/<id>`) that the person can quote to any session."""
    parts = [(f"{entry['position']}. " + t("pending.kind." + entry["kind"]), "text", True),
             (" · " + t("pending.status." + entry["status"]), STATUS_COLOR[entry["status"]], False)]
    if entry["next"]:
        parts.append((GAP + t("pending.queue.next"), "accent", True))
    if session:
        parts.append((GAP + f"{session}/{entry['id']}", "muted", False))
    parts.append(("\n", "", False))
    return parts


def order_parts(entry, state):
    """Why the entry sits there: the session's `why`, what it comes after and what it unlocks."""
    parts = []
    if entry["why"]:
        parts.append(("\n" + t("pending.queue.why", why=entry["why"]), "text", False))
    if entry["before"]:
        names = ", ".join(queue.title(state, n) for n in entry["before"])
        parts.append(("\n" + t("pending.queue.after", items=names), "warn" if entry["open_before"] else "muted", False))
    elif not entry["why"]:
        parts.append(("\n" + t("pending.queue.free"), "muted", False))
    if entry["unlocks"]:
        names = ", ".join(queue.title(state, n) for n in entry["unlocks"])
        parts.append(("\n" + t("pending.queue.unlocks", items=names), "accent", False))
    return parts


def queue_parts(entry, state, failed=()):
    """One line of the queue: head, the item itself (decision, review or command) and the order lines."""
    body = (task_parts(entry["item"], state, with_links=False) if entry["kind"] == "command"
            else decision_parts(entry["item"], state, failed, with_links=False))
    return queue_head(entry, state.get("session", "")) + body + order_parts(entry, state)
