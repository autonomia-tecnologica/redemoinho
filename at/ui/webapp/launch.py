"""The launch (§3, §4): `run`, which puts AT on a port in HTTP, on the folder's
address (: no proxy and no gate here), and everything that sits between
`make_server` and the process's entry that only `run` uses — the address the folder
answers on (`chosen_host`), the probe of whoever already holds the port, and the
SIGTERM turned into Ctrl-C.

Moved out of `app.py` (B-6) without a change of behaviour. `loopback` stays in
`app.py` (the `Handler` reads it) and `run` asks for it there, inside the function: this
module does not import `app` at the top. `app.py` imports the names back.
"""

from __future__ import annotations

import errno
import json
import urllib.request
from typing import Callable

from at import __version__, i18n
from at.core import actors, paths, settings
from at.ui.webapp import keys
from at.ui.webapp.serve import DEFAULT_PORT, HOST, make_server
from at.ui.webapp.watch import start_watch

# The key of `settings.json` that carries the address the folder answers on. It
# is the same shelf `basic_auth` sits on — an adjustment of the installation and
# never a credential — and it is the door for the person who wants AT to listen
# somewhere else: `127.0.0.1` is the default and what this product recommends,
# and what leaving it costs is the environment's security note's to say.
HOST_KEY = "webapp_host"

# The key that carries the port, same shelf and same nature as `HOST_KEY`: an
# environment in front of AT (a proxy, a `tailscale serve`) needs the SAME port on
# every start, and the folder is where that is said once. `--port` wins for one run.
PORT_KEY = "webapp_port"


def chosen_port() -> int:
    """The port the folder answers on — `DEFAULT_PORT` when it chose none.

    A record nobody can read (unparsable settings, a non-integer, a number out
    of 1..65535, a bool) answers the default, as `chosen_host` does.
    """
    try:
        held = settings.get(PORT_KEY)
    except settings.SettingsError:
        return DEFAULT_PORT
    if isinstance(held, str) and held.strip().isdigit():
        held = int(held.strip())
    if isinstance(held, int) and not isinstance(held, bool) and 0 < held < 65536:
        return held
    return DEFAULT_PORT


def chosen_host() -> str:
    """The address the folder answers on — `HOST` when it chose none.

    `HOST_KEY` holds it, and it is an ADJUSTMENT of the installation: no
    credential, nothing proved. A folder that never wrote it answers on
    `127.0.0.1`, which is the default and what this product recommends; a person
    who wants AT somewhere else says it there, or says it for one run with
    `--host`.

    **A record nobody can read answers the default**, the safe side: a settings file that will not parse is
    not a folder that moved its address, and a value that is not a name is not a
    name. What is NOT asked here is whether the address is the loop — that
    question has no answer this module could act on (the docstring says why),
    and asking it would be inventing a rule to enforce.
    """
    try:
        held = settings.get(HOST_KEY)
    except settings.SettingsError:
        return HOST
    return held.strip() if isinstance(held, str) and held.strip() else HOST


# How long `run` waits for whoever already holds the port to answer
# `/api/session` before giving up on knowing who it is. Local and fast: the
# instance on the other end is on THIS machine's loopback (or reached the same
# way the person reaches it), never a wait worth making a person sit through.
INSTANCE_PROBE_TIMEOUT = 0.5


def _instance_version(where: str, port: int) -> str | None:
    """The version of whoever already answers on that port, or `None`.

    Asked over HTTP and never guessed from HOW the thing was started: a loose
    `at-cli webapp`, a machine service and the container of §7c all answer the
    same `/api/session` the same way, so ONE probe covers every case this
    product can meet on a port — nothing here has to tell them apart. `None`
    covers everything that is not that answer: a closed port that only took
    the handshake, a page that is not AT's, a body the session payload never
    takes this shape in.
    """
    request = urllib.request.Request(f"http://{where}:{port}/api/session")
    try:
        with urllib.request.urlopen(request, timeout=INSTANCE_PROBE_TIMEOUT) as answer:
            payload = json.loads(answer.read())
    except (OSError, ValueError):
        return None
    version = payload.get("version") if isinstance(payload, dict) else None
    return version if isinstance(version, str) else None


def _version_order(version: str) -> tuple[int, ...]:
    """A version as the numbers in it, for the one comparison this needs:
    which of two is ahead.

    The same rule `at_deploy/environment.py:order` reads image pins by — but
    not imported from there: `at` does not depend on `at_deploy` (that half
    needs the machine and elevation, this one does not), so the few lines are
    repeated instead of reached for across the line that separates them.
    """
    numbers: list[int] = []
    for part in version.replace("-", ".").replace("_", ".").split("."):
        digits = "".join(character for character in part if character.isdigit())
        if digits:
            numbers.append(int(digits))
    return tuple(numbers)


