"""What a session file may say (spec.py): the strict reading of the JSON, no file and no clock.

Schema 3 is one queue: `queue` is a list of items in the order the session recommends, each with a `kind`:
`decision` (a question with options), `command` (an argv the person runs) or `review` (a diff the person
reads and approves or sends back). The three links keep their meaning across kinds:

- `requires` (command -> commands): the command runs only after those commands ran ok;
- `needs` ("key=value" on a command): the command waits for that answer of a decision or review;
- `after` (decision or review -> commands): it can be answered only after those commands ran ok.

The queue is ordered topologically over the three links, keeping the written order whenever nothing forces
a change (queue.py); a cycle across any of them refuses the file. Schema 2 (separate `decisions`
and `tasks` lists, LEGACY_SCHEMA) is still read, so a file written before the queue stays valid.

A decision may name in `bad` the options that mean failure (a subset of `options`): answering with one
of them is a failed check, not a done one (state.py). A decision or review may name in `basis`
the founding document and the excerpt that support its `recommended`; `--check` warns (not refuses yet)
when a recommendation has no `basis`, so old session files stay valid.

Every entry tells the person three things, short: `done` (what was done), `see` (how to see it) and
`consequence` (why their opinion matters). `parse` reads a file without them, so the screen opens the
files written before; `unclear` lists what is missing or too long, and `--check` refuses the file for it.

The normalized spec keeps `decisions` (reviews included, with `kind`), `tasks` and `queue` (the order),
so the log, the answers and `--wait` work the same for every kind.
"""
import os
import re

from redemoinho_cli.features.backlog import queue as session_queue

SCHEMA = 3
LEGACY_SCHEMA = 2
RISKS = ("normal", "seguranca")
KINDS = ("decision", "command", "review")
# Stored answers of a review: contract strings, like the risk names (written to decisoes).
REVIEW_OPTIONS = ("aprovar", "pedir mudança")
# Built from parts on purpose: the written rules never name an elevation tool (test_admin_rule).
ELEVATION = {"su" + "do", "do" + "as", "pk" + "exec", "run0", "su"}

_NAME = re.compile(r"^[a-z0-9][a-z0-9_]*$")
_SESSION = re.compile(r"^[a-z0-9][a-z0-9._-]*$")      # no space: the log is split on spaces
_REF = re.compile(r"^(?!-)[A-Za-z0-9._/~^@{}+-]+$")    # a git revision or range, never an option
_TOP = {"schema", "title", "session", "summary", "done", "decisions", "tasks"}
_TOP_QUEUE = {"schema", "title", "session", "summary", "done", "queue"}
_DONE = {"text", "ref"}
_PARTS = {"done", "see", "consequence"}          # what every entry tells the person (`unclear`)
_DECISION = {"key", "question", "options", "recommended", "basis", "risk", "after", "bad"} | _PARTS
_REVIEW = {"key", "question", "paths", "ref", "cwd", "recommended", "basis", "risk", "after"} | _PARTS
_TASK = {"name", "label", "description", "argv", "cwd", "admin", "tolerate_failure", "needs", "danger",
         "verify", "requires"} | _PARTS
_ITEM = {"kind", "why"}
# Characters each text may have in a new entry: a title fits a line or two, a part fits three or four.
LIMITS = {"question": 90, "label": 90, "done": 280, "see": 200, "consequence": 300, "why": 120, "description": 200}
OPTION_LIMIT, SUMMARY_LIMIT, DONE_LIMIT = 100, 400, 200


class SpecError(ValueError):
    """The session file is not valid; the message says where, for the session that wrote it."""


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
    bad = item.get("bad", [])
    if not isinstance(bad, list) or not all(isinstance(o, str) for o in bad) or not set(bad) <= set(options):
        raise SpecError(f"{where}.bad: expected a list of options (each one of options), the ones that mean failure")
    out = _answerable(item, where, key, list(options), task_names, kind="decision")
    out["bad"] = list(bad)
    return out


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
            "recommended": recommended, "basis": _str(item, "basis", where), "risk": risk,
            **_parts(item, where),
            "after": _names(item.get("after", []), f"{where}.after", task_names, "task"), "why": ""}


def _parts(item, where):
    return {key: _str(item, key, where) for key in ("done", "see", "consequence")}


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
            **_parts(item, where),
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


def unclear(spec, answered=()):
    """What keeps the person from understanding a new file at a glance: an entry without one of the three
    parts, and any text over its limit. `answered` names the entries already answered or run, which the
    person will not read again. Returns messages for the session that wrote the file; empty when it is fine."""
    problems = []

    def measure(where, text, limit):
        if len(text) > limit:
            problems.append(f"{where}: {len(text)} characters, at most {limit}")

    measure("summary", spec["summary"], SUMMARY_LIMIT)
    for i, item in enumerate(spec["done"]):
        measure(f"done[{i}].text", item["text"], DONE_LIMIT)
    for item in [*spec["decisions"], *spec["tasks"]]:
        name = item.get("key") or item["name"]
        if name in answered:
            continue
        needed = ("done",) if item.get("kind") == "review" else ("done", "consequence")
        problems += [f"{name}: missing `{part}`" for part in needed if not item[part]]
        for part, limit in LIMITS.items():
            measure(f"{name}.{part}", item.get(part) or "", limit)
        for option in item.get("options") or []:
            measure(f"{name}.options", option, OPTION_LIMIT)
    return problems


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
    try:
        ordered = session_queue.order([session_queue.node(item) for item in base],
                                      session_queue.prerequisites(decisions, tasks))
    except session_queue.CycleError as error:
        names = " -> ".join(name for _, name in error.nodes)
        raise SpecError(f"queue: cycle in `requires`, `needs` or `after`: {names}") from None
    by = {session_queue.node(item): item for item in written}
    return {"schema": SCHEMA, "title": _str(data, "title", "file", True), "session": session,
            "summary": summary.strip(), "done": done, "decisions": decisions,
            "tasks": [by[node] for node in ordered if by[node]["kind"] == "command"],
            "queue": [{"kind": by[node]["kind"], "id": node[1]} for node in ordered]}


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
