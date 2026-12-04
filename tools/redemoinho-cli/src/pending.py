"""`redemoinho pending`: reads the open pending files in the checkout's `pending/` and talks to them.

A pending file is `pending/pendencia-<slug>.sh` at the checkout root (gitignored, mode 0700, never
/tmp, which is public), written by an AI session with the harness template (`pendencia.py`). This
module never parses the log or the answers file itself: the template owns those formats. It asks
the script for its state (`--json`, which runs nothing), records an answer (`responder <key>
<value>`) and runs a task (`<task>`) only through the script, and only for files directly inside
`pending/` that belong to the person: the folder is the person's, mode 0700, no symlink on the way;
the file is regular, the person's and not writable by group or others. The screen lives in
`pending_tui.py` and is imported only when it opens, so the CLI works without Textual.
"""
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from i18n import t

BASE = Path(__file__).resolve().parents[3] / "pending"   # checkout root, next to ARCH.md
FOLDER_MODE = 0o700
PATTERN = "pendencia-*.sh"
MARKER = "from pendencia import Pending"
SECURITY = "seguranca"
CONFIRMED_ENV = "PENDENCIA_CONFIRMADA"   # the template's name: the screen confirmed this task
JSON_TIMEOUT = 15
# Terminal escapes that are not colors (erase line, cursor moves, title): `less -R` shows them as text.
_NOT_COLOR = re.compile(r"\x1b\[[0-?]*[ -/]*[@-ln-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")


@dataclass
class Entry:
    """One pending file: its state when readable, or why it could not be read."""
    path: Path
    state: dict = field(default_factory=dict)
    problem: str = ""        # i18n key; empty when the state was read

    @property
    def title(self):
        return self.state.get("title") or self.path.name

    @property
    def session(self):
        return self.state.get("session", "")

    @property
    def readable(self):
        return not self.problem


def _has_symlink(path):
    path = os.path.abspath(path)
    return os.path.realpath(path) != path


def folder_problem(base=None, uid=None):
    """Why the `pending/` folder cannot be trusted, as a ready message; None when it is fine or
    does not exist yet (it is created on demand)."""
    base = BASE if base is None else Path(base)
    uid = os.getuid() if uid is None else uid
    if _has_symlink(base):
        return t("pending.folder.symlink", path=base)
    try:
        info = os.lstat(base)
    except FileNotFoundError:
        return None
    except OSError:
        return t("pending.folder.not_dir", path=base)
    if not stat.S_ISDIR(info.st_mode):
        return t("pending.folder.not_dir", path=base)
    if info.st_uid != uid:
        return t("pending.folder.owner", path=base)
    if stat.S_IMODE(info.st_mode) != FOLDER_MODE:
        return t("pending.folder.mode", path=base, mode=f"{stat.S_IMODE(info.st_mode):04o}")
    return None


def inside(path, base=None):
    """True when `path` sits directly in `base` (default `pending/`), by name, not by link."""
    base = BASE if base is None else Path(base)
    return Path(os.path.abspath(path)).parent == Path(os.path.abspath(base))


def trusted(path, uid=None, base=None):
    """True for a regular file directly inside a trusted `pending/`, owned by this user, not
    writable by group or others, with no symlink anywhere in its path."""
    base = BASE if base is None else Path(base)
    if not inside(path, base) or folder_problem(base, uid) or not os.path.isdir(base):
        return False
    if _has_symlink(path):
        return False
    try:
        info = os.lstat(path)
    except OSError:
        return False
    uid = os.getuid() if uid is None else uid
    return (stat.S_ISREG(info.st_mode) and info.st_uid == uid
            and not info.st_mode & (stat.S_IWGRP | stat.S_IWOTH))


def uses_template(path):
    try:
        return MARKER in Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def _script(path, *args):
    return ["bash", str(path), *args]


def read_state(path, runner=subprocess.run):
    """Entry for `path`: asks the script for `--json` after the trust and format checks."""
    path = Path(path)
    if not inside(path):
        return Entry(path, problem="pending.problem.outside")
    if not trusted(path):
        return Entry(path, problem="pending.problem.untrusted")
    if not uses_template(path):
        return Entry(path, problem="pending.problem.legacy")
    try:
        result = runner(_script(path, "--json"), capture_output=True, text=True,
                        timeout=JSON_TIMEOUT, check=False)
    except (OSError, subprocess.SubprocessError):
        return Entry(path, problem="pending.problem.unreadable")
    try:
        state = json.loads(result.stdout) if result.returncode == 0 else None
    except ValueError:
        state = None
    if not isinstance(state, dict) or state.get("schema") != 1:
        return Entry(path, problem="pending.problem.unreadable")
    return Entry(path, state=state)


def discover(base=None, runner=subprocess.run):
    """Every open pending file directly in `base` (default `pending/`), sorted by name; nothing when
    the folder does not exist or cannot be trusted (`folder_problem` says why)."""
    base = BASE if base is None else Path(base)
    if folder_problem(base) or not os.path.isdir(base):
        return []
    return [read_state(path, runner) for path in sorted(base.glob(PATTERN))]


