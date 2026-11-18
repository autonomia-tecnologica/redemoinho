"""Puts a file on the OS clipboard as a file (not as text), so Ctrl+V/Cmd+V in a chat, mail,
a browser upload, etc. attaches it without going through the file manager. `copy_text` puts plain
text on the clipboard instead (the absolute path, to paste as text).

macOS: osascript `set the clipboard to POSIX file`; text goes through pbcopy. Linux: wl-copy
(Wayland) or xclip (X11) with `text/uri-list` for files and `text/plain` for text.
`copy_file` returns "file" or None; `copy_text` returns "text" or None.

The Linux tools may return before the selection is live (wl-copy and xclip fork), so a copy that
succeeded by exit code is read back once; a failure or a divergent read gets one more attempt.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

MAX_ATTEMPTS = 2        # one try plus one retry, for the fork that has not taken the selection yet
VERIFY_TIMEOUT = 2      # seconds; the read-back checks the copy and never holds the caller for long


def _applescript_str(value):
    """AppleScript string literal for `value`: backslash, quote and line/tab controls are escaped."""
    return '"' + (value.replace("\\", "\\\\").replace('"', '\\"')
                  .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")) + '"'


def build_command(path, platform=None, wayland=None, which=shutil.which):
    """(argv, stdin_bytes) that copies `path` as a file, or None if no tool is available.

    The path is made absolute first, so the clipboard entry and the URI name the same file whatever
    the caller's working directory is.
    """
    platform = platform or sys.platform
    absolute = os.path.abspath(path)
    if platform == "darwin":
        return ["osascript", "-e",
                f"set the clipboard to (POSIX file {_applescript_str(absolute)})"], None
    uri = (Path(absolute).as_uri() + "\r\n").encode()
    if platform.startswith("linux"):
        if which("wl-copy"):
            return ["wl-copy", "--type", "text/uri-list"], uri
        if which("xclip"):
            return ["xclip", "-selection", "clipboard", "-t", "text/uri-list"], uri
    return None


def build_text_command(text, platform=None, wayland=None, which=shutil.which):
    """(argv, stdin_bytes) that copies `text` as plain text, or None if no tool is available.

    macOS: pbcopy. Linux: wl-copy (Wayland) or xclip (X11), type text/plain.
    """
    platform = platform or sys.platform
    data = text.encode("utf-8")
    if platform == "darwin":
        return ["pbcopy"], data
    if platform.startswith("linux"):
        if which("wl-copy"):
            return ["wl-copy", "--type", "text/plain"], data
        if which("xclip"):
            return ["xclip", "-selection", "clipboard", "-t", "text/plain"], data
    return None


def build_read_command(cmd, which=None):
    """argv that reads the clipboard back in the type `cmd` wrote, or None when there is no reader."""
    which = which or shutil.which
    if not cmd:
        return None
    if cmd[0] == "xclip" and which("xclip"):
        return ["xclip", "-o", "-selection", "clipboard", "-t", cmd[cmd.index("-t") + 1]]
    if cmd[0] == "wl-copy" and which("wl-paste"):
        return ["wl-paste", "--type", cmd[cmd.index("--type") + 1]]
    return None


def _run(cmd, data):
    try:
        subprocess.run(cmd, input=data, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=5, check=True)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def _verify(built, expected):
    """True when the clipboard reads back as `expected`; no reader or no check means True.

    Any error of the read is a divergence, so it only costs the retry and never raises.
    """
    read = build_read_command(built[0])
    if read is None:
        return True
    try:
        completed = subprocess.run(read, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   timeout=VERIFY_TIMEOUT, check=True)
    except (OSError, subprocess.SubprocessError):
        return False
    return completed.stdout.strip() == expected.strip()


def _copy(built, result):
    """Runs `built` up to `MAX_ATTEMPTS` times and returns `result` when the copy reads back."""
    for _ in range(MAX_ATTEMPTS):
        if _run(*built) and _verify(built, built[1]):
            return result
    return None


def copy_file(path):
    built = build_command(path)
    if built:
        return _copy(built, "file")
    return None


def copy_text(text):
    """Puts `text` on the clipboard as plain text. Returns "text" or None (no tool, or it failed)."""
    built = build_text_command(text)
    if built:
        return _copy(built, "text")
    return None
