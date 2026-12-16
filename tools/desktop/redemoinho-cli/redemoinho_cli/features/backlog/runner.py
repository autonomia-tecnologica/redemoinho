"""The session engine: what a session file is, what it means and what running one of its tasks does.

A session file (`backlog/sessao-<slug>.json`) is data written by an AI session: texts, decisions and
commands as argv lists, plus the dependencies between them. It carries no code. Everything that
behaves (validation, locking, the log, the answers, running a task, keeping the output of every run)
lives here, so improving it improves every session file, and the session only fills in text. What the
file may say (schema 3, the single queue, and schema 2) is read by `spec.py`; the order of the
queue comes from `queue.py`.

Formats kept from the script era, because the log is history and a Monitor watches both files:
- `sessoes.log`: `<ISO-8601 UTC> <level> <session> <task> <message> exit=<N>`, one line per task run.
  A line of a captured run also carries `saida=<file>`, and the whole output sits in
  `saida-<session>-<task>.txt` (or `saida-<session>-<task>-verify.txt` for a failed `verify`).
- `decisoes`: `<session> <key>=<value>\t<ISO-8601 UTC>`; the last line of a key wins. An open
  answer (a text that is not one of the options, see `record`) adds a third column: `\taberta`.
"""
import calendar
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from redemoinho_cli.features.backlog.spec import (  # noqa: F401  (the format lives there; re-exported for the engine's callers)
    ELEVATION, LEGACY_SCHEMA, REVIEW_OPTIONS, RISKS, SCHEMA, SpecError, is_admin, parse, runs_redemoinho, unclear,
)

LOG_NAME = "sessoes.log"
ANSWERS_NAME = "decisoes"
BLOCKED_CODE = 3        # the task waits for a decision
CANCELLED_CODE = 4      # a danger task without the typed confirmation
NO_PROGRAM_CODE = 127
OPEN_ANSWER_MAX = 20000   # characters of an open answer (a text typed instead of an option)
OPEN_MARK = "aberta"    # third column of an open answer in decisoes
# Read-only git, whatever the repository's config says: no external diff, no textconv, no fsmonitor hook.
GIT_SAFE = ["git", "-c", "core.fsmonitor=false", "--no-pager"]

_OSC = r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)"
_ANY_ESCAPE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|" + _OSC + r"|\x1b[@-Z\\-_]")
_NOT_COLOR = re.compile(r"\x1b\[[0-?]*[ -/]*[@-ln-~]|" + _OSC)   # `less -R` shows these as text


def elevated_argv(task):
    """argv to run: an admin task with no elevation program in it gets the person's, unless already root.

    The session never writes the elevation program (the written harness does not name it), so the
    screen adds it; the person sees the full command in the confirmation and types the password.
    """
    argv = list(task["argv"])
    words = set(re.split(r"[\s;&|()'\"]+", " ".join(argv)))
    if task.get("admin") and not words & ELEVATION and os.geteuid() != 0:
        return ["su" + "do"] + argv
    return argv


# -- log and answers (formats above) ---------------------------------------------------------------
def drop_typed_ahead():
    """Throws away keys typed before the task starts (the Enter that confirmed it, for one), so a password
    prompt does not read them as an empty password. Only on a terminal; never raises."""
    try:
        if os.isatty(0):
            import termios
            termios.tcflush(0, termios.TCIFLUSH)
    except (OSError, ImportError, ValueError):
        pass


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
    """Last result in the log, by task, for this sessions."""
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
        message = parts[4:-1]
        verify = (message[1] == "ok") if message[:1] == ["verify"] and len(message) > 1 else None
        found[parts[3]] = {"at": parts[0], "exit": code, "ok": code == 0, "verify": verify}
    return found


# -- discard and activity (the person drops a session; nothing is dated in a document) -----------------
DISCARD_TASK = "-"            # not a valid task name, so it never mixes with a task's result
DISCARD_WORD = "descartada"


def outputs(directory, session):
    """The saved outputs of the session's tasks (`saida-<session>-*.txt`), verify files included."""
    return sorted(Path(directory).glob(f"saida-{session}-*.txt"))


def discard(directory, session, files):
    """Writes the `descartada` line, then removes `files` (the session's JSON and its saved outputs).
    The log and the answers stay as history. The line comes first, so a `--wait` that sees the file gone
    also sees why."""
    log(directory, session, "info", DISCARD_TASK, DISCARD_WORD, 0)
    removed = []
    for path in files:
        try:
            os.unlink(path)
            removed.append(Path(path))
        except FileNotFoundError:
            continue
    return removed


