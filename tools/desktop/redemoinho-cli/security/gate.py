#!/usr/bin/env python3
"""Deterministic gate of the forced rules: the Claude Code hook and the settings renderer.

The gate reads the harness text (HARNESS.md and enforced.yaml) but is not the harness: the text lives
in `harness/` and this mechanism lives in `security/`.

Hook mode (no arguments) reads the hook JSON from stdin. The reminders never break the session: any
error, invalid input or missing session id exits 0 with no decision (fail open). The security part
(PreToolUse on Read, Bash, Glob, Grep, Write, Edit, NotebookEdit: item F11/F12 lists) fails CLOSED:
unreadable rules, an internal error or unparseable stdin deny the call. Events handled:

- SessionStart: injects the installed harness text (HARNESS.md; the old CLAUDE.md + rules/*.md
  layout is still read when HARNESS.md is absent).
- UserPromptSubmit: injects a short reminder derived from item F07 of enforced.yaml.
- PostToolUse (Read): records that a file of the harness was read in this session.
- PreToolUse (security, every file tool and Bash): denies a read of `listas.segredos`, a write to
  `listas.freios` and a Bash command that mentions them (best effort; the sandbox is the OS-level
  enforcement). Runs before everything else, also for subagents, and does not need a session id.
- PreToolUse (Write, Edit, NotebookEdit): denies the write until the harness was read. With no
  harness entry file (HARNESS.md, or the legacy CLAUDE.md) it does not deny: it fails open.
- PreToolUse (AskUserQuestion), the ask gate: a question with a "(Recomendad..." option that is not a
  big decision (header starting with "Grande:" or no Recomendada option) is nudged to be decided by
  the recommended option and logged in $WS_STATE/ask_gate.jsonl. `ask_gate` in config.yaml sets the
  mode: warn (default, adds context), block (denies the call with the same message) or off. Any
  internal error leaves the question alone.
- PreToolUse (Task, Agent), the dispatch gate (item F15): a subagent call must cite an existing
  backlog item (`#N` or `item N`) with `Status: ready` and `Sessão:` of the session; the session is
  `REDEMOINHO_SESSION`. Read-only search and planning (`subagent_type` Explore or Plan) are exempt.
  Without a `backlog/backlog.jsonl` above the working directory there is no item to require and the call passes.
  Fails closed: unreadable rules or an internal error deny the dispatch.

`render` writes settings.json from the enforced.yaml of the harness it points at. It registers the
hooks and translates every item with `tipo: deny` into a permissions.deny entry. The hook command
uses the interpreter exported by the launcher (`WS_PYTHON`) when present, with a plain `python3`
fallback, and quotes the script path.

The harness text directory comes from AT_HARNESS_DIR or --harness (render); the default is derived
from Path.home(). The session state comes from AT_HARNESS_STATE, defaulting under WS_STATE (or
~/.config/ai-workspace/state, the same owner as the workspace state). The old layout
is still read when it is the only one present; nothing is written there. The installed mechanism
directory (`security/`) is resolved by the workspace when it builds the hook command, not here.
Stdlib only, and no import from the CLI package: this file is installed on its own with its `gate_*` modules.
"""
import importlib.util
import json
import os
import sys
from pathlib import Path

USAGE = """usage: gate.py [--help]
       gate.py render [--harness DIR] [--out FILE]

Without arguments it runs as a Claude Code hook reading JSON from stdin.
`render` writes the settings.json derived from the harness enforced.yaml."""

_HERE = Path(__file__).resolve().parent


def _load(name):
    """Load a `gate_*.py` sibling by path, registered under its plain name for the other modules.

    The file is installed on its own, without the CLI on the path: the sibling modules are resolved
    next to this script, never from the working directory."""
    path = _HERE / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"{name}.py not found next to the gate")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_common = _load("gate_common")
_dispatch = _load("gate_dispatch")
_security = _load("gate_security")
_ask = _load("gate_ask")
_render = _load("gate_render")

