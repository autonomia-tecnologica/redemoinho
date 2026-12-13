"""`redemoinho backlog`: the person's single place for tasks (BACKLOG.md) and sessions (session files).

With no argument on a terminal it opens the screen (`tui/app.py`, Textual, loaded only then); in a
pipe it prints the same as `--plain`.

    [--repo NOME] [--stale-hours H]   space and idle limit; without --repo, the repo of the current folder
    --plain | --check <arquivo> | --wait [<sessão>] [--timeout SEG]
    spaces [--all] | list | check | parallel | show N | dir | handoff
    add "Título" Campo=valor ... [--refine] | set N Campo valor | take N | release N | done N
    discard <sessão> | discard --stale     (the person only: needs a terminal and the typed word)

The session that writes says who it is with `--session <slug>` or `REDEMOINHO_SESSION`; `--force`
overrides another session's reservation. Every word the person reads comes from i18n.
"""
import os
import sys

from redemoinho_cli.features.backlog import items as backlog
from redemoinho_cli.features.backlog import store
from redemoinho_cli.features.backlog import view
from redemoinho_cli.features.backlog import model as sessions
from redemoinho_cli.features.backlog import queue
from redemoinho_cli.features.backlog import spaces
from redemoinho_cli.base.i18n import t

PROGRAM = "redemoinho backlog"
SESSION_ENV = "REDEMOINHO_SESSION"


def _take_option(args, name, default=None, flag=False):
    """Removes `--name value` (or `--name=value`, or the bare flag) from `args`; returns the value."""
    for n, word in enumerate(args):
        if word == name:
            if flag:
                del args[n]
                return True
            if n + 1 >= len(args):
                raise ValueError(name)
            value = args[n + 1]
            del args[n:n + 2]
            return value
        if not flag and word.startswith(name + "="):
            del args[n]
            return word.partition("=")[2]
    return False if flag else default


def _usage(code=2):
    print(t("backlog.usage"), file=sys.stderr if code else sys.stdout)
    return code


def _item_id(word):
    try:
        return int(word.lstrip("#"))
    except (TypeError, ValueError, AttributeError):
        raise ValueError(word) from None


def _confirm(prompt, word, reader=input):
    """True when the person types `word`; nothing else confirms."""
    try:
        return reader(prompt).strip() == word
    except EOFError:
        return False


def main(rest, cwd=None, reader=input, interactive=None):
    args = list(rest)
    if args[:1] in (["-h"], ["--help"]):
        return _usage(0)
    try:
        repo = _take_option(args, "--repo")
        hours = float(_take_option(args, "--stale-hours", view.STALE_HOURS))
        session = _take_option(args, "--session") or os.environ.get(SESSION_ENV, "")
        force = _take_option(args, "--force", flag=True)
        show_all = _take_option(args, "--all", flag=True)
    except ValueError:
        return _usage()
    if args[:1] == ["--check"]:
        return sessions.check(args[1]) if len(args) == 2 else _usage()
    known = spaces.discover()
    space, error = spaces.select(known, repo, cwd)
    if error:
        print(error, file=sys.stderr)
        return 2
    sub, more = (args[0], args[1:]) if args else ("", [])
    handler = SUBCOMMANDS.get(sub)
    try:
        if handler is not None:
            return handler(space, more, session=session, force=force, hours=hours, known=known,
                           reader=reader, show_all=show_all,
                           interactive=sys.stdin.isatty() if interactive is None else interactive)
        return _sessions(space, args, hours=hours, known=known, explicit=bool(repo), show_all=show_all)
    except ValueError:
        return _usage()
    except store.StoreError as refused:
        print(t(refused.key, **refused.values), file=sys.stderr)
        return 1


