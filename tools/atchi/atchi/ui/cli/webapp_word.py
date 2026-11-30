"""`atchi webapp` — the app on the folder's loop, in HTTP."""

from __future__ import annotations

from atchi.ui.cli.common import reject as _reject
from atchi.ui.cli.common import reject_unknown as _reject_unknown


def _webapp(rest: list[str]) -> int:
    """`atchi webapp run --port N` puts Atchi on `127.0.0.1:N` (, fatia A).

    No Caddy, no gate and no sorteio here: the TLS and the identity that reach Atchi
    from outside are the instance's infra now (ARCH §7b), not this command's. The
    address is the folder's own (`chosen_host`), which is the loop unless the
    settings say otherwise. `--port` and `--porta` are the same flag.
    """
    from atchi.ui.webapp import app as webapp

    args = rest[1:] if rest[:1] == ["run"] else rest
    port: int | None = None  # None: the folder's `webapp_port`, else the default

    while args:
        flag, args = args[0], args[1:]
        if flag not in ("--port", "--porta"):
            return _reject_unknown(flag)
        if not args:
            return _reject("webapp")
        value, args = args[0], args[1:]
        if not value.isdigit():
            return _reject("webapp")
        chosen = int(value)
        if not 0 < chosen < 65536:
            return _reject("webapp")
        port = chosen

    return webapp.run(port)
