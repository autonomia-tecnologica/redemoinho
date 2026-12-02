#!/usr/bin/env python3
"""Deterministic gate of the forced rules: the Claude Code hook and the settings renderer.

The gate reads the harness text (HARNESS.md and enforced.yaml) but is not the harness: the text lives
in `harness/` and this mechanism lives in `security/`.

Hook mode (no arguments) reads the hook JSON from stdin and never breaks the session: any error,
invalid input or missing session id exits 0 with no decision (fail open). Events handled:

- SessionStart: injects the installed harness text (HARNESS.md; the old CLAUDE.md + regras/*.md
  layout is still read when HARNESS.md is absent).
- UserPromptSubmit: injects a short reminder derived from  of enforced.yaml.
- PostToolUse (Read): records that a file of the harness was read in this session.
- PreToolUse (Write, Edit, NotebookEdit): denies the write until the harness was read. With no
  harness entry file (HARNESS.md, or the legacy CLAUDE.md) it does not deny: it fails open.
- PreToolUse (AskUserQuestion), the ask gate: a question with a "(Recomendad..." option that is not a
  big decision (header starting with "Grande:" or no Recomendada option) is nudged to be decided by
  the recommended option and logged in $WS_STATE/ask_gate.jsonl. `ask_gate` in config.yaml sets the
  mode: warn (default, adds context), block (denies the call with the same message) or off. Any
  internal error leaves the question alone.

`render` writes settings.json from the enforced.yaml of the harness it points at. It registers the
hooks and translates every item with `tipo: deny` into a permissions.deny entry. The hook command
uses the interpreter exported by the launcher (`WS_PYTHON`) when present, with a plain `python3`
fallback, and quotes the script path.

The harness text directory comes from AT_HARNESS_DIR or --harness (render); the default is derived
from Path.home(). The session state comes from AT_HARNESS_STATE, defaulting under WS_STATE (or
~/.config/ai-workspace/state, the same owner as the workspace state). The old layout
is still read when it is the only one present; nothing is written there. The installed mechanism
directory (`security/`) is resolved by the workspace when it builds the hook command, not here.
Stdlib only, and no import from src/: this file is installed on its own.
"""
import json
import os
import re
import shlex
import sys
import time
from pathlib import Path

DEFAULT_HARNESS_DIR = Path(".local", "share", "ai-workspace", "harness")
LEGACY_HARNESS_DIR = Path(".local", "share", "ai-tmux-workspace", "harness")  # legacy path
DEFAULT_CONFIG_DIR = Path(".config", "ai-workspace")
LEGACY_CONFIG_DIR = Path(".config", "ai-tmux-workspace")  # legacy path
GATE_ITEM_ID = "F07"
DEFAULT_GATE_TOOLS = ("Write", "Edit", "NotebookEdit")
ASK_TOOL = "AskUserQuestion"
ASK_MODES = ("warn", "block", "off")
ASK_DEFAULT_MODE = "warn"
ASK_RECOMMENDED = "(Recomendad"
ASK_BIG_HEADER = "Grande:"
HOOK_SCRIPT = '"$HOME/.local/share/ai-workspace/security/gate.py"'

USAGE = """usage: gate.py [--help]
       gate.py render [--harness DIR] [--out FILE]

Without arguments it runs as a Claude Code hook reading JSON from stdin.
`render` writes the settings.json derived from the harness enforced.yaml."""


# --- minimal YAML reader (stdlib only) ---------------------------------------------------------
# Supports the subset used by enforced.yaml: block mappings and sequences, plain and quoted
# scalars, one-line flow sequences of scalars, and # comments.

class YamlError(ValueError):
    pass


_INT = re.compile(r"[-+]?\d+")
_FLOAT = re.compile(r"[-+]?(\d+\.\d*|\.\d+)([eE][-+]?\d+)?")
_QUOTED_KEY = re.compile(r'"(?:[^"\\]|\\.)*"|\'(?:[^\']|\'\')*\'')
_RESERVED = "&*!|>%@`"
_NULLS = ("", "~", "null", "Null", "NULL")
_BOOLS = {"true": True, "True": True, "TRUE": True, "false": False, "False": False, "FALSE": False}


