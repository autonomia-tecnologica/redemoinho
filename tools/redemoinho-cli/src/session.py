"""`redemoinho backlog`: reads the open session files in the checkout's `backlog/` and acts on them.

A session file is `backlog/sessao-<slug>.json` at the checkout root (gitignored, mode 0700, never
/tmp, which is public): data an AI session wrote, with no code in it. This module validates and
shows it, records answers and runs tasks through `session_core.py`, which owns the format, the log
and the answers; nothing here executes a script. It only touches files directly inside `backlog/`
that belong to the person: the folder is the person's, mode 0700, no symlink on the way; the file is
regular, the person's and not writable by group or others. The screen lives in `session_tui.py` and
is imported only when it opens, so the CLI works without Textual; the command line is `backlog_cmd.py`.
"""
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

import session_core as core
import session_queue as queue
from session_state import (  # noqa: F401  (the pure state rules; the screen reads them through here)
    SECURITY, decision_failed, discarded, failed_decisions, failed_tasks, finished, is_danger, live_tasks,
    missing_answers, ready_to_close, runnable, summary,
)
from i18n import t

BASE = Path(__file__).resolve().parents[3] / "backlog"   # checkout root, next to ARCH.md
LEGACY_FOLDER = "pending"        # read and migrated for one cycle (ARCH.md: old name only as LEGACY_*)
REPOS = "repos"       # backlog/repos/<name>/: the private folder of another own repo (spaces.py)
FOLDER_MODE = 0o700
PATTERN = "sessao-*.json"
LEGACY_PATTERN = "pendencia-*.json"        # the old file names, migrated by `migrate`
LEGACY_SCRIPT = "pendencia-*.sh"           # the script era: shown as a problem, never run
LEGACY_NAMES = {"pendencia.log": "sessoes.log", "pendencia.decisoes": "decisoes"}


@dataclass
class Entry:
    """One session file: its state when readable, or why it could not be read."""
    path: Path
    state: dict = field(default_factory=dict)
    problem: str = ""        # i18n key; empty when the state was read
    detail: str = ""         # what the validation said, for `sessions.problem.invalid`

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


def legacy_of(base):
    """The old `pending/...` folder that corresponds to a new `backlog/...` folder, or None."""
    base = Path(os.path.abspath(base))
    root = Path(os.path.abspath(BASE)).parent
    try:
        relative = base.relative_to(root / "backlog")
    except ValueError:
        return None
    return root / LEGACY_FOLDER / relative


def _append(source, target):
    """Appends `source` to `target` (created 0600) and removes `source`; nothing is lost on a merge."""
    with open(target, "ab", 0o600 if not target.exists() else 0o600) as out, open(source, "rb") as old:
        shutil.copyfileobj(old, out)
    source.unlink()


def _legacy_target(base, name):
    """New path of one old file, or None when the name is not a legacy one."""
    mapped = LEGACY_NAMES.get(name)
    if mapped is not None:
        return base / mapped
    if name.startswith("pendencia-"):
        return base / ("sessao-" + name[len("pendencia-"):])
    return None


def _collision(source, target):
    """A free name beside `target` for a file whose new name is already taken."""
    candidate = target.with_name("legacy-" + target.name)
    counter = 2
    while candidate.exists():
        candidate = target.with_name(f"legacy-{counter}-{target.name}")
        counter += 1
    return candidate


def _move_file(source, target):
    """Renames one old file to its new name; history files are appended, other collisions are kept
    beside the target with a `legacy-` prefix so no session or output is lost."""
    if target.exists():
        if target.name in ("sessoes.log", "decisoes"):
            _append(source, target)
        else:
            os.replace(source, _collision(source, target))
        return
    os.replace(source, target)


