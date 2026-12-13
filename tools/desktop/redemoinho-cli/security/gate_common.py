"""Shared rules, paths and session state of the deterministic gate.

The gate reads the harness text (HARNESS.md and enforced.yaml) but is not the harness: the text
lives in `harness/` and this mechanism lives in `security/`. This module holds the closed constants,
the minimal YAML reader, the harness path resolution, the per-session read markers and the small
path/list helpers that the hook, the security gate, the dispatch gate, the ask gate and the renderer
share. Stdlib only, and no import from the CLI package besides the optional `yaml_min.py` helper.
"""
import json
import os
import sys
import time
from pathlib import Path

DEFAULT_HARNESS_DIR = Path(".local", "share", "ai-workspace", "harness")
LEGACY_HARNESS_DIR = Path(".local", "share", "ai-tmux-workspace", "harness")  # legacy path
DEFAULT_CONFIG_DIR = Path(".config", "ai-workspace")
TILDE_SLASH = "~" + "/"  # joined: a bare literal would read as a fixed user path
LEGACY_CONFIG_DIR = Path(".config", "ai-tmux-workspace")  # legacy path
GATE_ITEM_ID = "F07"
DEFAULT_GATE_TOOLS = ("Write", "Edit", "NotebookEdit")
SUBAGENT_ITEM_ID = "F15"
SUBAGENT_TOOLS = ("Task", "Agent")
READ_ONLY_SUBAGENTS = ("Explore", "Plan")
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
HOOK_SCRIPT = '"$HOME/.local/share/ai-workspace/security/gate.py"'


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
    """Installed harness text directory: argument, AT_HARNESS_DIR, or the default under Path.home().

    The old layout's copy is still read when the new one does not exist; the hook never
    writes to it.
    """
    if override:
        return Path(override).expanduser()
    from_env = os.environ.get("AT_HARNESS_DIR")
    if from_env:
        return Path(from_env).expanduser()
    default = Path.home() / DEFAULT_HARNESS_DIR
    legacy = Path.home() / LEGACY_HARNESS_DIR
    if not default.is_dir() and legacy.is_dir():
        return legacy
    return default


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


def gate_item(directory):
    """F07 when it is an active hook/reminder; None when the harness forbids no read gate."""
    item = find_item(load_rules(directory), GATE_ITEM_ID)
    if not isinstance(item, dict) or item.get("tipo") not in ("lembrete", "hook"):
        return None
    return item


def gate_tools(item):
    tools = [part.strip() for part in str(item.get("alvo") or "").split("|") if part.strip()]
    return tools or list(DEFAULT_GATE_TOOLS)


def _one_line(value, limit=300):
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def session_context(directory):
    directory = Path(directory)
    files = []
    entry = directory / "HARNESS.md"
    if entry.is_file():
        files.append(entry)
    else:
        # Legacy layout: the entry point plus the per-category files.
        entry = directory / "CLAUDE.md"
        if entry.is_file():
            files.append(entry)
        rules = directory / "regras"
        if rules.is_dir():
            files.extend(sorted(path for path in rules.glob("*.md") if path.is_file()))
    sections = []
    for path in files:
        try:
            body = path.read_text(encoding="utf-8")
        except OSError:
            continue
        sections.append(f"## {path.relative_to(directory).as_posix()}\n\n{body}")
    return "\n\n".join(sections)


def entry_path(directory):
    """Absolute path of the harness entry file: HARNESS.md, else the legacy CLAUDE.md; None if neither."""
    base = Path(os.path.abspath(directory))
    for name in ("HARNESS.md", "CLAUDE.md"):
        if (base / name).is_file():
            return base / name
    return None


# --- session state -----------------------------------------------------------------------------

def _valid_session_id(value):
    return (isinstance(value, str) and bool(value) and value not in (".", "..")
            and not any(char in value for char in "/\\\0"))


def _state_path(session_id):
    return state_dir() / "sessions" / f"{session_id}.json"


def _read_state(session_id):
    try:
        data = json.loads(_state_path(session_id).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def harness_was_read(session_id):
    return bool(_read_state(session_id).get("read"))


def mark_harness_read(session_id, relative_path):
    """Atomically marks the session as having read a harness file."""
    path = _state_path(session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = _read_state(session_id)
    files = data.get("files") if isinstance(data.get("files"), list) else []
    if relative_path not in files:
        files.append(relative_path)
    data.update(read=True, files=files, ts=time.time())
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(json.dumps(data), encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def path_inside_harness(file_path, directory):
    try:
        root = os.path.realpath(str(directory))
        target = os.path.realpath(str(file_path))
        return os.path.commonpath([root, target]) == root
    except (ValueError, OSError):
        return False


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
    "BACKLOG_NAME", "DEFAULT_CONFIG_DIR", "DEFAULT_GATE_TOOLS", "DEFAULT_HARNESS_DIR",
    "GATE_ITEM_ID", "HOOK_SCRIPT", "LEGACY_CONFIG_DIR", "LEGACY_HARNESS_DIR", "READ_ONLY_SUBAGENTS",
    "READ_TOOLS", "SECURITY_TOOLS", "SESSION_ENV", "SUBAGENT_ITEM_ID", "SUBAGENT_TOOLS",
    "TILDE_SLASH", "WRITE_TOOLS", "YamlError", "_abs", "_base", "_deny", "_emit", "_home_dir",
    "_inside", "_list", "_one_line", "_valid_session_id", "entry_path", "find_item", "gate_item",
    "gate_tools", "harness_dir", "harness_was_read", "load_rules", "mark_harness_read",
    "path_inside_harness", "session_context", "state_dir", "yaml_loads",
]
