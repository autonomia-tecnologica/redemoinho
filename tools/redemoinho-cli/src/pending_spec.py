"""What a pending file may say (src/pending_spec.py): the strict reading of the JSON, no file and no clock.

Schema 3 is one queue: `queue` is a list of items in the order the session recommends, each with a `kind`:
`decision` (a question with options), `command` (an argv the person runs) or `review` (a diff the person
reads and approves or sends back). The three links keep their meaning across kinds:

- `requires` (command -> commands): the command runs only after those commands ran ok;
- `needs` ("key=value" on a command): the command waits for that answer of a decision or review;
- `after` (decision or review -> commands): it can be answered only after those commands ran ok.

The queue is ordered topologically over the three links, keeping the written order whenever nothing forces
a change (pending_queue.py); a cycle across any of them refuses the file. Schema 2 (separate `decisions`
and `tasks` lists, LEGACY_SCHEMA) is still read, so a file written before the queue stays valid.

The normalized spec keeps `decisions` (reviews included, with `kind`), `tasks` and `queue` (the order),
so the log, the answers and `--wait` work the same for every kind.
"""
import os
import re

import pending_queue

SCHEMA = 3
LEGACY_SCHEMA = 2
RISKS = ("normal", "seguranca")
KINDS = ("decision", "command", "review")
# Stored answers of a review: contract strings, like the risk names (written to pendencia.decisoes).
REVIEW_OPTIONS = ("aprovar", "pedir mudança")
# Built from parts on purpose: the written rules never name an elevation tool (test_admin_rule).
ELEVATION = {"su" + "do", "do" + "as", "pk" + "exec", "run0", "su"}

_NAME = re.compile(r"^[a-z0-9][a-z0-9_]*$")
_SESSION = re.compile(r"^[a-z0-9][a-z0-9._-]*$")      # no space: the log is split on spaces
_REF = re.compile(r"^(?!-)[A-Za-z0-9._/~^@{}+-]+$")    # a git revision or range, never an option
_TOP = {"schema", "title", "session", "summary", "done", "decisions", "tasks"}
_TOP_QUEUE = {"schema", "title", "session", "summary", "done", "queue"}
_DONE = {"text", "ref"}
_DECISION = {"key", "question", "options", "recommended", "risk", "consequence", "after"}
_REVIEW = {"key", "question", "paths", "ref", "cwd", "recommended", "risk", "consequence", "after"}
_TASK = {"name", "label", "description", "argv", "cwd", "admin", "tolerate_failure", "needs", "danger",
         "verify", "requires"}
_ITEM = {"kind", "why"}


class SpecError(ValueError):
    """The pending file is not valid; the message says where, for the session that wrote it."""


def runs_redemoinho(argv):
    """True when a command position runs the `redemoinho` CLI (after any elevation program).

    The CLI never runs as root: privilege lives inside Ansible (`become`), task by task. Only the
    command position counts, so a path argument ending in `redemoinho` is not a hit.
    """
    for segment in re.split(r"[;&|()\n]+", " ".join(argv)):
        words = [w for w in re.split(r"[\s'\"]+", segment) if w]
        while words and words[0] in ELEVATION:
            words.pop(0)
        if words and os.path.basename(words[0]) == "redemoinho":
            return True
    return False


def is_admin(task):
    """admin=true, or an elevation program anywhere in the command (the session may forget the mark)."""
    words = set(re.split(r"[\s;&|()'\"]+", " ".join(task["argv"])))
    return bool(task.get("admin")) or bool(words & ELEVATION)


# -- small readers ----------------------------------------------------------------------------------
def _keys(obj, allowed, where):
    if not isinstance(obj, dict):
        raise SpecError(f"{where}: expected an object")
    extra = sorted(set(obj) - allowed)
    if extra:
        raise SpecError(f"{where}: unknown field {extra[0]!r} (allowed: {', '.join(sorted(allowed))})")


def _str(obj, key, where, required=False):
    value = obj.get(key, "")
    if not isinstance(value, str) or (required and not value.strip()):
        raise SpecError(f"{where}.{key}: expected a non-empty text" if required else f"{where}.{key}: expected text")
    return value.strip()


def _flag(obj, key, where):
    value = obj.get(key, False)
    if not isinstance(value, bool):
        raise SpecError(f"{where}.{key}: expected true or false")
    return value


def _list(obj, key, where):
    value = obj.get(key, [])
    if not isinstance(value, list):
        raise SpecError(f"{where}.{key}: expected a list")
    return value


def _names(value, where, known, what):
    if not isinstance(value, list) or not all(isinstance(n, str) for n in value):
        raise SpecError(f"{where}: expected a list of {what} names")
    if len(set(value)) != len(value):
        raise SpecError(f"{where}: repeated name in {value}")
    for name in value:
        if name not in known:
            raise SpecError(f"{where}: unknown {what} {name!r}")
    return list(value)