def _strip_comment(text):
    quote, i = None, 0
    while i < len(text):
        c = text[i]
        if quote == '"':
            if c == "\\":
                i += 2
                continue
            if c == '"':
                quote = None
        elif quote == "'":
            if c == "'":
                quote = None
        elif c in "\"'" and (i == 0 or text[i - 1] in " [,:-"):
            quote = c
        elif c == "#" and (i == 0 or text[i - 1] in " \t"):
            return text[:i].rstrip()
        i += 1
    return text.rstrip()


def _content_lines(text):
    lines = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = _strip_comment(raw)
        if not line.strip():
            continue
        lead = line[:len(line) - len(line.lstrip())]
        if "\t" in lead:
            raise YamlError(f"line {number}: tab used for indentation")
        if line.strip() in ("---", "...") or line.lstrip().startswith("%"):
            raise YamlError(f"line {number}: documents and directives are not supported")
        lines.append([number, len(line) - len(line.lstrip(" ")), line.strip()])
    return lines


def _split_key(text):
    match = _QUOTED_KEY.match(text)
    if match:
        end = match.end()
        if text[end:end + 1] != ":" or text[end + 1:end + 2] not in ("", " "):
            return None
        return _scalar(match.group()), text[end + 1:].strip()
    match = re.search(r":(\s|$)", text)
    if not match or text.startswith(("[", "{", "- ")) or text == "-":
        return None
    key = text[:match.start()].strip()
    if not key:
        return None
    return key, text[match.end():].strip()


def _flow_parts(text):
    parts, current, quote, i = [], "", None, 0
    while i < len(text):
        c = text[i]
        if quote == '"':
            current += c
            if c == "\\" and i + 1 < len(text):
                current += text[i + 1]
                i += 2
                continue
            if c == '"':
                quote = None
        elif quote == "'":
            current += c
            if c == "'":
                quote = None
        elif c == ",":
            parts.append(current.strip())
            current = ""
        else:
            if c in "\"'" and not current.strip():
                quote = c
            current += c
        i += 1
    parts.append(current.strip())
    return parts


def _value(text):
    if text.startswith("["):
        if not text.endswith("]"):
            raise YamlError("flow sequence must fit on one line")
        inside = text[1:-1].strip()
        return [] if not inside else [_scalar(part) for part in _flow_parts(inside)]
    if text == "{}":
        return {}
    if text.startswith("{"):
        raise YamlError("flow mappings are not supported")
    return _scalar(text)


def _scalar(text):
    if text.startswith('"'):
        try:
            value, end = json.JSONDecoder().raw_decode(text)
        except ValueError:
            raise YamlError("invalid double-quoted string")
        if text[end:].strip():
            raise YamlError("text after a quoted string")
        return value
    if text.startswith("'"):
        if len(text) < 2 or not text.endswith("'"):
            raise YamlError("unterminated single-quoted string")
        body = text[1:-1]
        if "'" in body.replace("''", ""):
            raise YamlError("invalid single-quoted string")
        return body.replace("''", "'")
    if text[:1] in _RESERVED:
        raise YamlError(f"unsupported syntax: {text[0]}")
    if text in _NULLS:
        return None
    if text in _BOOLS:
        return _BOOLS[text]
    if _INT.fullmatch(text):
        return int(text)
    if _FLOAT.fullmatch(text):
        return float(text)
    return text


class _Reader:
    def __init__(self, lines):
        self.lines = lines
        self.i = 0

    def current(self):
        return self.lines[self.i] if self.i < len(self.lines) else None

    def block(self, indent):
        _, _, text = self.lines[self.i]
        if text == "-" or text.startswith("- "):
            return self.sequence(indent)
        return self.mapping(indent)

    def child(self, indent):
        current = self.current()
        if current and current[1] > indent:
            return self.block(current[1])
        return None

    def sequence(self, indent):
        items = []
        while (current := self.current()) and current[1] == indent and (
                current[2] == "-" or current[2].startswith("- ")):
            number, _, text = current
            rest = text[1:].lstrip()
            if not rest:
                self.i += 1
                items.append(self.child(indent))
            elif _split_key(rest) is not None:
                column = indent + (len(text) - len(rest))
                self.lines[self.i] = [number, column, rest]
                items.append(self.block(column))
            else:
                self.i += 1
                items.append(_value(rest))
        if (current := self.current()) and current[1] > indent:
            raise YamlError(f"line {current[0]}: bad indentation")
        return items

    def mapping(self, indent):
        result = {}
        while (current := self.current()) and current[1] == indent:
            number, _, text = current
            if text == "-" or text.startswith("- "):
                break
            pair = _split_key(text)
            if pair is None:
                raise YamlError(f"line {number}: expected 'key: value'")
            key, rest = pair
            if key in result:
                raise YamlError(f"line {number}: duplicate key {key!r}")
            self.i += 1
            if rest:
                result[key] = _value(rest)
            else:
                following = self.current()
                if following and following[1] == indent and (
                        following[2] == "-" or following[2].startswith("- ")):
                    result[key] = self.sequence(indent)
                else:
                    result[key] = self.child(indent)
        if (current := self.current()) and current[1] > indent:
            raise YamlError(f"line {current[0]}: bad indentation")
        return result


