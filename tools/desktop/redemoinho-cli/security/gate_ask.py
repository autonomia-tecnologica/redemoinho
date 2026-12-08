"""Ask gate (AskUserQuestion).

A question with a "(Recomendad..." option that is not a big decision (header starting with "Grande:"
or no Recomendada option) is nudged to be decided by the recommended option and logged in
`$WS_STATE/ask_gate.jsonl`. `ask_gate` in config.yaml sets the mode: warn (default, adds context),
block (denies the call with the same message) or off. Any internal error leaves the question alone.
"""
import json
import os
import time
from pathlib import Path

from gate_common import (
    ASK_BIG_HEADER,
    ASK_DEFAULT_MODE,
    ASK_MODES,
    ASK_RECOMMENDED,
    DEFAULT_CONFIG_DIR,
    LEGACY_CONFIG_DIR,
    _emit,
    _valid_session_id,
    yaml_loads,
)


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


__all__ = ["ask_gate_mode", "ask_nudges", "config_path", "handle_ask"]
