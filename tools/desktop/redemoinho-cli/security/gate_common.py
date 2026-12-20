"""Shared rules, paths and session state of the deterministic gate.

The gate reads the installed policy (`enforced.yaml`) and is not the harness: the policy lives in
`harness/` and this mechanism lives in `security/`. This module holds the closed constants, the minimal YAML reader,
the harness path resolution and the small path/list helpers that the hook, the security gate, the
dispatch gate, the ask gate and the renderer share. Stdlib only, and no import from the CLI package
besides the optional `yaml_min.py` helper.
"""
import json
import os
import sys
from pathlib import Path

DEFAULT_HARNESS_DIR = Path(".local", "share", "forced-harness", "harness")
DEFAULT_CONFIG_DIR = Path(".config", "forced-harness")
TILDE_SLASH = "~" + "/"  # joined: a bare literal would read as a fixed user path
SUBAGENT_ITEM_ID = "F15"
SUBAGENT_TOOLS = ("Task", "Agent")
READ_ONLY_SUBAGENTS = ("Explore", "Plan", "web-fetch")
SESSION_ENV = "REDEMOINHO_SESSION"
BACKLOG_NAME = Path("backlog") / "backlog.jsonl"
ASK_TOOL = "AskUserQuestion"
ASK_MODES = ("warn", "block", "off")
ASK_DEFAULT_MODE = "warn"
ASK_RECOMMENDED = "(Recomendad"
ASK_BIG_HEADER = "Grande:"
SECURITY_TOOLS = ("Read", "Glob", "Grep", "Bash", "Write", "Edit", "NotebookEdit")
READ_TOOLS = ("Read", "Glob", "Grep")
WRITE_TOOLS = ("Write", "Edit", "NotebookEdit")
HOOK_SCRIPT = '"$HOME/.local/share/forced-harness/security/gate.py"'


# --- minimal YAML reader (stdlib only) ---------------------------------------------------------
# Shared with the CLI: redemoinho_cli/base/yaml_min.py. Installed, it sits next to this file; in the
# checkout it is loaded from that folder. It imports nothing from the rest of the package.

def _load_yaml_min():
    here = Path(__file__).resolve().parent
    for folder in (here, here.parent / "redemoinho_cli" / "base"):
        if (folder / "yaml_min.py").is_file():
            if str(folder) not in sys.path:
                sys.path.insert(0, str(folder))
            import yaml_min
            return yaml_min
    raise ImportError("yaml_min.py not found next to the gate")


_yaml_min = _load_yaml_min()
YamlError = _yaml_min.YamlError
yaml_loads = _yaml_min.loads


# --- paths and harness data --------------------------------------------------------------------

def harness_dir(override=None):
    """Installed harness directory (policy): argument, AT_HARNESS_DIR, or the default under home."""
    if override:
        return Path(override).expanduser()
    from_env = os.environ.get("AT_HARNESS_DIR")
    if from_env:
        return Path(from_env).expanduser()
    return Path.home() / DEFAULT_HARNESS_DIR


def state_dir():
    """Directory of the per-session read markers (and of the ask-gate log)."""
    if os.environ.get("AT_HARNESS_STATE"):
        return Path(os.environ["AT_HARNESS_STATE"]).expanduser()
    base = os.environ.get("WS_STATE")
    if base:
        return Path(base).expanduser() / "harness"
    override = os.environ.get("AT_WS_CONFIG")
    folder = (Path(override).expanduser().parent if override
              else Path.home() / DEFAULT_CONFIG_DIR)
    return folder / "state" / "harness"


def load_rules(directory):
    """Parsed enforced.yaml of the given harness; empty mapping when it is not there."""
    document = yaml_loads((Path(directory) / "enforced.yaml").read_text(encoding="utf-8"))
    return document if isinstance(document, dict) else {}


def find_item(document, item_id):
    for item in document.get("itens") or []:
        if isinstance(item, dict) and str(item.get("id")) == item_id:
            return item
    return None


# --- session state -----------------------------------------------------------------------------

def _valid_session_id(value):
    return (isinstance(value, str) and bool(value) and value not in (".", "..")
            and not any(char in value for char in "/\\\0"))


# --- hook output and protected-path helpers ----------------------------------------------------

def _emit(payload):
    sys.stdout.write(json.dumps(payload) + "\n")


def _deny(event_reason):
    _emit({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": event_reason}})


def _home_dir():
    return os.path.realpath(os.environ.get("HOME") or str(Path.home()))


def _base(pattern):
    """`~/.ssh/**` -> `~/.ssh`: the directory (or file) a list entry protects."""
    text = pattern.strip()
    return text[:-3] if text.endswith("/**") else text


def _abs(pattern):
    base = _base(pattern)
    if base.startswith("~"):
        base = _home_dir() + base[1:]
    return os.path.realpath(base)


def _list(document, name):
    values = (document.get("listas") or {}).get(name)
    if not isinstance(values, list) or not values or not all(isinstance(v, str) and v.strip() for v in values):
        raise ValueError(f"listas.{name} missing or empty in enforced.yaml")
    return values


def _inside(path, base):
    return path == base or path.startswith(base.rstrip("/") + "/")


__all__ = [
    "ASK_BIG_HEADER", "ASK_DEFAULT_MODE", "ASK_MODES", "ASK_RECOMMENDED", "ASK_TOOL",
    "BACKLOG_NAME", "DEFAULT_CONFIG_DIR", "DEFAULT_HARNESS_DIR", "HOOK_SCRIPT",
    "READ_ONLY_SUBAGENTS", "READ_TOOLS", "SECURITY_TOOLS", "SESSION_ENV",
    "SUBAGENT_ITEM_ID", "SUBAGENT_TOOLS", "TILDE_SLASH", "WRITE_TOOLS", "YamlError", "_abs",
    "_base", "_deny", "_emit", "_home_dir", "_inside", "_list", "_valid_session_id", "find_item",
    "harness_dir", "load_rules", "state_dir", "yaml_loads",
]