def yaml_loads(text):
    lines = _content_lines(text)
    if not lines:
        return None
    if len(lines) == 1 and lines[0][1] == 0 and lines[0][2] in ("{}", "[]"):
        return _value(lines[0][2])
    if lines[0][1] != 0:
        raise YamlError(f"line {lines[0][0]}: bad indentation")
    reader = _Reader(lines)
    result = reader.block(0)
    if reader.i != len(lines):
        raise YamlError(f"line {lines[reader.i][0]}: bad indentation")
    return result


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


# --- hook mode ---------------------------------------------------------------------------------

def _emit(payload):
    sys.stdout.write(json.dumps(payload) + "\n")


def _prompt_context(item, entry, read):
    rule = _one_line(item.get("regra"))
    text = _one_line(item.get("texto"))
    gated = _one_line(", ".join(gate_tools(item)))
    where = f"{entry} ({text})" if text else str(entry)
    parts = ["[gate]"]
    if rule:
        parts.append(rule.rstrip(".") + ".")
    parts.append(f"Read {where} before writing.")
    parts.append("Harness read in this session." if read else
                 f"Harness not read in this session yet; {gated} blocked until then.")
    return " ".join(parts)


def _missing_context(item, missing):
    rule = _one_line(item.get("regra"))
    parts = ["[gate]"]
    if rule:
        parts.append(rule.rstrip(".") + ".")
    parts.append(f"The harness file does not exist at {missing}; Write, Edit and NotebookEdit are not blocked.")
    parts.append("To install it, run: workspace config update --apply")
    return " ".join(parts)


def _deny_reason(item, tool, entry):
    rule = _one_line(item.get("regra"))
    text = _one_line(item.get("texto"))
    reason = "[gate]"
    if rule:
        reason += f" {rule.rstrip('.')}."
    where = f"{entry} ({text})" if text else str(entry)
    return f"{reason} Read {where} first. {tool} is blocked until the harness is read in this session."


# --- ask gate (AskUserQuestion) ----------------------------------------------------------------

def config_path():
    override = os.environ.get("AT_WS_CONFIG")
    if override:
        return Path(override).expanduser()
    default = Path.home() / DEFAULT_CONFIG_DIR / "config.yaml"
    legacy = Path.home() / LEGACY_CONFIG_DIR / "config.yaml"
    if not default.is_file() and legacy.is_file():
        return legacy
    return default


def ask_gate_mode():
    """`ask_gate` from config.yaml: warn (default), block or off. Missing or invalid means warn."""
    try:
        document = yaml_loads(config_path().read_text(encoding="utf-8"))
        value = document.get("ask_gate") if isinstance(document, dict) else None
    except Exception:
        return ASK_DEFAULT_MODE
    return value if value in ASK_MODES else ASK_DEFAULT_MODE


def _is_big(question):
    """A big decision: header starting with "Grande:", or no option carrying the Recomendada mark."""
    header = str(question.get("header") or "")
    options = question.get("options") or []
    recommended = any(ASK_RECOMMENDED in str(option.get("label") or "")
                      for option in options if isinstance(option, dict))
    return header.startswith(ASK_BIG_HEADER) or not recommended


def ask_nudges(data):
    """The questions the gate nudges: they have a Recomendada option and are not a big decision."""
    questions = (data.get("tool_input") or {}).get("questions")
    if not isinstance(questions, list):
        return []
    return [question for question in questions if isinstance(question, dict) and not _is_big(question)]