def _stamp(text):
    """Epoch seconds of a log timestamp (`2026-12-02T14:03:11Z`), or None when it is not one."""
    try:
        return float(calendar.timegm(time.strptime(text, "%Y-%m-%dT%H:%M:%SZ")))
    except ValueError:
        return None


def discarded_since(directory, session, since=0.0):
    """True when the log says the person discarded `session` at or after `since` (epoch seconds)."""
    path = Path(directory) / LOG_NAME
    if not path.is_file():
        return False
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split(" ")
        if len(parts) > 4 and parts[2] == session and parts[3] == DISCARD_TASK and parts[4] == DISCARD_WORD:
            when = _stamp(parts[0])
            if when is not None and when >= int(since):
                return True
    return False


def last_activity(directory, session, path):
    """Epoch seconds of the last sign of life of a session: the JSON's mtime, its last log line or its
    last answer, whichever is newest. Computed when asked; nothing is written."""
    marks = []
    try:
        marks.append(os.stat(path).st_mtime)
    except OSError:
        pass
    for name, column in ((LOG_NAME, 2), (ANSWERS_NAME, None)):
        file = Path(directory) / name
        if not file.is_file():
            continue
        for line in file.read_text(encoding="utf-8", errors="replace").splitlines():
            if column is not None:
                parts = line.split(" ")
                if len(parts) > column and parts[column] == session:
                    marks.append(_stamp(parts[0]) or 0.0)
            elif line.split(" ", 1)[0] == session and "\t" in line:
                marks.append(_stamp(line.split("\t")[1].strip()) or 0.0)
    return max(marks) if marks else 0.0


def failure_mark(directory, session, task):
    """The `saida=<file>` token of the task's last failure in the log ('' when there is none)."""
    path = Path(directory) / LOG_NAME
    if not path.is_file():
        return ""
    for line in reversed(path.read_text(encoding="utf-8", errors="replace").splitlines()):
        parts = line.split(" ")
        if len(parts) > 3 and parts[1] == "error" and parts[2] == session and parts[3] == task:
            return next((p[len("saida="):] for p in parts if p.startswith("saida=")), "")
    return ""


def _raw_answers(directory, session):
    """Last line of each key for this session: (value, timestamp; None when the line has none, open?)."""
    found, path = {}, Path(directory) / ANSWERS_NAME
    if not path.is_file():
        return found
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        who, _, rest = line.partition(" ")
        if who != session or "=" not in rest:
            continue
        rest, _, tail = rest.partition("\t")
        stamp, _, mark = tail.partition("\t")
        key, _, value = rest.partition("=")
        found[key] = (value, stamp or None, mark.strip() == OPEN_MARK)
    return found


def dead_tasks(spec, given):
    """Names of commands that can never run: `needs` an answer other than the one given, or `requires` a
    command that cannot run. Nothing waits for them (the screen hides them, see session_state.discarded)."""
    dead = {t["name"] for t in spec["tasks"]
            if t["needs"] and given.get(t["needs"].partition("=")[0]) not in (None, t["needs"].partition("=")[2])}
    while True:
        more = {t["name"] for t in spec["tasks"] if t["name"] not in dead and dead & set(t["requires"])}
        if not more:
            return dead
        dead |= more


def waiting(decision, done, dead=()):
    """Tasks in `after` with no ok result in the log: the decision stays locked while there are any.
    A command in `dead` is not waited for: it will never have a result."""
    return [name for name in decision["after"] if name not in dead and not done.get(name, {}).get("ok")]


def _valid(decision, stamp, done, dead=()):
    """Without `after` any answer counts. With it, only an answer written after (strictly) the last ok
    result of each task counts; an answer with no timestamp does not."""
    if not decision["after"]:
        return True
    if waiting(decision, done, dead) or stamp is None:
        return False
    return all(stamp > done[name]["at"] for name in decision["after"] if name not in dead)


