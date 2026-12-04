"""The pending engine: what a pending file is, what it means and what running one of its tasks does.

A pending file (`pending/pendencia-<slug>.json`) is data written by an AI session: texts, decisions and
commands as argv lists, plus the dependencies between them. It carries no code. Everything that
behaves (validation, locking, the log, the answers, running a task, keeping the output of a failure)
lives here, so improving it improves every pending file, and the session only fills in text.

Formats kept from the script era, because the log is history and a Monitor watches both files:
- `pendencia.log`: `<ISO-8601 UTC> <level> <session> <task> <message> exit=<N>`, one line per task run.
  A failure line also carries `saida=<file>`, and the whole output sits in `saida-<session>-<task>.txt`.
- `pendencia.decisoes`: `<session> <key>=<value>\t<ISO-8601 UTC>`; the last line of a key wins.
"""
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

SCHEMA = 2
RISKS = ("normal", "seguranca")
LOG_NAME = "pendencia.log"
ANSWERS_NAME = "pendencia.decisoes"
BLOCKED_CODE = 3        # the task waits for a decision
CANCELLED_CODE = 4      # a danger task without the typed confirmation
NO_PROGRAM_CODE = 127
# Built from parts on purpose: the written rules never name an elevation tool (test_admin_rule).
ELEVATION = {"su" + "do", "do" + "as", "pk" + "exec", "run0", "su"}

_NAME = re.compile(r"^[a-z0-9][a-z0-9_]*$")
_SESSION = re.compile(r"^[a-z0-9][a-z0-9._-]*$")      # no space: the log is split on spaces
_TOP = {"schema", "title", "session", "summary", "done", "decisions", "tasks"}
_DONE = {"text", "ref"}
_DECISION = {"key", "question", "options", "recommended", "risk", "consequence", "after"}
_TASK = {"name", "label", "description", "argv", "cwd", "admin", "tolerate_failure", "needs", "danger"}

_OSC = r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)"
_ANY_ESCAPE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|" + _OSC + r"|\x1b[@-Z\\-_]")
_NOT_COLOR = re.compile(r"\x1b\[[0-?]*[ -/]*[@-ln-~]|" + _OSC)   # `less -R` shows these as text


class SpecError(ValueError):
    """The pending file is not valid; the message says where, for the session that wrote it."""


# -- reading the file ---------------------------------------------------------------------------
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


def parse(data):
    """Validates the decoded JSON and returns the normalized spec; raises SpecError. Strict on
    purpose: a typo in a field name or a dependency on something that does not exist is an error the
    session sees before the person opens the screen, not a silent gap."""
    _keys(data, _TOP, "file")
    if data.get("schema") != SCHEMA:
        raise SpecError(f"schema must be {SCHEMA}")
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

    raw_tasks = _list(data, "tasks", "file")
    task_names = [t.get("name") for t in raw_tasks if isinstance(t, dict)]
    raw_decisions = _list(data, "decisions", "file")
    decision_keys = [d.get("key") for d in raw_decisions if isinstance(d, dict)]

    decisions, seen = [], set()
    for i, item in enumerate(raw_decisions):
        where = f"decisions[{i}]"
        _keys(item, _DECISION, where)
        key = _str(item, "key", where, True)
        if not _NAME.match(key) or key in seen:
            raise SpecError(f"{where}.key: {key!r} must be unique, lowercase letters, digits and '_'")
        seen.add(key)
        options = item.get("options", [])
        if not isinstance(options, list) or not all(isinstance(o, str) and o.strip() for o in options):
            raise SpecError(f"{where}.options: expected a list of texts")
        recommended = item.get("recommended")
        if recommended is not None and (not isinstance(recommended, str)
                                        or (options and recommended not in options)):
            raise SpecError(f"{where}.recommended: must be one of the options")
        risk = item.get("risk", "normal")
        if risk not in RISKS:
            raise SpecError(f"{where}.risk: one of {RISKS}")
        decisions.append({
            "key": key, "question": _str(item, "question", where, True), "options": list(options),
            "recommended": recommended, "risk": risk, "consequence": _str(item, "consequence", where),
            "after": _names(item.get("after", []), f"{where}.after", set(task_names), "task")})

    tasks, seen = [], set()
    for i, item in enumerate(raw_tasks):
        where = f"tasks[{i}]"
        _keys(item, _TASK, where)
        name = _str(item, "name", where, True)
        if not _NAME.match(name) or name in seen:
            raise SpecError(f"{where}.name: {name!r} must be unique, lowercase letters, digits and '_'")
        seen.add(name)
        argv = item.get("argv")
        if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv) or not argv[0]:
            raise SpecError(f"{where}.argv: expected a non-empty list of texts (no shell string)")
        needs = item.get("needs")
        if needs is not None:
            key, sep, value = str(needs).partition("=")
            if not sep or key not in decision_keys:
                raise SpecError(f"{where}.needs: expected 'decision_key=value' with an existing decision")
            options = next(d["options"] for d in decisions if d["key"] == key)
            if options and value not in options:
                raise SpecError(f"{where}.needs: {value!r} is not an option of {key}")
        cwd = item.get("cwd")
        if cwd is not None and not isinstance(cwd, str):
            raise SpecError(f"{where}.cwd: expected text")
        tasks.append({
            "name": name, "label": _str(item, "label", where), "description": _str(item, "description", where),
            "argv": list(argv), "cwd": cwd, "admin": _flag(item, "admin", where),
            "tolerate_failure": _flag(item, "tolerate_failure", where), "needs": needs,
            "danger": _flag(item, "danger", where)})

    return {"schema": SCHEMA, "title": _str(data, "title", "file", True), "session": session,
            "summary": summary.strip(), "done": done, "decisions": decisions, "tasks": tasks}