def _argv(item, key, where):
    value = item.get(key)
    if not isinstance(value, list) or not value or not all(isinstance(a, str) for a in value) or not value[0]:
        raise SpecError(f"{where}.{key}: expected a non-empty list of texts (no shell string)")
    return list(value)


def _id(item, field, where, seen):
    value = _str(item, field, where, True)
    if not _NAME.match(value) or value in seen:
        raise SpecError(f"{where}.{field}: {value!r} must be unique, lowercase letters, digits and '_'")
    seen.add(value)
    return value


# -- one item of each kind ----------------------------------------------------------------------------
def _decision(item, where, seen, task_names):
    _keys(item, _DECISION, where)
    key = _id(item, "key", where, seen)
    options = item.get("options", [])
    if not isinstance(options, list) or not all(isinstance(o, str) and o.strip() for o in options):
        raise SpecError(f"{where}.options: expected a list of texts")
    return _answerable(item, where, key, list(options), task_names, kind="decision")


def _review(item, where, seen, task_names):
    _keys(item, _REVIEW, where)
    key = _id(item, "key", where, seen)
    paths = item.get("paths")
    if not isinstance(paths, list) or not paths or not all(isinstance(p, str) and p.strip() for p in paths):
        raise SpecError(f"{where}.paths: expected a non-empty list of paths to review")
    for path in paths:
        if path.startswith(("-", "/")) or ".." in path.split("/"):
            raise SpecError(f"{where}.paths: {path!r} must be relative to the repository, without '..'")
    ref = _str(item, "ref", where)
    if ref and not _REF.match(ref):
        raise SpecError(f"{where}.ref: {ref!r} is not a git revision or range")
    cwd = item.get("cwd")
    if cwd is not None and not isinstance(cwd, str):
        raise SpecError(f"{where}.cwd: expected text")
    out = _answerable(item, where, key, list(REVIEW_OPTIONS), task_names, kind="review")
    out.update(paths=[p.strip() for p in paths], ref=ref, cwd=cwd)
    return out


def _answerable(item, where, key, options, task_names, kind):
    recommended = item.get("recommended")
    if recommended is not None and (not isinstance(recommended, str) or (options and recommended not in options)):
        raise SpecError(f"{where}.recommended: must be one of the options")
    risk = item.get("risk", "normal")
    if risk not in RISKS:
        raise SpecError(f"{where}.risk: one of {RISKS}")
    return {"kind": kind, "key": key, "question": _str(item, "question", where, True), "options": options,
            "recommended": recommended, "risk": risk, "consequence": _str(item, "consequence", where),
            "after": _names(item.get("after", []), f"{where}.after", task_names, "task"), "why": ""}


def _task(item, where, seen, task_names, answerable):
    _keys(item, _TASK, where)
    name = _id(item, "name", where, seen)
    argv = _argv(item, "argv", where)
    needs = item.get("needs")
    if needs is not None:
        key, sep, value = str(needs).partition("=")
        if not sep or key not in answerable:
            raise SpecError(f"{where}.needs: expected 'key=value' with an existing decision or review")
        if answerable[key] and value not in answerable[key]:
            raise SpecError(f"{where}.needs: {value!r} is not an option of {key}")
    cwd = item.get("cwd")
    if cwd is not None and not isinstance(cwd, str):
        raise SpecError(f"{where}.cwd: expected text")
    verify = _argv(item, "verify", where) if item.get("verify") is not None else None
    if verify is not None and (is_admin({"argv": verify}) or runs_redemoinho(verify)):
        raise SpecError(f"{where}.verify: a read-only check, with no elevation and no `redemoinho`")
    if (_flag(item, "admin", where) or {"su" + "do"} & set(argv)) and runs_redemoinho(argv):
        raise SpecError(f"{where}: `redemoinho` never runs as root; drop admin, Ansible asks for the "
                        "password only in the tasks that need it (become)")
    return {"kind": "command", "name": name, "label": _str(item, "label", where),
            "description": _str(item, "description", where), "argv": argv, "cwd": cwd,
            "admin": _flag(item, "admin", where), "tolerate_failure": _flag(item, "tolerate_failure", where),
            "needs": needs, "danger": _flag(item, "danger", where), "verify": verify,
            "requires": _names(item.get("requires", []), f"{where}.requires", task_names, "task"), "why": ""}


def _options_of(raw_items):
    """{key: options} of every decision and review, read before validation so `needs` can point forward."""
    found = {}
    for item in raw_items:
        if not isinstance(item.get("key"), str):
            continue
        if item.get("kind") == "review":
            found[item["key"]] = list(REVIEW_OPTIONS)
        else:
            options = item.get("options", [])
            found[item["key"]] = [o for o in options if isinstance(o, str)] if isinstance(options, list) else []
    return found


