"""The watch: the thread that seals the Vault's folder (`start_watch` raises the
daemon thread, and `beat` is the loop it runs: the Vault's `Watcher`). It
schedules nothing and writes no table.

Nothing here knows the `Handler`: the only thing it asks of the server is its
`events` broadcaster. `app.py` imports the names back.
"""

from __future__ import annotations

import threading
import time
from typing import Callable

from atchi import i18n
from atchi.core import strongbox
from atchi.ui.webapp import keys

# The watch's thread, by name. It is named because a thread with no name is a
# thread nobody can find: a person reading a dump of the process, and the test
# that proves the RAW server does not start one.
WATCH_THREAD = "at-watch"

# How long one pass waits before the next, in seconds: a minute, on the minute's
# grid (`_rest`).
CADENCE_SECONDS = 60.0


def start_watch() -> None:
    """The watch, on its feet: the daemon thread that `beat` runs.

    One function because two starts need the same thread: `run`, and the local
    mode (`atchi.ui.webapp.local`).
    """
    threading.Thread(target=beat, daemon=True, name=WATCH_THREAD).start()


def beat(times: int | None = None,
         pause: Callable[[float], None] = time.sleep) -> None:
    """The watch's rhythm: one pass, then the cadence, over and over.

    It is a THREAD and not a loop inside `serve_forever`: the two do not know
    each other, so a pass neither waits for a request nor blocks one.

    **A pass that raises does not take the watch down.** A watch that stopped is
    a Vault that stopped sealing with it, and nobody to say so — so the failure
    is said (in Atchi's words, with the machine's message inside) and the rhythm
    goes on.

    **The Vault's `Watcher` is born once, here**: it holds the folder's picture
    and the writes still settling between two rounds, so it has to be the SAME
    object across the whole rhythm. A fresh one every round would never see a
    write settle, because settling is read against the round before.

    `times` and `pause` are the seams a test drives, so the pass is proven
    without sleeping through a cadence.
    """
    watcher = strongbox.Watcher()
    done = 0
    while times is None or done < times:
        try:
            watcher.tick(keys.strongbox_key())
        except Exception as error:  # noqa: BLE001 — the watch does not die of a pass
            print(i18n.tr("webapp.clock_failed", error=error))
        done += 1
        if times is None or done < times:
            pause(_rest(CADENCE_SECONDS))


def _rest(period: float) -> float:
    """The seconds until the next boundary of `period` — the beat lands ON the
    grid instead of drifting a little later with every pass.

    A step that drifts (the cadence PLUS the pass's work, every pass) ends up
    skipping a whole minute; sleeping to the NEXT boundary resets the drift on
    every pass.
    """
    return period - (time.time() % period)