def _log_ask(data, nudges, mode):
    """One JSON line per nudged question in $WS_STATE/ask_gate.jsonl: session, repo, header, question.
    The option texts are never written."""
    base = os.environ.get("WS_STATE")
    folder = Path(base).expanduser() if base else Path.home() / DEFAULT_CONFIG_DIR / "state"
    folder.mkdir(parents=True, exist_ok=True)
    cwd = data.get("cwd")
    repo = Path(cwd).name if isinstance(cwd, str) and cwd else ""
    session = data.get("session_id") if _valid_session_id(data.get("session_id")) else ""
    with (folder / "ask_gate.jsonl").open("a", encoding="utf-8") as log:
        for question in nudges:
            row = {"ts": time.time(), "mode": mode, "session": session, "repo": repo,
                   "header": str(question.get("header") or ""),
                   "question": str(question.get("question") or "")}
            log.write(json.dumps(row, ensure_ascii=False) + "\n")


def _ask_message(nudges):
    headers = "; ".join(str(q.get("header") or q.get("question") or "?") for q in nudges)
    return ("[gate] Ask gate: these questions have a Recomendada option and are not a big decision "
            f"({headers}). Do not ask the user: pick the Recomendada option and record it as "
            "`Decidido (pela sessão, por padrão)`.")


def handle_ask(data):
    """Warns (or blocks, with ask_gate: block) on a nudged question. Never breaks the question: any
    internal error leaves the tool call alone (fail open for this matcher only)."""
    try:
        nudges = ask_nudges(data)
        if not nudges:
            return
        mode = ask_gate_mode()
        if mode == "off":
            return
        try:
            _log_ask(data, nudges, mode)
        except Exception:
            pass    # the log is a record, not a requirement: the nudge still goes out
        message = _ask_message(nudges)
        if mode == "block":
            _emit({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": message}})
        else:
            _emit({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "additionalContext": message}})
    except Exception:
        return


def handle_hook(data, directory):
    if not isinstance(data, dict):
        return
    event = data.get("hook_event_name")
    if event == "SessionStart":
        context = session_context(directory)
        if context:
            _emit({"hookSpecificOutput": {
                "hookEventName": "SessionStart", "additionalContext": context}})
        return
    if event == "UserPromptSubmit":
        item = gate_item(directory)
        if item is None:
            return
        entry = entry_path(directory)
        if entry is None:
            context = _missing_context(item, Path(os.path.abspath(directory)) / "HARNESS.md")
        else:
            session_id = data.get("session_id")
            read = _valid_session_id(session_id) and harness_was_read(session_id)
            context = _prompt_context(item, entry, read)
        _emit({"hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit", "additionalContext": context}})
        return
    if event == "PostToolUse":
        if data.get("tool_name") != "Read":
            return
        session_id = data.get("session_id")
        if not _valid_session_id(session_id):
            return
        file_path = (data.get("tool_input") or {}).get("file_path")
        if not isinstance(file_path, str) or not file_path:
            return
        directory = Path(directory)
        if path_inside_harness(file_path, directory):
            try:
                relative = Path(os.path.realpath(file_path)).relative_to(os.path.realpath(directory))
            except (ValueError, OSError):
                relative = Path(os.path.basename(file_path))
            mark_harness_read(session_id, relative.as_posix())
        return
    if event == "PreToolUse":
        tool = data.get("tool_name")
        if not isinstance(tool, str):
            return
        if tool == ASK_TOOL:        # the ask gate has its own matcher; it never touches the harness read
            handle_ask(data)
            return
        session_id = data.get("session_id")
        if not _valid_session_id(session_id):
            return
        if data.get("agent_id"):     # subagent: reliable marker, exempt from the gate
            return
        item = gate_item(directory)
        if item is None or tool not in gate_tools(item):
            return
        entry = entry_path(directory)
        if entry is None:       # no harness file to read: fail open, the write passes
            return
        if harness_was_read(session_id):
            return
        _emit({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": _deny_reason(item, tool, entry),
        }})


def run_hook():
    try:
        data = json.load(sys.stdin)
        handle_hook(data, harness_dir())
    except Exception:
        return      # fail open: the hook never breaks the session


# --- render mode -------------------------------------------------------------------------------

