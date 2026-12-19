"""One line format for the files under ~/.cache/teach-helper (server, board, OBS, article).

The logs are read after the fact, when something froze. A timestamp on every line is the
difference between "the board stopped" and "the board stopped at 09:47:55, right after the
third media slide".
"""

from __future__ import annotations

import time


def log(message: str) -> None:
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"{stamp} [teach-helper] {message}", flush=True)