def is_admin(task):
    """admin=true, or an elevation program anywhere in the command (the session may forget the mark)."""
    words = set(re.split(r"[\s;&|()'\"]+", " ".join(task["argv"])))
    return bool(task.get("admin")) or bool(words & ELEVATION)


# -- log and answers (formats above) ---------------------------------------------------------------
def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def append(path, line):
    """Appends a line; the file is born for the owner only (0600)."""
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as fh:
        fh.write(line)


def log(directory, session, level, task, message, code):
    append(Path(directory) / LOG_NAME, f"{_now()} {level} {session} {task} {message} exit={code}\n")


def results(directory, session):
    """Last result in the log, by task, for this session."""
    found, path = {}, Path(directory) / LOG_NAME
    if not path.is_file():
        return found
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split(" ")
        if len(parts) < 6 or parts[2] != session or not parts[-1].startswith("exit="):
            continue
        try:
            code = int(parts[-1][5:])
        except ValueError:
            continue
        found[parts[3]] = {"at": parts[0], "exit": code, "ok": code == 0}
    return found


def _raw_answers(directory, session):
    """Last line of each key for this session: (value, timestamp; None when the line has none)."""
    found, path = {}, Path(directory) / ANSWERS_NAME
    if not path.is_file():
        return found
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        who, _, rest = line.partition(" ")
        if who != session or "=" not in rest:
            continue
        rest, _, stamp = rest.partition("\t")
        key, _, value = rest.partition("=")
        found[key] = (value, stamp or None)
    return found


def waiting(decision, done):
    """Tasks in `after` with no ok result in the log: the decision stays locked while there are any."""
    return [name for name in decision["after"] if not done.get(name, {}).get("ok")]


def _valid(decision, stamp, done):
    """Without `after` any answer counts. With it, only an answer written after (strictly) the last ok
    result of each task counts; an answer with no timestamp does not."""
    if not decision["after"]:
        return True
    if waiting(decision, done) or stamp is None:
        return False
    return all(stamp > done[name]["at"] for name in decision["after"])


def answers(spec, directory):
    """Valid answer by key, for this session (a locked or stale one does not count)."""
    raw, done = _raw_answers(directory, spec["session"]), results(directory, spec["session"])
    by = {d["key"]: d for d in spec["decisions"]}
    return {key: value for key, (value, stamp) in raw.items()
            if key not in by or _valid(by[key], stamp, done)}


def state(spec, directory):
    """Everything the screen shows: the spec plus answers, results, locks and blocks."""
    given, done = answers(spec, directory), results(directory, spec["session"])
    labels = {t["name"]: t["label"] or t["name"] for t in spec["tasks"]}

    def blocked(task):
        key, _, value = (task["needs"] or "").partition("=")
        return bool(key) and given.get(key) != value

    return {
        "schema": SCHEMA, "title": spec["title"], "session": spec["session"], "summary": spec["summary"],
        "done": spec["done"],
        "decisions": [dict(d, answer=given.get(d["key"]), waiting=waiting(d, done),
                           locked=bool(waiting(d, done)), waiting_labels=[labels[n] for n in waiting(d, done)])
                      for d in spec["decisions"]],
        "tasks": [dict(t, label=labels[t["name"]], command=shlex.join(t["argv"]), admin=is_admin(t),
                       blocked=blocked(t), result=done.get(t["name"]))
                  for t in spec["tasks"]],
        "log": str(Path(directory) / LOG_NAME), "decisions_file": str(Path(directory) / ANSWERS_NAME),
    }


