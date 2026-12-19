"""The board window process: start, stop, restart and watch it.

Kept apart from the server so `server.py` stays about state, OBS and HTTP. The window is
Chromium in kiosk mode; the article uses `chromium-article`, so the profile compare must
be exact (see `teach.chromium`).
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

from teach import config
from teach.chromium import chromium_running, close_chromium
from teach.log import log


class BoardProcess:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.proc: subprocess.Popen | None = None
        self.port = 0
        self.hidden = False  # away from its monitor during the desktop scene

    def profile(self) -> Path:
        return config.expand(self.cfg["board"]["user_data_dir"])

    def running(self) -> bool:
        return chromium_running(self.profile())

    def start(self, port: int) -> None:
        self.port = port
        if self.proc is not None and self.proc.poll() is None:
            return
        profile = self.profile()
        close_chromium(profile)  # a leftover board points to an old server
        profile.mkdir(parents=True, exist_ok=True)
        log_path = config.CACHE / "board.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        url = f"http://127.0.0.1:{port}/"
        binary = shutil.which(self.cfg["board"].get("chromium", "chromium"))
        if not binary:
            raise RuntimeError("Chromium não encontrado no PATH")
        with log_path.open("ab") as out:
            self.proc = subprocess.Popen(
                [
                    binary,
                    f"--app={url}",
                    "--kiosk",
                    f"--user-data-dir={profile}",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--password-store=basic",
                    "--ozone-platform-hint=auto",
                    "--autoplay-policy=no-user-gesture-required",
                    "--hide-scrollbars",
                    "--disable-session-crashed-bubble",
                ],
                stdout=out,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )

    def stop(self) -> None:
        proc, self.proc = self.proc, None
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
        close_chromium(self.profile())

    def restart_if_dead(self) -> None:
        time.sleep(0.4)  # give the live page a chance to reload itself first
        proc = self.proc
        if proc is not None and proc.poll() is None:
            return
        self.proc = None
        try:
            log("lousa parada; reiniciando")
            self.start(self.port)
        except Exception as exc:
            log(f"lousa não reiniciou: {type(exc).__name__}: {exc}")

    def watch(self, shared) -> None:
        """Closing the board window ends the session: closes the OBS we started and exits.

        OBS is only an add-on of the board, so the person never needs a separate `stop`.
        Two seconds of grace cover a reload before the session is killed.
        """
        seen = False
        misses = 0
        while True:
            time.sleep(1.0)
            if not shared.started:
                seen = False
                misses = 0
                continue
            if self.running():
                seen = True
                misses = 0
                continue
            if not seen:
                continue
            misses += 1
            if misses < 3:
                continue
            log("lousa fechada; encerrando OBS e servidor")
            try:
                shared.stop_runtime()
            finally:
                config.clear_state()
                os.kill(os.getpid(), signal.SIGTERM)
            return