def fingerprint(base=None):
    """Cheap change marker for the open pending files: name, mtime and size of every file directly in
    `base` (the script, the log, the answers, the saved outputs). The screen polls it and reads the
    state again only when it changes; it never parses what is inside. Empty for an untrusted folder."""
    base = BASE if base is None else Path(base)
    if folder_problem(base) or not os.path.isdir(base):
        return ()
    marks = []
    for path in sorted(base.iterdir()):
        if path.name.startswith("."):          # the typescript of a running task
            continue
        try:
            info = os.lstat(path)
        except OSError:
            continue
        marks.append((path.name, info.st_mtime_ns, info.st_size))
    return tuple(marks)


def failed_tasks(state):
    """Names of the tasks whose last result failed. A failure the script tolerates does not count."""
    return [task["name"] for task in state.get("tasks", [])
            if task.get("result") and not task["result"].get("ok") and not task.get("tolerate_failure")]


def task_label(task):
    """The name the person reads (verb first); the task id when the script gave no label."""
    return task.get("label") or task.get("name", "")


def failed_labels(state):
    """`failed_tasks`, by the name the person reads."""
    by = {task["name"]: task_label(task) for task in state.get("tasks", [])}
    return [by.get(name, name) for name in failed_tasks(state)]


def label_map(entries):
    """{(session, task id): label} for the readable entries."""
    return {(entry.session, task["name"]): task_label(task)
            for entry in entries if entry.readable for task in entry.state.get("tasks", [])}


def failures(entries):
    """{(session, task, when)} of every failed task in the readable entries; a new item means a new
    failure (the same task failing again has a new time)."""
    found = set()
    for entry in entries:
        if not entry.readable:
            continue
        for task in entry.state.get("tasks", []):
            result = task.get("result")
            if result and not result.get("ok") and not task.get("tolerate_failure"):
                found.add((entry.session, task["name"], result.get("at")))
    return found


def decisions(state):
    """Decisions with security risk first, then in the declared order."""
    return sorted(state.get("decisions", []), key=lambda item: item.get("risk") != SECURITY)


def missing_answers(state):
    return [item for item in state.get("decisions", []) if not item.get("answer")]


def is_danger(task):
    """A danger task runs only after the typed confirmation (`manual` is the template's old name)."""
    return bool(task.get("danger") or task.get("manual"))


def runnable(task):
    """Not waiting for a decision. A `manual` task from an older template (no `danger` key) only
    shows the command, so the screen never runs it."""
    if task.get("blocked"):
        return False
    return not (task.get("manual") and "danger" not in task)


def discarded(state, task):
    """True for a task that waits for a decision already answered with another value: an alternative the
    person did not pick. It never runs, so the screen hides it and the counters leave it out."""
    key, _, value = (task.get("needs") or "").partition("=")
    if not key:
        return False
    answers = {item["key"]: item.get("answer") for item in state.get("decisions", [])}
    return answers.get(key) is not None and answers[key] != value


def live_tasks(state):
    """The tasks the person can still act on: everything except the discarded alternatives."""
    return [task for task in state.get("tasks", []) if not discarded(state, task)]


def summary(state):
    """Counters the screens show: decisions left (security among them), tasks ok/failed/left.
    Danger tasks stay out of the counters: the pending file can close without them. A discarded
    alternative is not a task left."""
    missing = missing_answers(state)
    tasks = [task for task in live_tasks(state) if not is_danger(task)]
    ran = [task for task in tasks if task.get("result")]
    return {
        "missing": len(missing),
        "missing_security": sum(1 for item in missing if item.get("risk") == SECURITY),
        "tasks": len(tasks),
        "ok": sum(1 for task in ran if task["result"].get("ok")),
        "failed": sum(1 for task in ran if not task["result"].get("ok")),
    }


def ready_to_close(state):
    """No decision left and every runnable task ran ok: the person can say "pronto"."""
    counts = summary(state)
    return counts["missing"] == 0 and counts["ok"] == counts["tasks"]


def record_answer(path, key, value, runner=subprocess.run):
    """Asks the script to record `key=value`; True when it accepted the answer."""
    if not trusted(path):
        return False
    result = runner(_script(path, "responder", key, " ".join(str(value).split())),
                    capture_output=True, text=True, timeout=JSON_TIMEOUT, check=False)
    return result.returncode == 0


def pager_argv(env=None, which=shutil.which):
    """Pager for a long task output: $PAGER when set, else `less -R`; None when it is not installed."""
    env = os.environ if env is None else env
    try:
        words = shlex.split(env.get("PAGER", "")) or ["less", "-R"]
    except ValueError:
        return None
    return words if which(words[0]) else None


