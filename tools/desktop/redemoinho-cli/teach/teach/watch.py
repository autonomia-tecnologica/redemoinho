"""Closing the board window ends the session."""

from __future__ import annotations

import os
import signal
import time

from teach import config
from teach.chromium import chromium_running


def watch_board(shared: "Shared") -> None:
    """Closing the board window ends the session: closes the OBS we started and exits.

    OBS is only an add-on of the board, so the person never needs a separate `stop`.
    """
    profile = config.expand(shared.cfg["board"]["user_data_dir"])
    seen = False
    while True:
        time.sleep(1.0)
        if not shared.started:
            seen = False
            continue
        if chromium_running(profile):
            seen = True
            continue
        if seen:
            print("[teach-helper] lousa fechada; encerrando OBS e servidor", flush=True)
            try:
                shared.stop_runtime()
            finally:
                config.clear_state()
                os.kill(os.getpid(), signal.SIGTERM)
            return