def _sessions(space, args, hours, known, explicit, show_all=False):
    """The session flags and the screen."""
    problem = sessions.folder_problem(space.sessions)
    if problem:
        print(problem, file=sys.stderr)
        return 1
    if args[:1] == ["--wait"]:
        from redemoinho_cli.features.backlog import wait as session_wait  # local: the session's wake-up, no terminal and no screen
        others = [s.sessions for s in known if s != space and not sessions.folder_problem(s.sessions)]
        return session_wait.main(args[1:], bases=[space.sessions], fallback=[] if explicit else others)
    if args and args != ["--plain"]:
        return _usage()
    if args == ["--plain"] or not (sys.stdin.isatty() and sys.stdout.isatty()):
        print(view.plain(view.load(space), hours))
        return 0
    if not sessions.textual_available():
        print(t("sessions.no_textual"), file=sys.stderr)
        print(view.plain(view.load(space), hours))
        return 1
    from redemoinho_cli.features.backlog.tui import app as backlog_tui  # local: Textual is optional and loads only when the screen opens
    return backlog_tui.run(known, start=space if explicit or len(known) == 1 else None, hours=hours,
                           show_all=show_all)


def _doc(space):
    doc = backlog.document(space.backlog)
    if doc is None:
        print(t("cli.backlog.missing", path=str(space.backlog)), file=sys.stderr)
    return doc


def _status(item):
    reason = item.get("status_reason") or ""
    return f"{item.get('status', '')}: {reason}" if reason else item.get("status", "")


def cmd_list(space, more, **_):
    doc = _doc(space)
    if doc is None:
        return 1
    if not doc["items"]:
        print(t("cli.backlog.empty"))
    for item in backlog.ordered(doc["items"]):
        print(t("cli.backlog.item", id=item["id"], priority=item.get("priority", ""),
                status=_status(item), title=item.get("title", ""))
              + (f"\t[{item['session']}]" if item.get("session") else ""))
    return 0


def cmd_check(space, more, **_):
    doc = _doc(space)
    if doc is None:
        return 1
    found = backlog.issues(doc)
    for key, values in found:
        print(t(key, **values))
    if not found:
        print(t("cli.backlog.check_ok", count=len(doc["items"])))
    return 1 if found else 0


def cmd_parallel(space, more, **_):
    doc = _doc(space)
    if doc is None:
        return 1
    ids = backlog.parallel_ids(doc["items"])
    print("\n".join(str(i) for i in ids) if ids else t("cli.backlog.parallel_empty"))
    return 0


def cmd_show(space, more, **_):
    if len(more) != 1:
        raise ValueError("show")
    doc = _doc(space)
    if doc is None:
        return 1
    item = next((i for i in doc["items"] if i["id"] == _item_id(more[0])), None)
    if item is None:
        print(t("backlog.store.unknown", id=more[0]), file=sys.stderr)
        return 1
    print("\n".join(view.task_detail(item)))
    return 0


def cmd_spaces(space, more, known, hours, show_all=False, **_):
    """The first level as text, by the screen's rule: only the repos that merit a look, `--all` for every one."""
    loaded = [(each, view.load(each)) for each in known]
    hidden = sum(1 for _each, current in loaded if not view.merits_attention(current))
    shown = [(each, current) for each, current in loaded if show_all or view.merits_attention(current)]
    for each, current in shown:
        mark = "*" if each == space else " "
        print(f"{mark} {each.name}\t{view.space_line(current, hours)}")
    if not shown:
        print(t("backlog.spaces.plain_nothing"))
    elif hidden and not show_all:
        print(t("backlog.spaces.plain_hidden", n=hidden))
    return 0


def cmd_handoff(space, more, hours, **_):
    """Hands the repo's state to the next agent tool: plain text from files, nothing from a transcript."""
    if more:
        raise ValueError("handoff")
    print(view.handoff(view.load(space), hours))
    return 0


def cmd_dir(space, more, **_):
    """Prints the space's backlog and session folder (creating the folder 0700), so a session of any
    tool knows where to write without guessing."""
    problem = spaces.ensure_sessions(space)
    if problem:
        print(problem, file=sys.stderr)
        return 1
    print(t("backlog.dir", backlog=str(space.backlog), sessions=str(space.sessions)))
    return 0


def cmd_add(space, more, session, **_):
    refine = "--refine" in more
    words = [w for w in more if w != "--refine"]
    if not words:
        raise ValueError("add")
    fields = {}
    for word in words[1:]:
        name, sep, value = word.partition("=")
        if not sep:
            raise ValueError(word)
        fields[name] = value
    new = store.add(space, words[0], fields, "a refinar" if refine else "refinadas", session)
    print(t("backlog.store.added", id=new))
    return 0