def _settle(spec, directory):
    """(valid answers by key, the keys whose valid answer is open). Which commands are dead depends on the
    answers and which answers count depends on the dead ones, so it settles by repeating until nothing
    changes."""
    raw, done = _raw_answers(directory, spec["session"]), results(directory, spec["session"])
    by = {d["key"]: d for d in spec["decisions"]}
    dead, valid = set(), {}
    for _ in range(len(spec["tasks"]) + 2):
        valid = {key: (value, opened) for key, (value, stamp, opened) in raw.items()
                 if key not in by or _valid(by[key], stamp, done, dead)}
        now = dead_tasks(spec, {key: value for key, (value, _) in valid.items()})
        if now == dead:
            break
        dead = now
    return {key: value for key, (value, _) in valid.items()}, {key for key, (_, opened) in valid.items() if opened}


def answers(spec, directory):
    """Valid answer by key, for this session (a locked or stale one does not count)."""
    return _settle(spec, directory)[0]


def state(spec, directory):
    """Everything the screen shows: the spec plus answers, results, locks and blocks."""
    given, opened = _settle(spec, directory)
    done = results(directory, spec["session"])
    dead = dead_tasks(spec, given)
    labels = {t["name"]: t["label"] or t["name"] for t in spec["tasks"]}

    def satisfied(name):
        result = done.get(name)
        return bool(result) and (result["ok"] or by_name[name]["tolerate_failure"])

    by_name = {t["name"]: t for t in spec["tasks"]}

    def blocked(task):
        key, _, value = (task["needs"] or "").partition("=")
        return (bool(key) and given.get(key) != value) or bool(first_open(task))

    def first_open(task):
        return [n for n in task["requires"] if not satisfied(n)]

    return {
        "schema": SCHEMA, "title": spec["title"], "session": spec["session"], "summary": spec["summary"],
        "done": spec["done"],
        "queue": [dict(q) for q in spec.get("queue", [])],
        "decisions": [dict(d, answer=given.get(d["key"]), answer_open=d["key"] in opened,
                           waiting=waiting(d, done, dead),
                           locked=bool(waiting(d, done, dead)),
                           waiting_labels=[labels[n] for n in waiting(d, done, dead)])
                      for d in spec["decisions"]],
        "tasks": [dict(t, label=labels[t["name"]], command=shlex.join(t["argv"]), admin=is_admin(t),
                       blocked=blocked(t), waiting_tasks=first_open(t), result=done.get(t["name"]))
                  for t in spec["tasks"]],
        "log": str(Path(directory) / LOG_NAME), "decisions_file": str(Path(directory) / ANSWERS_NAME),
    }


def record(spec, directory, key, value):
    """Writes an answer; True when accepted. A decision with options takes one of them, or any other text
    as an open answer (at most OPEN_ANSWER_MAX characters), marked `aberta` in the file. A decision that
    waits for a task refuses."""
    by = {d["key"]: d for d in spec["decisions"]}
    value = " ".join(str(value).split())
    if key not in by or not value:
        return False
    opened = bool(by[key]["options"]) and value not in by[key]["options"]
    if opened and len(value) > OPEN_ANSWER_MAX:
        return False
    if waiting(by[key], results(directory, spec["session"]), dead_tasks(spec, answers(spec, directory))):
        return False
    mark = f"\t{OPEN_MARK}" if opened else ""
    append(Path(directory) / ANSWERS_NAME, f"{spec['session']} {key}={value}\t{_now()}{mark}\n")
    return True


# -- reviewing a diff --------------------------------------------------------------------------------
def review_folder(review, directory):
    """Where the review's git runs: its `cwd`, or the checkout root (the folder above `backlog/`)."""
    return os.path.expanduser(review["cwd"]) if review.get("cwd") else str(Path(directory).resolve().parent)


def review_commands(review):
    """The read-only git commands that show a review: the diff of `paths` against `ref` (or, without a
    ref, the uncommitted changes against HEAD). Built here from validated fields, never argv from the file."""
    diff = GIT_SAFE + ["diff", "--no-color", "--no-ext-diff", "--no-textconv"]
    return [diff + [review.get("ref") or "HEAD", "--", *review["paths"]]]


