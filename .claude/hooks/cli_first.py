#!/usr/bin/env python3
"""PreToolUse (Bash), only for sessions in this repository: the house is reached through `redemoinho`.

Refuses a direct `ssh`, `scp`, `sshfs` or `ansible-playbook` and names the command to use instead.
It keeps an AI session on the path by mistake; it is not a security barrier (`auth login` is).
"""
import json
import re
import shlex
import sys

USE = ("Use a CLI: `redemoinho status`, `redemoinho logs <nome>`, `redemoinho deploy nas` "
       "(com `redemoinho auth login`). Sem comando para o que precisa? Proponha um, ou peça à pessoa.")
WRAPPERS = {"env", "timeout", "nohup", "nice", "command", "exec", "time", "xargs", "setsid", "stdbuf",
            "then", "do", "else", "if", "while", "!"}
SHELLS = {"sh", "bash", "zsh"}
LOCAL = re.compile(r"(^|@)(localhost|127\.0\.0\.1)$")
HARMLESS = {"--syntax-check", "--list-tasks", "--list-tags", "--list-hosts", "--version", "--help"}


def segments(command):
    """Words of each command in the line; heredoc bodies are data, not commands."""
    command = re.sub(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?\n\s*\2\b", r"\3", command, flags=re.S)
    command = command.replace("\\\n", " ").replace("$(", " ; ").replace("`", " ; ").replace("\n", " ; ")
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    words = []
    for word in lexer:
        if word and set(word) <= set("();&|"):
            yield words
            words = []
        else:
            words.append(word)
    yield words


def program_of(words):
    """(program name, its arguments), skipping assignments and wrappers such as `timeout 30`."""
    index = 0
    while index < len(words):
        word = words[index]
        name = word.rsplit("/", 1)[-1]
        if re.match(r"\w+=", word) or name in WRAPPERS or word.startswith("-") or word[:1].isdigit():
            index += 1
            continue
        return name, words[index + 1:]
    return "", []


def refused(command, depth=0):
    """The name of the first direct remote command in the line, or None."""
    try:
        found = list(segments(command))
    except ValueError:
        return None
    for words in found:
        name, args = program_of(words)
        if name in SHELLS and depth < 3:
            for flag, script in zip(args, args[1:]):
                if re.fullmatch(r"-\w*c", flag):
                    inner = refused(script, depth + 1)
                    if inner:
                        return inner
        if name == "ansible-playbook" and not HARMLESS & set(args):
            return name
        if name in {"ssh", "scp", "sshfs"} and not any(LOCAL.search(a.split(":")[0]) for a in args):
            if args and args[0] not in {"-V", "-G"}:
                return name
        if name == "tailscale" and "ssh" in [a for a in args if not a.startswith("-")][:1]:
            return "tailscale ssh"
    return None


def main():
    try:
        command = json.load(sys.stdin)["tool_input"]["command"]
    except (ValueError, KeyError, TypeError):
        return 0
    name = refused(str(command))
    if name is None:
        return 0
    print(f"`{name}` direto é barrado neste repositório. {USE}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
