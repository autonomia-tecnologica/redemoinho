"""Render mode: `settings.json` from the harness `enforced.yaml`.

It registers the hooks and translates every item with `tipo: deny` into a permissions.deny entry. The
hook command uses the interpreter exported by the launcher (`WS_PYTHON`) when present, with a plain
`python3` fallback, and quotes the script path. The installed mechanism directory (`security/`) is
resolved by the workspace when it builds the hook command, not here.
"""
import json
import os
import shlex
import sys
from pathlib import Path

from gate_common import (
    ASK_TOOL,
    DEFAULT_GATE_TOOLS,
    GATE_ITEM_ID,
    HOOK_SCRIPT,
    READ_TOOLS,
    SECURITY_TOOLS,
    SUBAGENT_ITEM_ID,
    TILDE_SLASH,
    _base,
    _list,
    find_item,
    gate_tools,
    harness_dir,
    load_rules,
)
from gate_dispatch import subagent_tools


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


def _is_path_pattern(pattern):
    return pattern.strip().startswith(("~", "/"))


def _bash_path_entries(pattern):
    """Bash rules for a protected path: any command that names it, via `~` or `$HOME`."""
    base = _base(pattern)
    forms = [base]
    if base.startswith(TILDE_SLASH):
        forms.append("$HOME" + base[1:])
    return [f"Bash(*{form}/*)" for form in forms]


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
                if _is_path_pattern(pattern):
                    # Read rules cover Glob and Grep; Edit rules cover Write and NotebookEdit. A Bash
                    # deny for a path is a text match on the command: the sandbox is the real wall.
                    # Bash is only denied for reads; writes to a brake are denied by the hook and the
                    # sandbox, so a plain `ls` of the path keeps working.
                    if tool == "Bash":
                        if "Read" in tools:
                            candidates = _bash_path_entries(pattern)
                        else:
                            candidates = []
                    else:
                        kind = "Read" if tool in READ_TOOLS else "Edit"
                        candidates = [f"{kind}({pattern.strip()})"]
                    for entry in candidates:
                        if entry not in seen:
                            seen.add(entry)
                            entries.append(entry)
                    continue
                # Claude Code's Edit deny already covers Write; a Write(...) deny entry is never
                # matched and only shows a warning, so it is emitted as Edit(...).
                entry = _tool_glob("Edit" if tool == "Write" else tool, pattern)
                if entry not in seen:
                    seen.add(entry)
                    entries.append(entry)
    return entries


def sandbox_settings(document):
    """`sandbox` block of the settings from the item `tipo: sandbox` and the lists; None without the item."""
    if not any(isinstance(item, dict) and item.get("tipo") == "sandbox" for item in document.get("itens") or []):
        return None
    block = {
        "enabled": True,
        "allowUnsandboxedCommands": False,
        "filesystem": {
            "allowWrite": [_base(v) for v in _list(document, "escrita")],
            "denyWrite": [_base(v) for v in _list(document, "freios")],
            "denyRead": [_base(v) for v in _list(document, "segredos")],
        },
        "network": {"allowedDomains": list(_list(document, "rede"))},
    }
    # Optional list: the few commands the person allows outside the sandbox (the lab needs KVM and
    # AF_UNIX). `allowUnsandboxedCommands` stays false: the agent cannot ask for an escape.
    outside = (document.get("listas") or {}).get("fora_do_sandbox") or []
    if outside:
        block["excludedCommands"] = [str(entry) for entry in outside]
    return block


def hook_command():
    """Hook command line: the launcher's interpreter (WS_PYTHON) with the script path quoted.

    A launcher may export WS_PYTHON before the agent starts because a GUI-launched shell may not have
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
    gate_tools_list = gate_tools(gate) if isinstance(gate, dict) else DEFAULT_GATE_TOOLS
    subagent = find_item(document, SUBAGENT_ITEM_ID)
    subagent_tools_list = (subagent_tools(subagent)
                           if isinstance(subagent, dict) and subagent.get("tipo") == "hook" else [])
    # One group for the F07 reminder, the security gate and the dispatch gate: the hook filters by
    # tool itself.
    gate_matcher = "|".join(dict.fromkeys(list(gate_tools_list) + list(SECURITY_TOOLS)
                                          + list(subagent_tools_list)))
    settings = {
        "permissions": {"deny": deny_entries(document)},
        "hooks": {
            "SessionStart": [{"hooks": [dict(hook)]}],
            "UserPromptSubmit": [{"hooks": [dict(hook)]}],
            "PostToolUse": [{"matcher": "Read", "hooks": [dict(hook)]}],
            "PreToolUse": [{"matcher": gate_matcher, "hooks": [dict(hook)]},
                           {"matcher": ASK_TOOL, "hooks": [dict(hook)]}],
        },
    }
    sandbox = sandbox_settings(document)
    if sandbox is not None:
        settings["sandbox"] = sandbox
    return settings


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


__all__ = [
    "build_settings", "deny_entries", "hook_command", "render", "sandbox_settings", "_tool_glob",
]