def script_command(cmd, typescript):
    """`cmd` under a pty (`script`): the task keeps the terminal (live output, keyboard on stdin,
    color on) and `script` also copies the output to `typescript`. `script -e` returns the task's own
    exit code. The typescript also carries the `script` header and footer lines."""
    return ["script", "-qfe", "-c", shlex.join(cmd), str(typescript)]


def pager_text(raw):
    """What the pager shows from a `script` typescript: no header or footer, no escape that is not a
    color, and a line rewritten with carriage returns (git's progress, a download bar) only once, in
    its last version. Colors stay (`less -R`)."""
    lines = [line for line in raw.replace("\r\n", "\n").split("\n")
             if not line.startswith(("Script started on ", "Script done on "))]
    text = _NOT_COLOR.sub("", "\n".join(lines))
    return "\n".join(line.rsplit("\r", 1)[-1] for line in text.split("\n")).strip("\n")


def read_typescript(typescript):
    """The typescript as text, bytes first: text mode would turn a lone `\\r` into a line break."""
    try:
        return Path(typescript).read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return ""


def output_lines(typescript):
    """Lines the task wrote, after the cleaning the pager shows."""
    text = pager_text(read_typescript(typescript))
    return len(text.split("\n")) if text else 0


def clean_copy(typescript):
    """Writes the cleaned text next to the typescript (the private folder, 0600) and returns its path."""
    fd, path = tempfile.mkstemp(prefix=".saida-", suffix=".txt", dir=Path(typescript).parent)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(pager_text(read_typescript(typescript)) + "\n")
    return path


def terminal_rows():
    """Height of the person's terminal (stdout), or of the default size when there is none."""
    try:
        return os.get_terminal_size(sys.stdout.fileno()).lines
    except (OSError, ValueError, AttributeError):
        return shutil.get_terminal_size().lines


def run_task(path, name, caller=subprocess.call, page=subprocess.call, pager=None, admin=False,
             rows=None, danger=False):
    """Runs one task through the script, in the person's terminal; returns the task's exit code.

    The output scrolls live on the terminal and the keyboard reaches the task (stdin), so a task
    that asks something gets the answer. Once it ends, a pager opens only when the output is taller
    than the terminal (`pager` = argv; None picks `pager_argv()`, [] turns it off; `rows` = height,
    None reads the terminal). Admin tasks run live with no pager. Without `script`, the task runs
    plain. The exit code is always the task's, never the pager's. `danger=True` tells the script the
    person already typed the confirmation in the screen's popup.
    """
    if not trusted(path):
        return 126
    cmd = _script(path, name)
    extra = {"env": {**os.environ, CONFIRMED_ENV: name}} if danger else {}
    if admin or shutil.which("script") is None:
        return caller(cmd, **extra)
    # The copy of the output stays next to the script, in the private folder (0600), not in /tmp.
    fd, typescript = tempfile.mkstemp(prefix=".saida-", suffix=".out", dir=Path(path).parent)
    os.close(fd)
    try:
        code = caller(script_command(cmd, typescript), **extra)
        argv = pager_argv() if pager is None else pager
        height = terminal_rows() if rows is None else rows
        if argv and output_lines(typescript) > height:
            shown = clean_copy(typescript)
            try:
                page(argv + [shown])
            finally:
                os.unlink(shown)
        return code
    finally:
        os.unlink(typescript)


def run_and_wait(path, name, admin=False, prompt=None, danger=False):
    """`run_task`, then waits for Enter so the person reads the end before the screen comes back."""
    code = run_task(path, name, admin=admin, danger=danger)
    try:
        input("\n" + (t("pending.run.back") if prompt is None else prompt))
    except EOFError:
        pass
    return code


def plain_text(entries):
    """Text listing for a pipe, NO TTY or missing Textual: no color, nothing interactive."""
    if not entries:
        return t("pending.none")
    lines = []
    for entry in entries:
        lines.append(f"{entry.title}  ({entry.path})")
        if not entry.readable:
            lines.append("  " + t(entry.problem))
            continue
        counts = summary(entry.state)
        lines.append("  " + t("pending.counts", **counts))
        for item in decisions(entry.state):
            if not item.get("answer"):
                tag = t("pending.security_tag") + " " if item.get("risk") == SECURITY else ""
                lines.append(f"  - {tag}{item['question']}")
    return "\n".join(lines)


def textual_available():
    try:
        import textual  # noqa: F401  (probe only)
    except ImportError:
        return False
    return True


def main(rest):
    if rest and rest[0] in ("-h", "--help"):
        print(t("pending.usage"))
        return 0
    problem = folder_problem()
    if problem:
        print(problem, file=sys.stderr)
        return 1
    entries = discover()
    if rest[:1] == ["--plain"] or not (sys.stdin.isatty() and sys.stdout.isatty()):
        print(plain_text(entries))
        return 0
    if not textual_available():
        print(t("pending.no_textual"), file=sys.stderr)
        print(plain_text(entries))
        return 1
    import pending_tui  # local: Textual is optional and loads only when the screen opens
    return pending_tui.run(entries)