def _report_taken(where: str, port: int) -> None:
    """The port is somebody else's — and, when that somebody is an AT, which
    version it is and the way out that fits (§3: the pin only moves forward).

    A version this cannot read at all falls back to the plain refusal: named
    port, named way out, nothing guessed about who is holding it. Otherwise
    it is one of three: the SAME version (nothing to do — it is already the
    WebApp this command would have started, loose or as a service, and this
    probe cannot tell which); AHEAD (this at-cli is the one behind, and the
    way out is updating IT); or BEHIND, where the way out is updating the
    instance itself. That word — `at-deploy update` — does not exist yet, so
    this only NAMES the exit and never runs it; once it exists, the missing
    piece is `at-deploy` itself, offered and never fetched, the same way the
    Podman and the `certutil` gaps are (`docs/pt_BR/container.md`).
    """
    url = f"http://{where}:{port}"
    theirs = _instance_version(where, port)
    if theirs is None:
        print(i18n.tr("webapp.port_taken", port=port))
        return
    mine = _version_order(__version__)
    order = _version_order(theirs)
    if order == mine:
        print(i18n.tr("webapp.instance_up", url=url, version=theirs))
    elif order > mine:
        print(i18n.tr("webapp.instance_ahead", url=url, theirs=theirs, mine=__version__))
    else:
        print(i18n.tr("webapp.instance_behind", url=url, theirs=theirs, mine=__version__))


# Who wants to know, AT ONCE, that the server is up: `(url, the announced line)`.
# A surface that says the run as data (`--json`) registers here for the length of
# the run, so the announcement leaves while the server keeps serving.
on_serving: list[Callable[[str, str], None]] = []


def _terminate_as_interrupt() -> Callable[[], None]:
    """Make SIGTERM raise `KeyboardInterrupt` in the main thread; answer the undo."""
    import signal
    import threading

    if threading.current_thread() is not threading.main_thread():
        return lambda: None

    def handler(signum, frame):
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGTERM, handler)
    def restore() -> None:
        signal.signal(signal.SIGTERM, previous)

    return restore


def run(port: int | None = None) -> int:
    """Put AT on `port` (`chosen_port` when none is given), in HTTP, on the address the folder holds (`chosen_host`).

    The launch has no TLS and no edge of its own. The
    address is the loop unless the folder's settings say otherwise, and a folder
    that answers anywhere but the loop needs an actor to enter it: "sem ator
    nenhum o AT não expõe" (§3, Acesso e exposição). A run from the source tree
    does not ask (`paths.source`), and the first start's page is served on the
    loop with nobody there yet.

    The derived keys are read here, once, before anything else (§4, ), and
    the watch starts with the server: a daemon thread born here and
    gone with the process, and NOT in `make_server`, so the route tests stay free
    of an hour the machine chose.
    """
    from at.i18n import tr

    # `loopback` is in `app.py` (the `Handler` reads it there); `app` imports this
    # module, so it is asked late.
    from at.ui.webapp.app import loopback

    keys.boot()
    if port is None:
        port = chosen_port()

    # WHETHER THIS RUN ASKS. The bundle always asks; a run from the source tree
    # does not (`paths.source` says why).
    asks = not paths.source()

    where = chosen_host()

    # "Sem ator nenhum o AT não expõe" (§3): asked only of a run that ASKS and only
    # when the address is not the loop. The engine's row does not count — it does
    # not enter, the person does (`actors.can_expose`).
    if asks and not actors.can_expose() and not loopback(where):
        print(tr("webapp.no_admin"))
        return 1

    try:
        server = make_server(port, where, asks=asks)
    except OSError as error:
        if error.errno != errno.EADDRINUSE:
            raise
        # Somebody else holds the port: `_report_taken` names who, and the way out.
        _report_taken(where, port)
        return 1

    url = f"http://{where}:{port}"
    serving = tr("webapp.serving", url=url)
    print(serving)
    for listener in list(on_serving):
        listener(url, serving)
    # AND WHETHER THIS RUN ASKS, said out loud (`asks`), in the language on screen.
    if not asks:
        print(tr("webapp.source_open"))
    # The watch, kept by the process that is already up. A DAEMON: it dies with
    # the server. `server` travels with it so the page's vigia reaches the
    # `Broadcaster`.
    start_watch()
    # SIGTERM is how a service manager stops this process: without turning it into
    # the Ctrl-C below, the `finally` would not run and the checker's JVM would
    # outlive AT.
    restore = _terminate_as_interrupt()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        # Ctrl-C is how a person stops a server; it is not a failure.
        pass
    finally:
        restore()
        server.server_close()
    return 0