def migrate(base=None):
    """Renames the old `pending/` folder, session files and history to the `backlog/` names.

    Idempotent: with nothing old left it does nothing. The folder is renamed when only the old one
    exists; when both exist the old files are merged into the new folder, so no session, log line or
    answer is lost. A symlink or a folder owned by someone else is left untouched.
    """
    base = BASE if base is None else Path(base)
    old = legacy_of(base)
    if old is None or old == base or _has_symlink(old) or _has_symlink(base):
        return
    if old.is_dir() and not base.exists():
        base.parent.mkdir(parents=True, exist_ok=True, mode=FOLDER_MODE)
        if base.parent != Path(os.path.abspath(BASE)).parent:
            os.chmod(base.parent, FOLDER_MODE)   # space folder, never the checkout root
        os.rename(old, base)
        old = None
    if old is not None and old.is_dir():
        for entry in list(old.iterdir()):
            target = _legacy_target(base, entry.name)
            if target is not None:
                _move_file(entry, target)
        try:
            old.rmdir()
        except OSError:
            pass
    if not base.is_dir():
        return
    for entry in list(base.iterdir()):
        target = _legacy_target(base, entry.name)
        if target is not None:
            _move_file(entry, target)


def base_of(path):
    """The trusted folder a session file belongs to: `backlog/` or `backlog/repos/<name>/` (another own
    repo's space); `BASE` for anything else, so the `inside` check refuses it."""
    parent = Path(os.path.abspath(path)).parent
    root = Path(os.path.abspath(BASE))
    if parent == root or (parent.parent == root / REPOS and not parent.name.startswith(".")):
        return parent
    return BASE


def folder_problem(base=None, uid=None):
    """Why the `backlog/` folder (or a space's `backlog/repos/<name>/`, with every folder above it up to
    `backlog/`) cannot be trusted, as a ready message; None when it is fine or does not exist yet (it is
    created on demand)."""
    base = BASE if base is None else Path(base)
    root = Path(os.path.abspath(BASE))
    if Path(os.path.abspath(base)).parent.parent == root and Path(os.path.abspath(base)).parent.name == REPOS:
        for folder in (root, root / REPOS):
            problem = _one_folder(folder, uid)
            if problem or not folder.is_dir():
                return problem
    return _one_folder(base, uid)


def _one_folder(base, uid=None):
    uid = os.getuid() if uid is None else uid
    if _has_symlink(base):
        return t("sessions.folder.symlink", path=base)
    try:
        info = os.lstat(base)
    except FileNotFoundError:
        return None
    except OSError:
        return t("sessions.folder.not_dir", path=base)
    if not stat.S_ISDIR(info.st_mode):
        return t("sessions.folder.not_dir", path=base)
    if info.st_uid != uid:
        return t("sessions.folder.owner", path=base)
    if stat.S_IMODE(info.st_mode) != FOLDER_MODE:
        return t("sessions.folder.mode", path=base, mode=f"{stat.S_IMODE(info.st_mode):04o}")
    return None


def inside(path, base=None):
    """True when `path` sits directly in `base` (default `backlog/`), by name, not by link."""
    base = BASE if base is None else Path(base)
    return Path(os.path.abspath(path)).parent == Path(os.path.abspath(base))


def trusted(path, uid=None, base=None):
    """True for a regular file directly inside a trusted `backlog/` (or a space's folder, see `base_of`),
    owned by this user, not writable by group or others, with no symlink anywhere in its path."""
    base = base_of(path) if base is None else Path(base)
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
    """The validated spec of a session file; raises `core.SpecError` or `ValueError` (not JSON)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise core.SpecError(f"not readable as JSON: {error}") from error
    return core.parse(data)


def read_state(path):
    """Entry for `path`: after the trust checks, the validated file and its state."""
    path = Path(path)
    if not inside(path, base_of(path)):
        return Entry(path, problem="sessions.problem.outside")
    if not trusted(path):
        return Entry(path, problem="sessions.problem.untrusted")
    if path.suffix == ".sh":
        return Entry(path, problem="sessions.problem.legacy")
    try:
        return Entry(path, state=core.state(load(path), path.parent))
    except core.SpecError as error:
        return Entry(path, problem="sessions.problem.invalid", detail=str(error))


def discover(base=None):
    """Every open session file directly in `base` (default `backlog/`), sorted by name; nothing when
    the folder does not exist or cannot be trusted (`folder_problem` says why)."""
    base = BASE if base is None else Path(base)
    if folder_problem(base) or not os.path.isdir(base):
        return []
    files = sorted([*base.glob(PATTERN), *base.glob("sessao-*.sh"),
                    *base.glob(LEGACY_PATTERN), *base.glob(LEGACY_SCRIPT)])
    return [read_state(path) for path in files]


def fingerprint(base=None):
    """Cheap change marker for the open session files: name, mtime and size of every file directly in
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


