#!/usr/bin/env python3
"""PreToolUse(Bash): block any godot invocation that could open a window on the user's screen.

Allowed: --headless, or xvfb-run with `env -u DISPLAY -u WAYLAND_DISPLAY`.
Exit 2 = deny (message on stderr goes back to the model).
"""
import json, os, re, sys

try:
    cmd = json.load(sys.stdin).get("tool_input", {}).get("command", "") or ""
except Exception:
    sys.exit(0)

WRAPPERS = {"env", "timeout", "xvfb-run", "nice", "sudo", "command", "exec", "time", "stdbuf", "ionice"}

def invokes_godot(segment: str) -> bool:
    toks = re.split(r"\s+", segment.strip())
    i = 0
    while i < len(toks):
        if i > 0 and toks[i - 1] == "-u":  # argument of `env -u NAME`
            i += 1
            continue
        t = toks[i].lstrip("({`")
        if not t:
            i += 1
            continue
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t):  # VAR=value
            i += 1
            continue
        base = os.path.basename(t)
        if re.fullmatch(r"godot[0-9._-]*", base):
            return True
        if base in WRAPPERS or t.startswith("-") or re.fullmatch(r"[0-9.]+[smhd]?", t):
            i += 1  # wrapper, its flag, or its numeric arg
            continue
        return False
    return False

segments = re.split(r"[;&|\n]+|\$\(|`", cmd)
if not any(invokes_godot(s) for s in segments):
    sys.exit(0)

headless = re.search(r"(^|\s)--headless(\s|$)", cmd) is not None
unset = (
    re.search(r"\benv\b[^;&|]*-u\s+DISPLAY\b", cmd)
    and re.search(r"\benv\b[^;&|]*-u\s+WAYLAND_DISPLAY\b", cmd)
)
if headless and unset and "xvfb-run" not in cmd:
    sys.exit(0)

sys.stderr.write(
    "BLOCKED: godot may only run as one of:\n"
    "  1) env -u DISPLAY -u WAYLAND_DISPLAY godot --headless --path godot -s <script> ...   (bot / physics / tests)\n"
    "  2) ~/.claude/hooks/godot-capture-sandbox.sh --path godot -s tools/capture.gd -- --map casa-10km --start 21:25 --times 21:30 --settle 10 --out <dir>   (screenshots, sandboxed)\n"
    "Never run a windowed godot or xvfb-run directly: it opened a window on the user's screen.\n"
)
sys.exit(2)