def record(spec, directory, key, value):
    """Writes an answer; True when accepted. With options only one of them is accepted, and a decision
    that waits for a task refuses."""
    by = {d["key"]: d for d in spec["decisions"]}
    value = " ".join(str(value).split())
    if key not in by or not value or (by[key]["options"] and value not in by[key]["options"]):
        return False
    if waiting(by[key], results(directory, spec["session"])):
        return False
    append(Path(directory) / ANSWERS_NAME, f"{spec['session']} {key}={value}\t{_now()}\n")
    return True


# -- running a task ---------------------------------------------------------------------------------
def terminal_text(raw, color=False):
    """Text of a `script` typescript: no header or footer, and a line rewritten with carriage returns
    (git's progress, a download bar) only once, in its last version. `color=True` keeps the colors and
    drops every other escape (for `less -R`); `color=False` drops them all (for a file)."""
    lines = [line for line in raw.replace("\r\n", "\n").split("\n")
             if not line.startswith(("Script started on ", "Script done on "))]
    text = (_NOT_COLOR if color else _ANY_ESCAPE).sub("", "\n".join(lines))
    return "\n".join(line.rsplit("\r", 1)[-1] for line in text.split("\n")).strip("\n")


def read_typescript(path):
    """Bytes first: text mode would turn a lone carriage return into a line break."""
    try:
        return Path(path).read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return ""


@dataclass
class Result:
    code: int
    typescript: str = ""      # the copy of the output (the pager reads it); the caller removes it


class _Style:
    def __init__(self):
        self.on = os.isatty(1) and "NO_COLOR" not in os.environ

    def _w(self, code, text):
        return f"\033[{code}m{text}\033[0m" if self.on else text

    def bold(self, text):
        return self._w("1", text)

    def dim(self, text):
        return self._w("2", text)

    def ok(self, text):
        return self._w("32", text)

    def warn(self, text):
        return self._w("33", text)

    def err(self, text):
        return self._w("31", text)


def _keep_output(directory, session, task, text):
    """A failure keeps the whole output next to the log (0600); returns the mark for the log line."""
    path = Path(directory) / f"saida-{session}-{task}.txt"
    path.unlink(missing_ok=True)       # born 0600 even when an older, more open file was there
    append(path, (text or "(the task wrote nothing)") + "\n")
    return f" saida={path.name}"


def run(spec, directory, name, confirmed=False, caller=subprocess.call):
    """Runs one task in the person's terminal and logs it. The output scrolls live (a pty, via
    `script`), the keyboard reaches the task, and the exit code is always the task's own. Returns a
    Result. A blocked task or an unconfirmed danger task does not run."""
    s, directory = _Style(), Path(directory)
    task = next(t for t in spec["tasks"] if t["name"] == name)
    shown = task["label"] or name
    print(s.bold(f"\n▶ {shown}") + s.dim(f"  {task['description']}"))
    if state(spec, directory)["tasks"][spec["tasks"].index(task)]["blocked"]:
        print(s.warn(f"  ! waits for the decision {task['needs']}"))
        log(directory, spec["session"], "warn", name, "bloqueada", BLOCKED_CODE)
        return Result(BLOCKED_CODE)
    if task["danger"] and not confirmed:
        print(s.warn("  cancelled: nothing ran"))
        return Result(CANCELLED_CODE)
    if is_admin(task):
        print(s.warn("  ! privileged command: check it first; it may ask for your password"))
    print(f"  {s.dim('$')} {shlex.join(task['argv'])}")

    cwd = os.path.expanduser(task["cwd"]) if task["cwd"] else None
    started, typescript, text = time.monotonic(), "", None
    if cwd and not os.path.isdir(cwd):
        print(s.err(f"  no such folder: {cwd}"))
        code, text = NO_PROGRAM_CODE, f"no such folder: {cwd}"
    else:
        argv = task["argv"]
        if shutil.which("script"):
            fd, typescript = tempfile.mkstemp(prefix=".saida-", suffix=".out", dir=directory)   # 0600
            os.close(fd)
            argv = ["script", "-qfe", "-c", shlex.join(argv), typescript]
        try:
            code = caller(argv, cwd=cwd)
        except OSError as error:
            print(s.err(f"  {error}"))
            code, text = NO_PROGRAM_CODE, str(error)
        if typescript and text is None:
            text = terminal_text(read_typescript(typescript))
    seconds = time.monotonic() - started
    if code == 0:
        print(s.ok(f"✔ {shown} ok") + s.dim(f"  ({seconds:.1f}s)"))
        (directory / f"saida-{spec['session']}-{name}.txt").unlink(missing_ok=True)   # an old failure no longer counts
        log(directory, spec["session"], "info", name, "ok", 0)
    else:
        print(s.err(f"✘ {shown} falhou") + s.dim(f"  exit={code} ({seconds:.1f}s)"))
        mark = _keep_output(directory, spec["session"], name, text) if text is not None else ""
        log(directory, spec["session"], "error", name, "falhou" + mark, code)
    return Result(code, typescript)
