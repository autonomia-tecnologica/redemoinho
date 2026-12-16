"""Security gate that fails CLOSED (items F11/F12).

Every file tool and Bash is checked before anything else, also for subagents, and it does not need a
session id. It denies a read of `listas.segredos`, a write to `listas.freios` and a Bash command that
mentions them (best effort; the sandbox is the OS-level enforcement). Unreadable rules, unparseable
input or an internal error deny the call.
"""
import os
import re

from gate_common import (
    READ_TOOLS,
    TILDE_SLASH,
    WRITE_TOOLS,
    _abs,
    _base,
    _home_dir,
    _inside,
    _list,
    load_rules,
)

_MUTATING = re.compile(
    r"(>|\btee\b|\bmv\b|\bcp\b|\brm\b|\bln\b|\bsed\s+(-\S*\s+)*-\S*i|\bchmod\b|\bchown\b|"
    r"\btouch\b|\binstall\b|\bdd\b|\btruncate\b|\brsync\b|\bmkdir\b|\bunlink\b|"
    r"\bgit\s+(?:config|checkout|restore|reset|apply)\b|"
    r"\bsystemctl\b|\bpython3?\b|\bperl\b|\bruby\b|\bnode\b)")

# The rule sources are the person's: the session proposes through the CLI but never writes them.
_ENVIRONMENT_FILE = re.compile(
    r"(?:^|[\s'\"=(/<>|;&)\]])(?:\./)?docs/harness/environment\.json(?![\w.-])"
    r"|(?:^|[\s'\"=(/<>|;&)\]])(?:\./)?instance/harness/environment[^/\s'\"`;|&()<>]*\.json(?![\w.-])")
ENVIRONMENT_REASON = ("escrita nas fontes de regras do ambiente de IA negada: "
                      "docs/harness/environment.json e instance/harness/environment*.json são da pessoa "
                      "(`redemoinho harness approve`); a sessão propõe")


# `git push` is already denied by permission; this only makes the denial name the approved way (har-187).
_GIT_OPTION = r"(?:-C\s+\S+|-c\s+\S+|--(?:git-dir|work-tree|namespace|config-env|super-prefix)(?:=|\s+)\S+|--?[\w-]+(?:=\S+)?)"
_GIT_PUSH = re.compile(
    rf"(?:^|&&|\|\||[;|\n])\s*(?:(?:env|command)\s+(?:\S+=\S+\s+)*)?(?:[^\s;&|]*/)?git"
    rf"(?:\s+{_GIT_OPTION})*\s+push(?![\w-])")
PUSH_REASON = ("git push é negado à sessão: envie a branch atual e abra o PR com `redemoinho publish` "
               "(comando sozinho; --dry-run mostra antes). Não peça para a pessoa rodar o push (har-187)")


def _mention(command, pattern):
    """True when a shell command text names the protected path: `~`, `$HOME`, `${HOME}` or absolute."""
    base = _base(pattern)
    rel = base[2:] if base.startswith(TILDE_SLASH) else None
    forms = []
    if rel is not None:
        for prefix in ("~", r"\$HOME", r"\$\{HOME\}", re.escape(_home_dir())):
            forms.append(prefix + "/" + re.escape(rel))
    else:
        forms.append(re.escape(base))
    return any(re.search(form + r"(?![\w.-])", command) for form in forms)


def _target_paths(tool, tool_input):
    keys = ("file_path", "notebook_path", "path", "pattern") if tool in READ_TOOLS else ("file_path", "notebook_path")
    found = []
    for key in keys:
        value = tool_input.get(key)
        if isinstance(value, str) and value.strip():
            if key == "pattern" and tool != "Glob":
                continue
            found.append(value.strip())
    return found


def security_check(data, directory):
    """Reason to deny the tool call, or None. Raises on unreadable rules: the caller fails closed."""
    tool = data.get("tool_name")
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        raise ValueError("tool_input is not an object")
    document = load_rules(directory)
    secrets = _list(document, "segredos")
    brakes = _list(document, "freios")
    if tool == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str):
            raise ValueError("Bash command is not a string")
        for pattern in secrets:
            if _mention(command, pattern):
                return f"leitura de {_base(pattern)} negada: segredo da pessoa (F11); a pessoa roda isso fora da sessão"
        if _MUTATING.search(command):
            for pattern in brakes:
                if _mention(command, pattern):
                    return f"escrita em {_base(pattern)} negada: é um freio do ambiente (F12); a pessoa altera fora da sessão"
            if _ENVIRONMENT_FILE.search(command):
                return ENVIRONMENT_REASON
        if _GIT_PUSH.search(command):
            return PUSH_REASON
        return None
    for raw in _target_paths(tool, tool_input):
        text = raw
        if text.startswith("~"):
            text = _home_dir() + text[1:]
        if not os.path.isabs(text):
            text = os.path.join(data.get("cwd") or os.getcwd(), text)
        path = os.path.realpath(text)
        if tool in READ_TOOLS:
            for pattern in secrets:
                if _inside(path, _abs(pattern)):
                    return f"leitura de {_base(pattern)} negada: segredo da pessoa (F11)"
        elif tool in WRITE_TOOLS:
            for pattern in brakes:
                if _inside(path, _abs(pattern)):
                    return f"escrita em {_base(pattern)} negada: é um freio do ambiente (F12)"
            if _ENVIRONMENT_FILE.search(path.replace(os.sep, "/")):
                return ENVIRONMENT_REASON
    return None


__all__ = ["security_check"]
