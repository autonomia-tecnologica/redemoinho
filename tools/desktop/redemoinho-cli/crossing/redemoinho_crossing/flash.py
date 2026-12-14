"""Writes the firmware to a board in safe mode. The only code that writes to the drive."""

import os
import subprocess
import threading
from pathlib import Path

FIRMWARE = Path(__file__).resolve().parents[1] / "firmware"
ORDER = ("protocol.py", "code.py", "boot.py")  # boot.py last: it is what hides the drive


def find_drives(mounts="/proc/mounts"):
    """FAT mounts that CircuitPython wrote to; the volume label can be lost."""
    drives = []
    try:
        lines = Path(mounts).read_text(encoding="utf-8").splitlines()
    except OSError:
        return drives
    for line in lines:
        parts = line.split()
        if len(parts) > 2 and parts[2] == "vfat":
            folder = Path(parts[1].replace("\\040", " "))
            try:
                text = (folder / "boot_out.txt").read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if "CircuitPython" in text:
                drives.append(folder)
    return drives


def board_name(drive):
    text = (drive / "boot_out.txt").read_text(encoding="utf-8", errors="replace")
    return next((line.split(":", 1)[1] for line in text.splitlines() if line.startswith("Board ID:")), "?")


def uncommitted():
    """True when the firmware about to be written differs from the last commit."""
    try:
        result = subprocess.run(["git", "-C", str(FIRMWARE), "status", "--porcelain", "--", "."],
                                capture_output=True, text=True, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError):
        return True
    return bool(result.stdout.strip())


def write(drive, firmware=FIRMWARE, progress=lambda done, total: None):
    for index, name in enumerate(ORDER):
        data = (firmware / name).read_bytes()
        with open(drive / name, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if (drive / name).read_bytes() != data:
            raise OSError(f"{name} differs after writing")
        progress(index + 1, len(ORDER))


class Job:
    """One flash at a time; the thread is not a daemon, so closing the page waits for it."""

    def __init__(self):
        self.state, self.done, self.thread = "idle", 0, None
        self._lock = threading.Lock()

    def start(self):
        """(started, message key)."""
        with self._lock:
            if self.thread and self.thread.is_alive():
                return False, "flash.busy"
            drives = find_drives()
            if len(drives) != 1:
                return False, "flash.no_drive" if not drives else "flash.many_drives"
            self.state, self.done = "writing", 0
            self.thread = threading.Thread(target=self._run, args=(drives[0],))
            self.thread.start()
        return True, "flash.writing"

    def _run(self, drive):
        try:
            write(drive, progress=lambda done, total: setattr(self, "done", done))
        except OSError:
            self.state = "failed"
        else:
            self.state = "written"
