#!/usr/bin/env python3
"""Herdr popup with the live agents of the current workspace.

The list is `herdr agent list`, called directly (no adapter and no own server). Herdr 0.9.5 names
the agent in `agent` and its state in `agent_status`; older fixtures use `name`, `state` and `kind`,
which stay as fallbacks. The current workspace comes from `HERDR_PLUGIN_CONTEXT_JSON` or
`HERDR_WORKSPACE_ID`. This script only reads: it starts no agent, sends no input and closes no pane
or session.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("HERDR_PLUGIN_ROOT") or Path(__file__).resolve().parent).resolve()
TIMEOUT = 30


def workspace_root():
    """Nearest parent with `bin/workspace`; the plugin may be linked from a subfolder."""
    for candidate in (PLUGIN_ROOT, *PLUGIN_ROOT.parents):
        if (candidate / "bin" / "workspace").is_file():
            return candidate
    return PLUGIN_ROOT


SRC = workspace_root() / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

try:
    from i18n import t
except Exception:                       # run outside the workspace: keep the failure readable
    def t(key, **kw):
        return key.format(**kw) if kw else key


def _context():
    raw = os.environ.get("HERDR_PLUGIN_CONTEXT_JSON", "")
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _workspace_id(context):
    value = context.get("workspace_id") or context.get("workspace")
    if isinstance(value, dict):
        value = value.get("workspace_id")
    if isinstance(value, str) and value:
        return value
    return os.environ.get("HERDR_WORKSPACE_ID", "")


def _json_object(text):
    """Herdr may print warnings around the JSON object; read the last object."""
    try:
        data = json.loads(text)
    except ValueError:
        start, end = (text or "").find("{"), (text or "").rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            data = json.loads(text[start:end + 1])
        except ValueError:
            return None
    return data if isinstance(data, dict) else None


def _short(text, limit=300):
    return " ".join((text or "").split())[:limit]


def _agents(text):
    data = _json_object(text)
    result = data.get("result") if isinstance(data, dict) else None
    agents = result.get("agents") if isinstance(result, dict) else None
    return agents if isinstance(agents, list) else None


def _field(entry, *keys):
    """First non-empty value among `keys`; the real schema comes first, old names are fallbacks."""
    for key in keys:
        value = entry.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def _line(entry):
    name = _field(entry, "agent", "name")
    state = _field(entry, "agent_status", "state")
    kind = _field(entry, "kind")
    pane = _field(entry, "pane_id")
    title = _field(entry, "terminal_title_stripped", "terminal_title")
    marker = "*" if entry.get("focused") is True else " "
    return f"{state:<8} {marker}{name:<20} {kind:<8} {pane:<10} {title}"


def _wait():
    if os.environ.get("HERDR_ENV") != "1" or not sys.stdin.isatty():
        return
    try:
        input(t("sessions.plugin.footer"))
    except (EOFError, KeyboardInterrupt):
        print()


def main(argv=None):
    binary = os.environ.get("HERDR_BIN_PATH") or shutil.which("herdr")
    if not binary:
        print(t("sessions.plugin.herdr_missing"))
        return 0
    try:
        run = subprocess.run([binary, "agent", "list"], capture_output=True, text=True,
                             timeout=TIMEOUT, env=dict(os.environ))
    except (OSError, subprocess.SubprocessError) as error:
        print(t("sessions.plugin.failed", error=str(error)))
        return 0
    if run.returncode != 0:
        print(t("sessions.plugin.failed", error=_short(run.stderr) or _short(run.stdout)))
        return 0
    agents = _agents(run.stdout)
    if agents is None:
        print(t("sessions.plugin.bad_response"))
        return 0
    workspace = _workspace_id(_context())
    if workspace:
        agents = [entry for entry in agents
                  if isinstance(entry, dict) and entry.get("workspace_id") == workspace]
    else:
        agents = [entry for entry in agents if isinstance(entry, dict)]
    print(t("sessions.plugin.title", count=len(agents)))
    if not agents:
        print(t("sessions.plugin.empty"))
        _wait()
        return 0
    print(t("sessions.plugin.columns"))
    for entry in sorted(agents, key=lambda item: _field(item, "agent", "name")):
        print(_line(entry))
    _wait()
    return 0


if __name__ == "__main__":
    sys.exit(main())