def record_answer(path, key, value):
    """Records `key=value`; True when the answer was accepted."""
    if not trusted(path) or Path(path).suffix != ".json":
        return False
    try:
        return core.record(load(path), Path(path).parent, key, value)
    except core.SpecError:
        return False


def session_of(entry):
    """The session an entry belongs to: from its state, or from the file name when it cannot be read."""
    if entry.session:
        return entry.session
    stem = entry.path.stem
    for prefix in ("sessao-", "pendencia-"):
        if stem.startswith(prefix):
            return stem[len(prefix):]
    return stem


def discard_files(entry):
    """What discarding the entry removes: its file and the saved outputs of its failed tasks."""
    return [entry.path, *core.outputs(entry.path.parent, session_of(entry))]


def discard(entry):
    """The person drops a session: the `descartada` log line, then its file and saved outputs go; the log
    and the answers stay. Refuses (returns None) a file outside the trusted folders."""
    path = Path(entry.path)
    if not trusted(path):
        return None
    return core.discard(path.parent, session_of(entry), discard_files(entry))


def idle_seconds(entry, now=None):
    """Seconds since the session's last sign of life (`core.last_activity`), measured now."""
    now = time.time() if now is None else now
    return max(0.0, now - core.last_activity(entry.path.parent, session_of(entry), entry.path))


def stale(entry, hours, now=None):
    return idle_seconds(entry, now) >= hours * 3600


def pager_argv(env=None, which=shutil.which, at_end=True):
    """Pager for a long text: $PAGER when set, else `less -R`; None when it is not installed.

    A task output opens at its END (`+G`, where the result is; Home goes to the start). A diff
    (`at_end=False`) opens at the top, which is where it starts to read."""
    env = os.environ if env is None else env
    try:
        words = shlex.split(env.get("PAGER", "")) or (["less", "-R", "+G"] if at_end else ["less", "-R"])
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


