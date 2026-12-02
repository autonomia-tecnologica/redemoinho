"""`redemoinho completion bash|zsh|fish`: shell completion generated from `commands.json`.

The allowlist is the single source of command names, descriptions and subcommands; nothing here
lists a command by hand, so a new entry in the file shows up in every shell.
"""
import json
import sys
from pathlib import Path

from i18n import t

ROOT = Path(__file__).resolve().parent.parent
COMMANDS_FILE = ROOT / "commands.json"
PROGRAM = "redemoinho"
SHELLS = ("bash", "zsh", "fish")


def load():
    """Name -> {description, subcommands} for every entry, sorted by name."""
    data = json.loads(COMMANDS_FILE.read_text(encoding="utf-8"))
    entries = data.get("commands", {})
    return {name: {"description": entries[name].get("description", ""),
                   "subcommands": entries[name].get("subcommands", {})}
            for name in sorted(entries)}


def _quote(text):
    return "'" + text.replace("'", "'\\''") + "'"


def bash_script(commands):
    cases = "".join(
        f"    {name}) COMPREPLY=( $(compgen -W {_quote(' '.join(sorted(entry['subcommands'])))} -- \"$cur\") ) ;;\n"
        for name, entry in commands.items() if entry["subcommands"])
    names = " ".join(commands)
    return (f"# {PROGRAM} completion (generated: {PROGRAM} completion bash)\n"
            f"_{PROGRAM}_completion() {{\n"
            "  local cur=\"${COMP_WORDS[COMP_CWORD]}\"\n"
            "  if [ \"$COMP_CWORD\" -eq 1 ]; then\n"
            f"    COMPREPLY=( $(compgen -W {_quote(names)} -- \"$cur\") )\n"
            "    return\n"
            "  fi\n"
            "  case \"${COMP_WORDS[1]}\" in\n"
            f"{cases}"
            "  esac\n"
            "}\n"
            f"complete -F _{PROGRAM}_completion {PROGRAM}\n")


def zsh_script(commands):
    top = "".join(f"    {_quote(name + ':' + entry['description'].replace(':', ' -'))}\n"
                  for name, entry in commands.items())
    cases = ""
    for name, entry in commands.items():
        if entry["subcommands"]:
            subs = "".join(f"        {_quote(sub + ':' + text.replace(':', ' -'))}\n"
                           for sub, text in sorted(entry["subcommands"].items()))
            cases += (f"    {name})\n      local -a subs\n      subs=(\n{subs}      )\n"
                      "      _describe -t subcommands 'subcommand' subs ;;\n")
    return (f"#compdef {PROGRAM}\n"
            f"# {PROGRAM} completion (generated: {PROGRAM} completion zsh)\n"
            f"_{PROGRAM}() {{\n"
            "  local -a commands\n"
            f"  commands=(\n{top}  )\n"
            "  if (( CURRENT == 2 )); then\n"
            "    _describe -t commands 'command' commands\n"
            "    return\n"
            "  fi\n"
            "  case \"$words[2]\" in\n"
            f"{cases}"
            "  esac\n"
            "}\n"
            f"compdef _{PROGRAM} {PROGRAM}\n")


def fish_script(commands):
    lines = [f"# {PROGRAM} completion (generated: {PROGRAM} completion fish)",
             f"complete -c {PROGRAM} -f"]
    for name, entry in commands.items():
        lines.append(f"complete -c {PROGRAM} -n '__fish_use_subcommand' -a {name} "
                     f"-d {_quote(entry['description'])}")
        for sub, text in sorted(entry["subcommands"].items()):
            lines.append(f"complete -c {PROGRAM} -n '__fish_seen_subcommand_from {name}' "
                         f"-a {sub} -d {_quote(text)}")
    return "\n".join(lines) + "\n"


RENDERERS = {"bash": bash_script, "zsh": zsh_script, "fish": fish_script}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1 or argv[0] not in SHELLS:
        print(t("completion.usage", program=PROGRAM), file=sys.stderr)
        return 2
    try:
        commands = load()
    except (OSError, ValueError) as error:
        print(t("completion.error", error=str(error)), file=sys.stderr)
        return 1
    sys.stdout.write(RENDERERS[argv[0]](commands))
    return 0


if __name__ == "__main__":
    sys.exit(main())