# --- re-exports: the gate keeps the flat API it had before the split ----------------------------
YamlError = _common.YamlError
yaml_loads = _common.yaml_loads
DEFAULT_HARNESS_DIR = _common.DEFAULT_HARNESS_DIR
LEGACY_HARNESS_DIR = _common.LEGACY_HARNESS_DIR
DEFAULT_CONFIG_DIR = _common.DEFAULT_CONFIG_DIR
LEGACY_CONFIG_DIR = _common.LEGACY_CONFIG_DIR
TILDE_SLASH = _common.TILDE_SLASH
GATE_ITEM_ID = _common.GATE_ITEM_ID
DEFAULT_GATE_TOOLS = _common.DEFAULT_GATE_TOOLS
SUBAGENT_ITEM_ID = _common.SUBAGENT_ITEM_ID
SUBAGENT_TOOLS = _common.SUBAGENT_TOOLS
READ_ONLY_SUBAGENTS = _common.READ_ONLY_SUBAGENTS
SESSION_ENV = _common.SESSION_ENV
BACKLOG_NAME = _common.BACKLOG_NAME
ASK_TOOL = _common.ASK_TOOL
ASK_MODES = _common.ASK_MODES
ASK_DEFAULT_MODE = _common.ASK_DEFAULT_MODE
ASK_RECOMMENDED = _common.ASK_RECOMMENDED
ASK_BIG_HEADER = _common.ASK_BIG_HEADER
SECURITY_TOOLS = _common.SECURITY_TOOLS
READ_TOOLS = _common.READ_TOOLS
WRITE_TOOLS = _common.WRITE_TOOLS
HOOK_SCRIPT = _common.HOOK_SCRIPT

harness_dir = _common.harness_dir
state_dir = _common.state_dir
load_rules = _common.load_rules
find_item = _common.find_item
gate_item = _common.gate_item
gate_tools = _common.gate_tools
_one_line = _common._one_line
session_context = _common.session_context
entry_path = _common.entry_path
_valid_session_id = _common._valid_session_id
harness_was_read = _common.harness_was_read
mark_harness_read = _common.mark_harness_read
path_inside_harness = _common.path_inside_harness
_emit = _common._emit
_deny = _common._deny
_home_dir = _common._home_dir
_base = _common._base
_abs = _common._abs
_list = _common._list
_inside = _common._inside

ITEM_REF = _dispatch.ITEM_REF
ITEM_HEADING = _dispatch.ITEM_HEADING
STATUS_FIELD = _dispatch.STATUS_FIELD
SESSION_FIELD = _dispatch.SESSION_FIELD
find_backlog = _dispatch.find_backlog
read_backlog_items = _dispatch.read_backlog_items
cited_item_ids = _dispatch.cited_item_ids
item_ready = _dispatch.item_ready
subagent_gate = _dispatch.subagent_gate
subagent_tools = _dispatch.subagent_tools
subagent_denial = _dispatch.subagent_denial

security_check = _security.security_check

config_path = _ask.config_path
ask_gate_mode = _ask.ask_gate_mode
ask_nudges = _ask.ask_nudges
handle_ask = _ask.handle_ask

_option = _render._option
_bash_glob = _render._bash_glob
_is_path_pattern = _render._is_path_pattern
_bash_path_entries = _render._bash_path_entries
_tool_glob = _render._tool_glob
_expand_pattern = _render._expand_pattern
deny_entries = _render.deny_entries
sandbox_settings = _render.sandbox_settings
hook_command = _render.hook_command
build_settings = _render.build_settings
render = _render.render


# --- hook mode ---------------------------------------------------------------------------------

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
    parts.append("To install it, run: redemoinho harness update")
    return " ".join(parts)


def _deny_reason(item, tool, entry):
    rule = _one_line(item.get("regra"))
    text = _one_line(item.get("texto"))
    reason = "[gate]"
    if rule:
        reason += f" {rule.rstrip('.')}."
    where = f"{entry} ({text})" if text else str(entry)
    return f"{reason} Read {where} first. {tool} is blocked until the harness is read in this session."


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
        if tool in SECURITY_TOOLS:
            reason = security_check(data, directory)
            if reason:
                _deny(reason)
                return
        if tool == ASK_TOOL:        # the ask gate has its own matcher; it never touches the harness read
            handle_ask(data)
            return
        if tool in SUBAGENT_TOOLS:  # before the subagent exemption: nested dispatch is gated too
            gate = subagent_gate(directory)
            if gate is not None and tool in subagent_tools(gate):
                reason = subagent_denial(data, directory)
                if reason:
                    _deny(reason)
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
    """Reminders fail open; the security part fails closed (see the module docstring)."""
    try:
        data = json.load(sys.stdin)
    except Exception:
        print("gate: entrada do hook ilegivel; negado (falha fechada)", file=sys.stderr)
        sys.exit(2)
    closed = (isinstance(data, dict) and data.get("hook_event_name") == "PreToolUse"
              and data.get("tool_name") in SECURITY_TOOLS + SUBAGENT_TOOLS)
    try:
        handle_hook(data, harness_dir())
    except Exception as error:
        if closed:
            _deny(f"gate de seguranca falhou ({type(error).__name__}: {error}); negado (falha fechada)")


# --- entry point -------------------------------------------------------------------------------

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
