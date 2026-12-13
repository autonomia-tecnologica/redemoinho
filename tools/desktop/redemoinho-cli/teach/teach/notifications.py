"""Pause dunst while the session runs: its overlay would be recorded by the OBS screen capture."""

from __future__ import annotations

import shutil
import subprocess


class Notifications:
    def __init__(self) -> None:
        self.was_paused: bool | None = None

    def _dunstctl(self, *args: str) -> str | None:
        binary = shutil.which("dunstctl")
        if not binary:
            return None
        try:
            done = subprocess.run(
                [binary, *args], capture_output=True, text=True, timeout=3, check=False
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return done.stdout.strip() if done.returncode == 0 else None

    def mute(self) -> None:
        """Remember the previous state so restore puts it back and never forces it."""
        if self.was_paused is not None:
            return
        state = self._dunstctl("is-paused")
        if state is None:
            return
        self.was_paused = state == "true"
        self._dunstctl("set-paused", "true")

    def restore(self) -> None:
        if self.was_paused is None:
            return
        if not self.was_paused:
            self._dunstctl("set-paused", "false")
        self.was_paused = None
