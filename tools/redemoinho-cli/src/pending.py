"""`redemoinho pendencias`: reads the open pending files in /tmp and talks to them.

A pending file is `/tmp/pendencia-<slug>.sh`, written by an AI session with the harness template
(`pendencia.py`). This module never parses the log or the answers file itself: the template owns
those formats. It asks the script for its state (`--json`, which runs nothing), records an answer
(`responder <key> <value>`) and runs a task (`<task>`) only through the script, and only for files
that belong to the person (regular file, same owner, not writable by others). The screen lives in
`pending_tui.py` and is imported only when it opens, so the CLI works without Textual.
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

from i18n import t

BASE = Path("/tmp")
PATTERN = "pendencia-*.sh"
MARKER = "from pendencia import Pending"
SECURITY = "seguranca"
JSON_TIMEOUT = 15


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


def trusted(path, uid=None):
    """True for a regular file of this user that nobody else can write (shared /tmp)."""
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
    """Every open pending file under `base` (default /tmp), sorted by name."""
    base = BASE if base is None else Path(base)
    return [read_state(path, runner) for path in sorted(base.glob(PATTERN))]


def decisions(state):
    """Decisions with security risk first, then in the declared order."""
    return sorted(state.get("decisions", []), key=lambda item: item.get("risk") != SECURITY)


def missing_answers(state):
    return [item for item in state.get("decisions", []) if not item.get("answer")]


def runnable(task):
    return not task.get("manual") and not task.get("blocked")


def summary(state):
    """Counters the screens show: decisions left (security among them), tasks ok/failed/left."""
    missing = missing_answers(state)
    tasks = [task for task in state.get("tasks", []) if not task.get("manual")]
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
    """Pager for a task's output: $PAGER when set, else `less -FRX`; None when it is not installed."""
    env = os.environ if env is None else env
    try:
        words = shlex.split(env.get("PAGER", "")) or ["less", "-FRX"]
    except ValueError:
        return None
    return words if which(words[0]) else None


def script_command(cmd, typescript):
    """`cmd` under a pty (`script`): the task keeps its TTY, so color stays on, and its output lands
    in `typescript`. `script -e` returns the task's own exit code. The typescript also carries the
    `script` header and footer lines, which show the command and its exit code."""
    return ["script", "-qfe", "-c", shlex.join(cmd), str(typescript)]


def run_task(path, name, caller=subprocess.call, page=subprocess.call, pager=None, admin=False):
    """Runs one task through the script, in the person's terminal; returns the task's exit code.

    The output goes to a pager once the task ends (`pager` = argv; None picks `pager_argv()`, [] turns
    it off). Admin tasks run live with no pager: a privileged command needs the real terminal for
    its password prompt.
    Without `script` or a pager, the task runs as before. The pager's exit code is never returned.
    """
    if not trusted(path):
        return 126
    cmd = _script(path, name)
    argv = pager_argv() if pager is None else pager
    if admin or not argv or shutil.which("script") is None:
        return caller(cmd)
    fd, typescript = tempfile.mkstemp(prefix="pendencia-", suffix=".out")
    os.close(fd)
    try:
        # The task's output goes to the file, not the screen: the pager shows it after the task.
        code = caller(script_command(cmd, typescript), stdout=subprocess.DEVNULL)
        page(argv + [typescript])
        return code
    finally:
        os.unlink(typescript)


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