def _option(argv, name):
    for index, argument in enumerate(argv):
        if argument == name and index + 1 < len(argv):
            return argv[index + 1]
        if argument.startswith(name + "="):
            return argument.split("=", 1)[1]
    return None


def _bash_glob(pattern):
    glob = pattern.strip()
    return glob[:-2] + ":*" if glob.endswith(" *") else glob


def _tool_glob(tool, pattern):
    if tool == "Bash":
        return f"Bash({_bash_glob(pattern)})"
    glob = pattern.strip()
    if not glob.startswith(("./", "/", "~")):
        glob = "./" + glob
    return f"{tool}({glob})"


def _expand_pattern(document, pattern):
    """Patterns for a deny item: `@name` reads the list `name` from the top-level `listas`.

    The list is data of the forced rules; the rule only names the category. A missing list produces
    no entry (the committed settings.json stays the fallback) instead of a literal `@name` pattern.
    """
    if not pattern.startswith("@"):
        return [pattern]
    values = (document.get("listas") or {}).get(pattern[1:])
    if not isinstance(values, list):
        return []
    return [value for value in values if isinstance(value, str) and value.strip()]


def deny_entries(document):
    """permissions.deny entries of every item with `tipo: deny`, in declaration order."""
    entries, seen = [], set()
    for item in document.get("itens") or []:
        if not isinstance(item, dict) or item.get("tipo") != "deny":
            continue
        tools = [part.strip() for part in str(item.get("alvo") or "").split("|") if part.strip()]
        patterns = item.get("padrao")
        patterns = patterns if isinstance(patterns, list) else [patterns]
        expanded = []
        for pattern in patterns:
            if isinstance(pattern, str) and pattern.strip():
                expanded.extend(_expand_pattern(document, pattern.strip()))
        for pattern in expanded:
            for tool in tools:
                # Claude Code's Edit deny already covers Write; a Write(...) deny entry is never
                # matched and only shows a warning, so it is emitted as Edit(...).
                entry = _tool_glob("Edit" if tool == "Write" else tool, pattern)
                if entry not in seen:
                    seen.add(entry)
                    entries.append(entry)
    return entries


def hook_command():
    """Hook command line: the launcher's interpreter (WS_PYTHON) with the script path quoted.

    `workspace` exports WS_PYTHON before the agent starts because a GUI-launched shell may not have
    Homebrew on PATH. `shlex.quote` leaves a plain name untouched and quotes a path with spaces, so a
    standalone render (WS_PYTHON unset) still produces the historical `python3 "$HOME/..."` command.
    """
    python = os.environ.get("WS_PYTHON")
    if python:
        return f"{shlex.quote(python)} {HOOK_SCRIPT}"
    # A standalone render (no launcher) still has to work on a Mac: the hook is a shell command,
    # so resolve the launcher's interpreter at run time and fall back to `python3`.
    return f'"${{WS_PYTHON:-python3}}" {HOOK_SCRIPT}'


def build_settings(document):
    hook = {"type": "command", "command": hook_command()}
    gate = find_item(document, GATE_ITEM_ID)
    gate_matcher = "|".join(gate_tools(gate)) if isinstance(gate, dict) else "|".join(DEFAULT_GATE_TOOLS)
    return {
        "permissions": {"deny": deny_entries(document)},
        "hooks": {
            "SessionStart": [{"hooks": [dict(hook)]}],
            "UserPromptSubmit": [{"hooks": [dict(hook)]}],
            "PostToolUse": [{"matcher": "Read", "hooks": [dict(hook)]}],
            "PreToolUse": [{"matcher": gate_matcher, "hooks": [dict(hook)]},
                           {"matcher": ASK_TOOL, "hooks": [dict(hook)]}],
        },
    }


def render(argv):
    try:
        directory = harness_dir(_option(argv, "--harness"))
        output = _option(argv, "--out")
        target = (Path(output).expanduser() if output
                  else Path(__file__).resolve().parent / "settings.json")
        settings = build_settings(load_rules(directory))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(settings, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                          encoding="utf-8")
        print(target)
        return 0
    except Exception as error:
        print(f"render failed: {error}", file=sys.stderr)
        return 2


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ("-h", "--help"):
        print(USAGE)
        return 0
    if argv and argv[0] == "render":
        return render(argv[1:])
    run_hook()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
