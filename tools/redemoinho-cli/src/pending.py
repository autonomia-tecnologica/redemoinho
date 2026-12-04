"""`redemoinho pending`: reads the open pending files in the checkout's `pending/` and acts on them.

A pending file is `pending/pendencia-<slug>.json` at the checkout root (gitignored, mode 0700, never
/tmp, which is public): data an AI session wrote, with no code in it. This module validates and
shows it, records answers and runs tasks through `pending_core.py`, which owns the format, the log
and the answers; nothing here executes a script. It only touches files directly inside `pending/`
that belong to the person: the folder is the person's, mode 0700, no symlink on the way; the file is
regular, the person's and not writable by group or others. The screen lives in `pending_tui.py` and
is imported only when it opens, so the CLI works without Textual.
"""
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import pending_core as core
from i18n import t

BASE = Path(__file__).resolve().parents[3] / "pending"   # checkout root, next to ARCH.md
FOLDER_MODE = 0o700
PATTERN = "pendencia-*.json"
LEGACY_PATTERN = "pendencia-*.sh"     # the script era: shown as a problem, never run
SECURITY = "seguranca"


@dataclass
class Entry:
    """One pending file: its state when readable, or why it could not be read."""
    path: Path
    state: dict = field(default_factory=dict)
    problem: str = ""        # i18n key; empty when the state was read
    detail: str = ""         # what the validation said, for `pending.problem.invalid`

    @property
    def title(self):
        return self.state.get("title") or self.path.name

    @property
    def session(self):
        return self.state.get("session", "")

    @property
    def readable(self):
        return not self.problem

    @property
    def why(self):
        return t(self.problem, detail=self.detail)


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


def load(path):
    """The validated spec of a pending file; raises `core.SpecError` or `ValueError` (not JSON)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise core.SpecError(f"not readable as JSON: {error}") from error
    return core.parse(data)


def read_state(path):
    """Entry for `path`: after the trust checks, the validated file and its state."""
    path = Path(path)
    if not inside(path):
        return Entry(path, problem="pending.problem.outside")
    if not trusted(path):
        return Entry(path, problem="pending.problem.untrusted")
    if path.suffix == ".sh":
        return Entry(path, problem="pending.problem.legacy")
    try:
        return Entry(path, state=core.state(load(path), path.parent))
    except core.SpecError as error:
        return Entry(path, problem="pending.problem.invalid", detail=str(error))


def discover(base=None):
    """Every open pending file directly in `base` (default `pending/`), sorted by name; nothing when
    the folder does not exist or cannot be trusted (`folder_problem` says why)."""
    base = BASE if base is None else Path(base)
    if folder_problem(base) or not os.path.isdir(base):
        return []
    files = sorted([*base.glob(PATTERN), *base.glob(LEGACY_PATTERN)])
    return [read_state(path) for path in files]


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
    """A danger task runs only after the typed confirmation."""
    return bool(task.get("danger"))


def runnable(task):
    """Not waiting for a decision."""
    return not task.get("blocked")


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


def record_answer(path, key, value):
    """Records `key=value`; True when the answer was accepted."""
    if not trusted(path) or Path(path).suffix != ".json":
        return False
    try:
        return core.record(load(path), Path(path).parent, key, value)
    except core.SpecError:
        return False


def pager_argv(env=None, which=shutil.which):
    """Pager for a long task output: $PAGER when set, else `less -R`; None when it is not installed."""
    env = os.environ if env is None else env
    try:
        words = shlex.split(env.get("PAGER", "")) or ["less", "-R"]
    except ValueError:
        return None
    return words if which(words[0]) else None


def pager_text(raw):
    """What the pager shows from a `script` typescript (colors kept, see `core.terminal_text`)."""
    return core.terminal_text(raw, color=True)


def output_lines(typescript):
    """Lines the task wrote, after the cleaning the pager shows."""
    text = pager_text(core.read_typescript(typescript))
    return len(text.split("\n")) if text else 0


def clean_copy(typescript):
    """Writes the cleaned text next to the typescript (the private folder, 0600) and returns its path."""
    fd, path = tempfile.mkstemp(prefix=".saida-", suffix=".txt", dir=Path(typescript).parent)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(pager_text(core.read_typescript(typescript)) + "\n")
    return path


def terminal_rows():
    """Height of the person's terminal (stdout), or of the default size when there is none."""
    try:
        return os.get_terminal_size(sys.stdout.fileno()).lines
    except (OSError, ValueError, AttributeError):
        return shutil.get_terminal_size().lines


def run_task(path, name, caller=subprocess.call, page=subprocess.call, pager=None, admin=False,
             rows=None, danger=False):
    """Runs one task through the engine, in the person's terminal; returns the task's exit code.

    The output scrolls live on the terminal and the keyboard reaches the task (stdin), so a task
    that asks something gets the answer. Once it ends, a pager opens only when the cleaned output is
    taller than the terminal (`pager` = argv; None picks `pager_argv()`, [] turns it off; `rows` =
    height, None reads the terminal). Admin tasks run live with no pager. The exit code is always the
    task's, never the pager's. `danger=True` tells the engine the person already typed the
    confirmation in the screen's popup.
    """
    path = Path(path)
    if not trusted(path) or path.suffix != ".json":
        return 126
    try:
        spec = load(path)
    except core.SpecError:
        return 2
    task = next((x for x in spec["tasks"] if x["name"] == name), None)
    if task is None:
        return 2
    result = core.run(spec, path.parent, name, confirmed=danger, caller=caller)
    try:
        argv = pager_argv() if pager is None else pager
        height = terminal_rows() if rows is None else rows
        if (argv and result.typescript and not (admin or core.is_admin(task))
                and output_lines(result.typescript) > height):
            shown = clean_copy(result.typescript)
            try:
                page(argv + [shown])
            finally:
                os.unlink(shown)
        return result.code
    finally:
        if result.typescript:
            os.unlink(result.typescript)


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
            lines.append("  " + entry.why)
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


def check(file):
    """`--check <file>`: validates a pending file and says what is wrong; nothing runs, nothing is
    written. For the session that wrote the file, before it sends the person to the screen."""
    try:
        spec = load(file)
    except core.SpecError as error:
        print(t("pending.check.invalid", detail=error), file=sys.stderr)
        return 1
    print(t("pending.check.ok", decisions=len(spec["decisions"]), tasks=len(spec["tasks"])))
    return 0


def main(rest):
    if rest and rest[0] in ("-h", "--help"):
        print(t("pending.usage"))
        return 0
    if rest[:1] == ["--check"]:
        if len(rest) != 2:
            print(t("pending.usage"), file=sys.stderr)
            return 2
        return check(rest[1])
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
