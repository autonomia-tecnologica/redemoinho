"""`redemoinho backlog --wait [<session>] [--timeout SEC]`: the session's wake-up (wait.py).

The session runs this in the background and is woken when it ends. It polls the session folder about once a
second (the folder's fingerprint, then the file's state only when the fingerprint moved), prints ONE line
with the session and the reason, and exits with a code the session can read:

    20  a task failed after the wait began, the same task failing again included (the log's `saida=` is printed);
        a failure already there when the wait starts is known to the session and is not reported; or a decision
        answered with one of its `bad` options (failed), for as long as it stays so
    10  a decision was answered after the wait began (key=value is printed)
    0   everything closed: every decision answered, every live task ok (verify included)
    30  --timeout ran out (only with --timeout; without it the wait never expires)
    40  the person discarded the session (its file is gone and the log says `descartada`)
    2   wrong use (no session file, several without a session, bad argument)
    1   the file could not be read any more (what the validation said is printed)

A plain shell command: any agent tool runs it (in the background or in the foreground with --timeout) and
reads the exit code. It never runs a task: it only reads. The rules of the state are in state.py, the file and the
folder checks in model.py, and the log format in runner.py.
"""

import sys
import time
from pathlib import Path

from redemoinho_cli.features.backlog import model as sessions
from redemoinho_cli.features.backlog import runner as core
from redemoinho_cli.base.i18n import t
from redemoinho_cli.features.backlog.state import failed_tasks, session_event, task_result_at

EXIT_CLOSED = 0
EXIT_UNREADABLE = 1
EXIT_FAILED = 20
EXIT_ANSWERED = 10
EXIT_TIMEOUT = 30
EXIT_USAGE = 2
EXIT_DISCARDED = 40
POLL_SECONDS = 1.0
_session_of = sessions.session_of


def _pick(entries, asked):
    """The entry the wait is about; None with a message in the usage error when it is not one entry."""
    if asked:
        for entry in entries:
            if _session_of(entry) == asked:
                return entry, None
        return None, t("sessions.wait.unknown", session=asked)
    if not entries:
        return None, t("sessions.wait.none")
    if len(entries) > 1:
        names = ", ".join(_session_of(entry) for entry in entries)
        return None, t("sessions.wait.several", sessions=names)
    return entries[0], None


def _parse(rest):
    """(session or None, timeout or None, error or None) for the arguments after `--wait`."""
    asked, timeout, args = None, None, list(rest)
    while args:
        word = args.pop(0)
        if word == "--timeout" or word.startswith("--timeout="):
            value = word.partition("=")[2] if "=" in word else (args.pop(0) if args else "")
            try:
                timeout = float(value)
            except ValueError:
                return None, None, t("sessions.usage")
            if timeout <= 0:
                return None, None, t("sessions.usage")
        elif word.startswith("-") or asked is not None:
            return None, None, t("sessions.usage")
        else:
            asked = word
    return asked, timeout, None


def _report(event, entry, directory, out):
    """Prints the one line for the event and returns its exit code."""
    kind, detail = event
    session = _session_of(entry)
    if kind == "failed":
        task = next(item for item in entry.state["tasks"] if item["name"] == detail)
        mark = core.failure_mark(directory, session, detail)
        out(t("sessions.wait.failed", session=session, task=detail, exit=task["result"]["exit"],
              saida=mark or "-"))
        return EXIT_FAILED
    if kind == "decision_failed":
        key, value = detail
        out(t("sessions.wait.decision_failed", session=session, decision=key, value=value))
        return EXIT_FAILED
    if kind == "answered":
        key, value = detail
        item = next((d for d in entry.state["decisions"] if d["key"] == key), {})
        shown = "sessions.wait.answered_open" if item.get("answer_open") else "sessions.wait.answered"
        out(t(shown, session=session, decision=key, value=value))
        return EXIT_ANSWERED
    out(t("sessions.wait.closed", session=session))
    return EXIT_CLOSED


def _gone(entry, path, started):
    """The exit for an entry that cannot be read any more: discarded by the person, or unreadable."""
    if not path.exists() and core.discarded_since(path.parent, _session_of(entry), started):
        return t("sessions.wait.discarded", session=_session_of(entry)), EXIT_DISCARDED
    return entry.why, EXIT_UNREADABLE


def wait(path, timeout=None, out=print, sleep=time.sleep, clock=time.monotonic, wall=time.time):
    """Blocks until the first event for the session file at `path`; returns the exit code.

    `sleep`, `clock` and `wall` are injected so the tests can move time without waiting for it.
    """
    path = Path(path)
    directory = path.parent
    entry = sessions.read_state(path)
    began = wall()
    if not entry.readable:
        out(entry.why)
        return EXIT_UNREADABLE
    before = {item["key"]: item["answer"] for item in entry.state.get("decisions", [])
              if item.get("answer") is not None}
    # A failure the session already knows when it arms the wait is not an event; the same task failing
    # again (a newer result in the log) is, even though the state looks the same.
    seen = {name: task_result_at(entry.state, name) for name in failed_tasks(entry.state)}
    started, mark = clock(), sessions.fingerprint(directory)
    while True:
        if not entry.readable:
            line, code = _gone(entry, path, began)
            out(line)
            return code
        event = session_event(entry.state, before, seen)
        if event:
            return _report(event, entry, directory, out)
        if timeout is not None and clock() - started >= timeout:
            out(t("sessions.wait.timeout", session=_session_of(entry), seconds=int(timeout)))
            return EXIT_TIMEOUT
        sleep(POLL_SECONDS)
        now = sessions.fingerprint(directory)
        if now != mark:
            mark = now
            entry = sessions.read_state(path)


def main(rest, bases=None, fallback=()):
    """`--wait` arguments (everything after the word) -> exit code. Prints the single line.

    `bases` are the session folders of the chosen space (default `backlog/`); `fallback` are the other
    spaces' folders, searched only for a named session that the chosen space does not have, so a session
    that waits from another folder still finds its file."""
    asked, timeout, error = _parse(rest)
    if error:
        print(error, file=sys.stderr)
        return EXIT_USAGE
    entries = [e for base in (bases or [sessions.BASE]) for e in sessions.discover(base)]
    if asked and not any(_session_of(e) == asked for e in entries):
        found = [e for base in fallback for e in sessions.discover(base) if _session_of(e) == asked]
        entries = found[:1] if len(found) == 1 else entries
    entry, error = _pick(entries, asked)
    if error:
        print(error, file=sys.stderr)
        return EXIT_USAGE
    return wait(entry.path, timeout=timeout)