def review_diff(spec, directory, key, runner=subprocess.run):
    """Text of the review `key`: its diff and, without a ref, the new files not yet in git (shown whole).
    Read-only and captured; returns (text, folder). '' when nothing changed."""
    review = next(d for d in spec["decisions"] if d["key"] == key and d.get("kind") == "review")
    folder = review_folder(review, directory)
    chunks = [_capture(argv, folder, runner) for argv in review_commands(review)]
    if not review.get("ref"):
        listing = _capture(GIT_SAFE + ["ls-files", "--others", "--exclude-standard", "--", *review["paths"]],
                           folder, runner)
        for name in [line for line in listing.splitlines() if line.strip()]:
            chunks.append(_capture(GIT_SAFE + ["diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-index",
                                               "--", os.devnull, name], folder, runner))
    return "\n".join(chunk for chunk in chunks if chunk.strip()), folder


def _capture(argv, folder, runner):
    try:
        proc = runner(argv, cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=60)
    except (OSError, subprocess.SubprocessError) as error:
        return f"{shlex.join(argv)}: {error}"
    text = proc.stdout.decode("utf-8", errors="replace")
    if proc.returncode not in (0, 1):          # `diff --no-index` exits 1 when the files differ
        text += proc.stderr.decode("utf-8", errors="replace")
    return text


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


def err_text(text):
    """`text` in red on a terminal; plain otherwise (a pipe, NO_COLOR)."""
    return _Style().err(text)


def output_path(directory, session, task, verify=False):
    """The saved output of a task run (or of its verify): the single owner of the file name."""
    return Path(directory) / f"saida-{session}-{task}{'-verify' if verify else ''}.txt"


def _save_output(directory, session, task, text, verify=False):
    """Writes the whole output next to the log (0600), replacing an older one; returns the log mark."""
    path = output_path(directory, session, task, verify)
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
        print(s.warn(f"  ! waits for {task['needs'] or ', '.join(task['requires'])}"))
        log(directory, spec["session"], "warn", name, "bloqueada", BLOCKED_CODE)
        return Result(BLOCKED_CODE)
    if task["danger"] and not confirmed:
        print(s.warn("  cancelled: nothing ran"))
        return Result(CANCELLED_CODE)
    if is_admin(task):
        print(s.warn("  ! privileged command: check it first; it may ask for your password"))
    print(f"  {s.dim('$')} {shlex.join(elevated_argv(task))}")

    cwd = os.path.expanduser(task["cwd"]) if task["cwd"] else None
    started, typescript, text = time.monotonic(), "", None
    if cwd and not os.path.isdir(cwd):
        print(s.err(f"  no such folder: {cwd}"))
        code, text = NO_PROGRAM_CODE, f"no such folder: {cwd}"
    else:
        argv = elevated_argv(task)
        if shutil.which("script"):
            fd, typescript = tempfile.mkstemp(prefix=".saida-", suffix=".out", dir=directory)   # 0600
            os.close(fd)
            argv = ["script", "-qfe", "-c", shlex.join(argv), typescript]
        drop_typed_ahead()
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
        mark = _save_output(directory, spec["session"], name, text) if text is not None else ""
        log(directory, spec["session"], "info", name, "ok" + mark, 0)
        if task.get("verify"):
            vcode, vtext = _verify(s, task, cwd)
            if vcode != 0:
                vmark = _save_output(directory, spec["session"], name, vtext, verify=True)
                log(directory, spec["session"], "error", name, "verify falhou" + vmark, vcode)
                return Result(vcode, typescript)
            output_path(directory, spec["session"], name, verify=True).unlink(missing_ok=True)
            log(directory, spec["session"], "info", name, "verify ok", 0)
        return Result(0, typescript)
    print(s.err(f"✘ {shown} falhou") + s.dim(f"  exit={code} ({seconds:.1f}s)"))
    mark = _save_output(directory, spec["session"], name, text) if text is not None else ""
    log(directory, spec["session"], "error", name, "falhou" + mark, code)
    return Result(code, typescript)


def _verify(s, task, cwd):
    """The task's `verify` after it exited 0: a read-only check in the same folder, output captured
    (a failure saves it in its own file, not the task's). Returns (exit code, output)."""
    argv = list(task["verify"])
    print(f"  {s.dim('verify $')} {shlex.join(argv)}")
    try:
        proc = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, check=False)
    except OSError as error:
        print(s.err(f"  verify: {error}"))
        return NO_PROGRAM_CODE, str(error)
    text = (proc.stdout + proc.stderr).decode("utf-8", errors="replace")
    if proc.returncode == 0:
        print(s.ok("  ✔ verify ok"))
    else:
        print(s.err(f"  ✘ verify falhou exit={proc.returncode}"))
    return proc.returncode, text
