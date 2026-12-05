"""`redemoinho backlog --wait [<sessão>] [--timeout SEG]` (also `redemoinho pending --wait`): the session's
wake-up (src/pending_wait.py).

The session runs this in the background and is woken when it ends. It polls the pending folder about once a
second (the folder's fingerprint, then the file's state only when the fingerprint moved), prints ONE line
with the session and the reason, and exits with a code the session can read:

    20  a task failed after the wait began, the same task failing again included (the log's `saida=` is printed);
        a failure already there when the wait starts is known to the session and is not reported; or a decision
        answered with one of its `bad` options (failed), for as long as it stays so
    10  a decision was answered after the wait began (key=value is printed)
    0   everything closed: every decision answered, every live task ok (verify included)
    30  --timeout ran out (only with --timeout; without it the wait never expires)
    40  the person discarded the session (its file is gone and the log says `descartada`)
    2   wrong use (no pending file, several without a session, bad argument)
    1   the file could not be read any more (what the validation said is printed)

A plain shell command: any agent tool runs it (in the background or in the foreground with --timeout) and
reads the exit code. It never runs a task: it only reads. The rules of the state are in pending_state.py, the file and the
folder checks in pending.py, and the log format in pending_core.py.
"""

import sys
import time
from pathlib import Path

import pending
import pending_core as core
from i18n import t
from pending_state import failed_tasks, session_event, task_result_at

EXIT_CLOSED = 0
EXIT_UNREADABLE = 1
EXIT_FAILED = 20
EXIT_ANSWERED = 10
EXIT_TIMEOUT = 30
EXIT_USAGE = 2
EXIT_DISCARDED = 40
POLL_SECONDS = 1.0
_session_of = pending.session_of


def _pick(entries, asked):
    """The entry the wait is about; None with a message in the usage error when it is not one entry."""
    if asked:
        for entry in entries:
            if _session_of(entry) == asked:
                return entry, None
        return None, t("pending.wait.unknown", session=asked)
    if not entries:
        return None, t("pending.wait.none")
    if len(entries) > 1:
        names = ", ".join(_session_of(entry) for entry in entries)
        return None, t("pending.wait.several", sessions=names)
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
                return None, None, t("pending.usage")
            if timeout <= 0:
                return None, None, t("pending.usage")
        elif word.startswith("-") or asked is not None:
            return None, None, t("pending.usage")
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
        out(t("pending.wait.failed", session=session, task=detail, exit=task["result"]["exit"],
              saida=mark or "-"))
        return EXIT_FAILED
    if kind == "decision_failed":
        key, value = detail
        out(t("pending.wait.decision_failed", session=session, decision=key, value=value))
        return EXIT_FAILED
    if kind == "answered":
        key, value = detail
        item = next((d for d in entry.state["decisions"] if d["key"] == key), {})
        shown = "pending.wait.answered_open" if item.get("answer_open") else "pending.wait.answered"
        out(t(shown, session=session, decision=key, value=value))
        return EXIT_ANSWERED
    out(t("pending.wait.closed", session=session))
    return EXIT_CLOSED


def _gone(entry, path, started):
    """The exit for an entry that cannot be read any more: discarded by the person, or unreadable."""
    if not path.exists() and core.discarded_since(path.parent, _session_of(entry), started):
        return t("pending.wait.discarded", session=_session_of(entry)), EXIT_DISCARDED
    return entry.why, EXIT_UNREADABLE


def wait(path, timeout=None, out=print, sleep=time.sleep, clock=time.monotonic, wall=time.time):
    """Blocks until the first event for the pending file at `path`; returns the exit code.

    `sleep`, `clock` and `wall` are injected so the tests can move time without waiting for it.
    """
    path = Path(path)
    directory = path.parent
    entry = pending.read_state(path)
    began = wall()
    if not entry.readable:
        out(entry.why)
        return EXIT_UNREADABLE
    before = {item["key"]: item["answer"] for item in entry.state.get("decisions", [])
              if item.get("answer") is not None}
    # A failure the session already knows when it arms the wait is not an event; the same task failing
    # again (a newer result in the log) is, even though the state looks the same.
    seen = {name: task_result_at(entry.state, name) for name in failed_tasks(entry.state)}
    started, mark = clock(), pending.fingerprint(directory)
    while True:
        if not entry.readable:
            line, code = _gone(entry, path, began)
            out(line)
            return code
        event = session_event(entry.state, before, seen)
        if event:
            return _report(event, entry, directory, out)
        if timeout is not None and clock() - started >= timeout:
            out(t("pending.wait.timeout", session=_session_of(entry), seconds=int(timeout)))
            return EXIT_TIMEOUT
        sleep(POLL_SECONDS)
        now = pending.fingerprint(directory)
        if now != mark:
            mark = now
            entry = pending.read_state(path)


def main(rest, bases=None, fallback=()):
    """`--wait` arguments (everything after the word) -> exit code. Prints the single line.

    `bases` are the pending folders of the chosen space (default `pending/`); `fallback` are the other
    spaces' folders, searched only for a named session that the chosen space does not have, so a session
    that waits from another folder still finds its file."""
    asked, timeout, error = _parse(rest)
    if error:
        print(error, file=sys.stderr)
        return EXIT_USAGE
    entries = [e for base in (bases or [pending.BASE]) for e in pending.discover(base)]
    if asked and not any(_session_of(e) == asked for e in entries):
        found = [e for base in fallback for e in pending.discover(base) if _session_of(e) == asked]
        entries = found[:1] if len(found) == 1 else entries
    entry, error = _pick(entries, asked)
    if error:
        print(error, file=sys.stderr)
        return EXIT_USAGE
    return wait(entry.path, timeout=timeout)