def press_key(prompt, stdin=None):
    """Prints `prompt` and returns on the first key (q, Esc and Enter included), so leaving a pager with q
    does not ask for an Enter too. Without a terminal it reads a line, as before."""
    stdin = stdin or sys.stdin
    print(prompt, end="", flush=True)
    try:
        import termios
        import tty
        fd = stdin.fileno()
        old = termios.tcgetattr(fd)
    except (ImportError, OSError, ValueError, AttributeError):
        stdin.readline()
        return
    try:
        tty.setraw(fd, termios.TCSADRAIN)   # not TCSAFLUSH: a key already typed must not be dropped
        os.read(fd, 1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        print()


def show_diff(path, key, page=subprocess.call, pager=None, runner=subprocess.run, prompt=None):
    """Shows the diff of the review `key` (read-only git, built by the engine from the validated paths and
    ref) in the pager, or on the terminal when there is no pager; then waits for Enter. Returns 0, or 2
    when the file or the review cannot be read. Nothing is written but a 0600 copy in `backlog/`, removed
    at once."""
    path = Path(path)
    if not trusted(path) or path.suffix != ".json":
        return 126
    try:
        spec = load(path)
    except core.SpecError:
        return 2
    if not any(d["key"] == key and d.get("kind") == "review" for d in spec["decisions"]):
        return 2
    body, _ = core.review_diff(spec, path.parent, key, runner=runner)
    body = body or t("sessions.review.empty")
    argv = pager_argv(at_end=False) if pager is None else pager
    if argv:
        fd, shown = tempfile.mkstemp(prefix=".diff-", suffix=".txt", dir=path.parent)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(body + "\n")
        try:
            page(argv + [shown])
        finally:
            os.unlink(shown)
    else:
        print(body)
        try:
            press_key("\n" + (t("sessions.run.back") if prompt is None else prompt))
        except EOFError:
            pass
    return 0


def run_and_wait(path, name, admin=False, prompt=None, danger=False):
    """`run_task`, then waits for Enter so the person reads the end before the screen comes back."""
    code = run_task(path, name, admin=admin, danger=danger)
    try:
        press_key("\n" + (t("sessions.run.back") if prompt is None else prompt))
    except EOFError:
        pass
    return code


def _status(task):
    """One task's result for the plain text, with its `verify` when the task declares one."""
    result = task.get("result")
    if not result:
        status = t("sessions.result.none")
    elif result["ok"]:
        status = t("sessions.result.ok")
    else:
        status = t("sessions.result.failed", code=result["exit"])
    if task.get("verify"):
        verify = result.get("verify") if result else None
        state = "sessions.verify.none" if verify is None else ("sessions.verify.ok" if verify else "sessions.verify.failed")
        status += " · " + t("sessions.plain.verify", state=t(state))
    return status


def plain_text(entries):
    """Text listing for a pipe, NO TTY or missing Textual: no color, nothing interactive."""
    if not entries:
        return t("sessions.none")
    lines = []
    for entry in entries:
        lines.append(f"{entry.title}  ({entry.path})")
        if not entry.readable:
            lines.append("  " + entry.why)
            continue
        counts = summary(entry.state)
        lines.append("  " + t("sessions.counts", **counts))
        for line in queue_lines(entry):
            lines.append("  " + line)
    return "\n".join(lines)


def queue_lines(entry):
    """The single queue as text, in order: position, kind, title, status; the next item marked, the diff
    command of a review shown so the person can read it in any terminal."""
    lines = []
    for item in queue.entries(entry.state):
        data = item["item"]
        tag = t("sessions.security_tag") + " " if data.get("risk") == SECURITY else ""
        failed = item["kind"] == "decision" and decision_failed(data)
        if item["kind"] == "command":
            status = _status(data)
        elif failed:
            status = core.err_text(t("sessions.result.decision_failed"))
        else:
            status = t("sessions.status." + item["status"])
        line = t("sessions.plain.item", position=item["position"], kind=t("sessions.kind." + item["kind"]),
                 title=tag + queue.title(entry.state, item["node"]), status=status)
        lines.append(line + ("  " + t("sessions.queue.next") if item["next"] else ""))
        if failed:
            lines.append(t("sessions.plain.decision_failed"))
        if item["kind"] == "review":
            for argv in core.review_commands(data):
                lines.append(t("sessions.plain.review", command=shlex.join(argv)))
    return lines


def textual_available():
    try:
        import textual  # noqa: F401  (probe only)
    except ImportError:
        return False
    return True


def check(file):
    """`--check <file>`: validates a session file and says what is wrong; nothing runs, nothing is
    written. For the session that wrote the file, before it sends the person to the screen."""
    try:
        spec = load(file)
    except core.SpecError as error:
        print(t("sessions.check.invalid", detail=error), file=sys.stderr)
        return 1
    reviews = sum(1 for d in spec["decisions"] if d.get("kind") == "review")
    print(t("sessions.check.ok", decisions=len(spec["decisions"]) - reviews, reviews=reviews,
            tasks=len(spec["tasks"])))
    names = [f"{i}. {queue.title(spec, node)}" for i, node in enumerate(queue.queue_nodes(spec), start=1)]
    print(t("sessions.check.order", items=" · ".join(names)))
    for item in spec["tasks"]:
        if item["verify"]:
            print(t("sessions.check.verify", name=item["name"], command=shlex.join(item["verify"])))
    return 0