def cmd_set(space, more, session, force, **_):
    if len(more) != 3:
        raise ValueError("set")
    if more[1].strip().lower() == "sessão":
        raise store.StoreError("backlog.store.use_take")
    store.change(space, _item_id(more[0]), more[1], more[2], session, force)
    print(t("backlog.store.saved", id=more[0]))
    return 0


def _need_session(session):
    if not session:
        raise store.StoreError("backlog.store.session")
    return session


def cmd_take(space, more, session, force, **_):
    if len(more) != 1:
        raise ValueError("take")
    store.take(space, _item_id(more[0]), _need_session(session), force)
    print(t("backlog.store.taken_ok", id=more[0], session=session))
    return 0


def cmd_release(space, more, session, force, **_):
    if len(more) != 1:
        raise ValueError("release")
    store.release(space, _item_id(more[0]), _need_session(session), force)
    print(t("backlog.store.released", id=more[0]))
    return 0


def cmd_done(space, more, session, force, **_):
    if len(more) != 1:
        raise ValueError("done")
    store.done(space, _item_id(more[0]), session, force)
    print(t("backlog.store.closed", id=more[0]))
    return 0


def cmd_queue(space, more, session, **_):
    """Print the Fila of one session exactly as the screen lists it."""
    entries = sessions.discover(space.sessions)
    if len(more) > 1:
        raise ValueError("queue")
    slug = more[0] if more else session
    if slug:
        chosen = [e for e in entries if sessions.session_of(e) == slug]
        if not chosen:
            print(t("backlog.queue.unknown", session=slug), file=sys.stderr)
            return 2
        entry = chosen[0]
    else:
        if not entries:
            print(t("backlog.queue.empty"))
            return 0
        entry = max(entries, key=lambda e: e.path.stat().st_mtime)
    if entry.state is None:
        print(t("backlog.queue.invalid", session=sessions.session_of(entry),
                problem=entry.problem or ""), file=sys.stderr)
        return 1
    items = queue.entries(entry.state)
    print(t("backlog.queue.header", session=sessions.session_of(entry), count=len(items)))
    for item in items:
        print(t("backlog.queue.line", position=item["position"], kind=item["kind"],
                status=item["status"], title=queue.title(entry.state, item["node"])))
    return 0


def cmd_discard(space, more, hours, reader, interactive, **_):
    """Drops sessions the person no longer wants: lists what goes, asks for the typed word on a terminal,
    never alone. Without a terminal (an agent's shell) it refuses: discarding is the person's call; a
    session removes its own finished file by itself (rules/sessoes.md)."""
    words = list(more)
    if not interactive:
        print(t("backlog.discard.terminal"), file=sys.stderr)
        return 2
    entries = sessions.discover(space.sessions)
    if words == ["--stale"]:
        chosen = [e for e in entries if sessions.stale(e, hours)]
    elif len(words) == 1:
        chosen = [e for e in entries if sessions.session_of(e) == words[0]]
        if not chosen:
            print(t("sessions.wait.unknown", session=words[0]), file=sys.stderr)
            return 2
    else:
        raise ValueError("discard")
    if not chosen:
        print(t("backlog.discard.none"))
        return 0
    for entry in chosen:
        print(t("backlog.discard.what", session=sessions.session_of(entry),
                files=", ".join(p.name for p in sessions.discard_files(entry))))
    print(t("backlog.discard.keeps"))
    word = t("sessions.danger.word")
    if not _confirm(t("backlog.discard.prompt", word=word), word, reader):
        print(t("backlog.discard.cancelled"))
        return 1
    for entry in chosen:
        sessions.discard(entry)
    print(t("backlog.discard.done", count=len(chosen)))
    return 0


SUBCOMMANDS = {
    "list": cmd_list, "check": cmd_check, "parallel": cmd_parallel, "show": cmd_show,
    "spaces": cmd_spaces, "dir": cmd_dir, "handoff": cmd_handoff, "add": cmd_add, "set": cmd_set, "take": cmd_take,
    "release": cmd_release, "done": cmd_done, "discard": cmd_discard, "queue": cmd_queue,
}