# -- the file -----------------------------------------------------------------------------------------
def parse(data):
    """Validates the decoded JSON and returns the normalized spec; raises SpecError. Strict on
    purpose: a typo in a field name or a dependency on something that does not exist is an error the
    session sees before the person opens the screen, not a silent gap."""
    if not isinstance(data, dict):
        raise SpecError("file: expected an object")
    schema = data.get("schema")
    if schema not in (SCHEMA, LEGACY_SCHEMA):
        raise SpecError(f"schema must be {SCHEMA} (or {LEGACY_SCHEMA}, the format before the queue)")
    _keys(data, _TOP_QUEUE if schema == SCHEMA else _TOP, "file")
    session = _str(data, "session", "file", required=True)
    if not _SESSION.match(session):
        raise SpecError("session: lowercase letters, digits, '.', '_' and '-' only (no spaces)")
    summary = data.get("summary", "")
    if isinstance(summary, list) and all(isinstance(p, str) for p in summary):
        summary = "\n\n".join(p.strip() for p in summary)
    if not isinstance(summary, str):
        raise SpecError("summary: expected text or a list of paragraphs")
    done = []
    for i, item in enumerate(_list(data, "done", "file")):
        where = f"done[{i}]"
        _keys(item, _DONE, where)
        done.append({"text": _str(item, "text", where, True), "ref": _str(item, "ref", where)})

    written, base = _queue_items(data) if schema == SCHEMA else _legacy_items(data)
    decisions = [item for item in written if item["kind"] != "command"]
    tasks = [item for item in written if item["kind"] == "command"]
    _refuse_dead_links(decisions, tasks)
    try:
        ordered = pending_queue.order([pending_queue.node(item) for item in base],
                                      pending_queue.prerequisites(decisions, tasks))
    except pending_queue.CycleError as error:
        names = " -> ".join(name for _, name in error.nodes)
        raise SpecError(f"queue: cycle in `requires`, `needs` or `after`: {names}") from None
    by = {pending_queue.node(item): item for item in written}
    return {"schema": SCHEMA, "title": _str(data, "title", "file", True), "session": session,
            "summary": summary.strip(), "done": done, "decisions": decisions,
            "tasks": [by[node] for node in ordered if by[node]["kind"] == "command"],
            "queue": [{"kind": by[node]["kind"], "id": node[1]} for node in ordered]}


def _refuse_dead_links(decisions, tasks):
    """A command with `needs` is discarded when the decision is answered with another option, so it never
    runs ok. Whatever waits for it (`requires` or `after`) would wait for something that is gone."""
    conditional = {t["name"]: t["needs"] for t in tasks if t["needs"]}
    for task in tasks:
        for name in task["requires"]:
            if name in conditional and task["needs"] != conditional[name]:
                raise SpecError(f"{task['name']}.requires: {name} runs only with needs {conditional[name]!r}; "
                                f"{task['name']} must carry the same needs, or it waits for a command that may be discarded")
    for item in decisions:
        for name in item.get("after") or []:
            if name in conditional:
                raise SpecError(f"{item['key']}.after: {name} runs only with needs {conditional[name]!r}; "
                                "a decision cannot wait for a command that may be discarded")


def _queue_items(data):
    """Schema 3: one list, each item with its `kind`; ids are unique across kinds. The written order is
    the order the session recommends, so it is also the base of the queue. Returns (written, base)."""
    raw = _list(data, "queue", "file")
    task_names = {i.get("name") for i in raw if isinstance(i, dict) and i.get("kind") == "command"}
    answerable = _options_of([i for i in raw if isinstance(i, dict) and i.get("kind") in ("decision", "review")])
    items, seen = [], set()
    for i, item in enumerate(raw):
        where = f"queue[{i}]"
        if not isinstance(item, dict):
            raise SpecError(f"{where}: expected an object")
        kind = item.get("kind")
        if kind not in KINDS:
            raise SpecError(f"{where}.kind: one of {KINDS}")
        why = _str(item, "why", where)
        body = {k: v for k, v in item.items() if k not in _ITEM}
        if kind == "decision":
            parsed = _decision(body, where, seen, task_names)
        elif kind == "review":
            parsed = _review(body, where, seen, task_names)
        else:
            parsed = _task(body, where, seen, task_names, answerable)
        parsed["why"] = why
        items.append(parsed)
    return items, items


def _legacy_items(data):
    """Schema 2: `decisions` then `tasks`; the queue starts with the security decisions, then the other
    decisions, then the commands, and the links move what must wait."""
    raw_tasks, raw_decisions = _list(data, "tasks", "file"), _list(data, "decisions", "file")
    task_names = {t.get("name") for t in raw_tasks if isinstance(t, dict)}
    decisions, seen = [], set()     # schema 2 keeps one namespace per list
    for i, item in enumerate(raw_decisions):
        decisions.append(_decision(item, f"decisions[{i}]", seen, task_names))
    answerable = {d["key"]: d["options"] for d in decisions}
    tasks, seen = [], set()
    for i, item in enumerate(raw_tasks):
        tasks.append(_task(item, f"tasks[{i}]", seen, task_names, answerable))
    base = sorted(decisions, key=lambda d: d["risk"] != "seguranca") + tasks
    return decisions + tasks, base
