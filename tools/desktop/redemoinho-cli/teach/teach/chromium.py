"""Chromium processes of one profile: find them and close them."""
from __future__ import annotations

import os
import re
import signal
import time
from pathlib import Path


def chromium_pids(profile: Path, proc: Path = Path("/proc")) -> list[int]:
    """Chromium processes of exactly this profile: `.../chromium` is not `.../chromium-article`."""
    needle = re.compile(re.escape(f"--user-data-dir={profile}") + r"(?=[\0 ]|$)")
    pids = []
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            cmd = (entry / "cmdline").read_bytes().decode("utf-8", "ignore")
        except OSError:
            continue
        if "chromium" in cmd and needle.search(cmd):
            pids.append(int(entry.name))
    return pids


def chromium_running(profile: Path) -> bool:
    return bool(chromium_pids(profile))


def close_chromium(profile: Path, timeout: float = 3.0) -> None:
    """Ends every Chromium of the profile, also one left by an earlier server; kills what stays."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        pids = chromium_pids(profile)
        if not pids:
            return
        for pid in pids:
            try:
                os.kill(pid, sig)
            except OSError:
                pass
        deadline = time.monotonic() + timeout
        while chromium_pids(profile) and time.monotonic() < deadline:
            time.sleep(0.1)
