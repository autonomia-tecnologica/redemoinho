"""`redemoinho completion bash|zsh|fish`: shell completion generated from `commands.json`.

The allowlist is the single source of command names, descriptions and subcommands; nothing here
lists a command by hand, so a new entry in the file shows up in every shell.

The installed file is a shim, not a copy of the tree: it asks `redemoinho completion <shell>
--body` for the generated function and caches it in `~/.cache/redemoinho/`, refreshing the cache
when `commands.json` or this file changes. The command tree lives in the repository and never goes
stale in the installation.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from i18n import t  # noqa: E402
from redemoinho_cli.app import allowlist  # noqa: E402
from redemoinho_cli.ext import loader  # noqa: E402

COMMANDS_FILE = ROOT / "commands.json"
GENERATOR_FILE = Path(__file__).resolve()
PROGRAM = "redemoinho"
GENERATED = f"_{PROGRAM}_generated"
SHELLS = ("bash", "zsh", "fish")
GLOBAL_WORDS = ("list", "--help", "--version")


def load():
    """Name -> {description, subcommands} for core and extension commands, sorted by name."""
    data = allowlist.load_allowlist()
    catalog = loader.load_catalog(data.commands, data.extensions, ROOT.parent.parent.parent)
    return loader.metadata(catalog)


def _quote(text):
    return "'" + text.replace("'", "'\\''") + "'"


def _describe(name, text):
    return f"    {_quote(name + ':' + text.replace(':', ' -'))}\n"


def bash_body(commands):
    def case(name, entry):
        words = _quote(" ".join(sorted(entry["subcommands"])))
        return f"    {name}) COMPREPLY=( $(compgen -W {words} -- \"$cur\") ) ;;\n"

    cases = "".join(case(name, entry) for name, entry in commands.items()
                    if entry["subcommands"])
    names = " ".join([*commands, *GLOBAL_WORDS])
    return (f"{GENERATED}() {{\n"
            "  local cur=\"${COMP_WORDS[COMP_CWORD]}\"\n"
            "  if [ \"$COMP_CWORD\" -eq 1 ]; then\n"
            f"    COMPREPLY=( $(compgen -W {_quote(names)} -- \"$cur\") )\n"
            "    return\n"
            "  fi\n"
            "  case \"${COMP_WORDS[1]}\" in\n"
            f"{cases}"
            "  esac\n"
            "}\n")


def bash_script(commands):
    return (f"# {PROGRAM} completion (generated: {PROGRAM} completion bash)\n"
            + bash_body(commands)
            + f"complete -F {GENERATED} {PROGRAM}\n")


def zsh_body(commands):
    top = "".join(_describe(name, entry["description"]) for name, entry in commands.items())
    top += _describe("list", t("completion.list"))
    top += _describe("--help", t("completion.help"))
    top += _describe("--version", t("completion.version"))
    cases = ""
    for name, entry in commands.items():
        if entry["subcommands"]:
            subs = "".join(_describe(sub, text)
                           for sub, text in sorted(entry["subcommands"].items()))
            cases += (f"    {name})\n      local -a subs\n      subs=(\n{subs}      )\n"
                      "      _describe -t subcommands 'subcommand' subs ;;\n")
    return (f"{GENERATED}() {{\n"
            "  local -a commands\n"
            f"  commands=(\n{top}  )\n"
            "  if (( CURRENT == 2 )); then\n"
            "    _describe -t commands 'command' commands\n"
            "    return\n"
            "  fi\n"
            "  case \"$words[2]\" in\n"
            f"{cases}"
            "  esac\n"
            "}\n")


def zsh_script(commands):
    return (f"#compdef {PROGRAM}\n"
            f"# {PROGRAM} completion (generated: {PROGRAM} completion zsh)\n"
            + zsh_body(commands)
            + f"compdef {GENERATED} {PROGRAM}\n")


def fish_script(commands):
    lines = [f"# {PROGRAM} completion (generated: {PROGRAM} completion fish)",
             f"complete -c {PROGRAM} -f",
             f"complete -c {PROGRAM} -n '__fish_use_subcommand' -a list "
             f"-d {_quote(t('completion.list'))}",
             f"complete -c {PROGRAM} -s h -l help -d {_quote(t('completion.help'))}",
             f"complete -c {PROGRAM} -s V -l version -d {_quote(t('completion.version'))}"]
    for name, entry in commands.items():
        lines.append(f"complete -c {PROGRAM} -n '__fish_use_subcommand' -a {name} "
                     f"-d {_quote(entry['description'])}")
        for sub, text in sorted(entry["subcommands"].items()):
            lines.append(f"complete -c {PROGRAM} -n '__fish_seen_subcommand_from {name}' "
                         f"-a {sub} -d {_quote(text)}")
    return "\n".join(lines) + "\n"


RENDERERS = {"bash": bash_script, "zsh": zsh_script, "fish": fish_script}
BODY_RENDERERS = {"bash": bash_body, "zsh": zsh_body}


def zsh_shim(cli_root=ROOT):
    """The zsh completion shim: an autoload function that reads and caches the generated body."""
    source_file = _quote(str(Path(cli_root) / "commands.json"))
    generator_file = _quote(str(GENERATOR_FILE))
    return (
        f"#compdef {PROGRAM}\n"
        f"# {PROGRAM} completion: shim; a árvore vem de `{PROGRAM} completion zsh --body`.\n"
        f"local source_file={source_file}\n"
        f"local generator_file={generator_file}\n"
        f"local cache=\"${{XDG_CACHE_HOME:-$HOME/.cache}}/{PROGRAM}/completion.zsh\"\n"
        "if [[ ! -r $cache || $source_file -nt $cache || $generator_file -nt $cache ]]; then\n"
        "  command mkdir -p -- \"${cache:h}\" 2>/dev/null\n"
        f"  {PROGRAM} completion zsh --body >| \"$cache\" 2>/dev/null || return 1\n"
        "fi\n"
        "source \"$cache\"\n"
        f"{GENERATED}\n")


def bash_shim(cli_root=ROOT):
    """The bash completion shim: a function that reads and caches the generated body."""
    source_file = _quote(str(Path(cli_root) / "commands.json"))
    generator_file = _quote(str(GENERATOR_FILE))
    cache = f"\"${{XDG_CACHE_HOME:-$HOME/.cache}}/{PROGRAM}/completion.bash\""
    return (
        f"# {PROGRAM} completion: shim; a árvore vem de `{PROGRAM} completion bash --body`.\n"
        f"_{PROGRAM}_source_file={source_file}\n"
        f"_{PROGRAM}_generator_file={generator_file}\n"
        f"_{PROGRAM}_cache={cache}\n"
        f"_{PROGRAM}_completion() {{\n"
        f"  if [[ ! -r $_{PROGRAM}_cache || $_{PROGRAM}_source_file -nt $_{PROGRAM}_cache"
        f" || $_{PROGRAM}_generator_file -nt $_{PROGRAM}_cache ]]; then\n"
        f"    command mkdir -p \"${{_{PROGRAM}_cache%/*}}\" 2>/dev/null\n"
        f"    {PROGRAM} completion bash --body >| \"$_{PROGRAM}_cache\" 2>/dev/null || return 1\n"
        "  fi\n"
        f"  source \"$_{PROGRAM}_cache\"\n"
        f"  {GENERATED}\n"
        "}\n"
        f"complete -F _{PROGRAM}_completion {PROGRAM}\n")


def shim_files(home=None):
    """Where each shell reads the completion, with the shim content; the installer owns the write."""
    base = Path.home() if home is None else Path(home)
    zsh_dir = base / ".local" / "share" / "zsh" / "site-functions"
    bash_dir = base / ".local" / "share" / "bash-completion" / "completions"
    return {
        zsh_dir / f"_{PROGRAM}": zsh_shim(cli_root=ROOT),
        bash_dir / PROGRAM: bash_shim(cli_root=ROOT),
    }


def install(home=None):
    """Write the shims; returns the paths so the caller can say where they land."""
    written = []
    for path, content in shim_files(home).items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        written.append(path)
    return written


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv == ["install"]:
        try:
            written = install()
        except OSError as error:
            print(t("completion.install.error", error=str(error)), file=sys.stderr)
            return 1
        for path in written:
            print(t("completion.install.ok", path=path))
        print(t("completion.install.reload"))
        return 0
    body = "--body" in argv
    argv = [arg for arg in argv if arg != "--body"]
    if len(argv) != 1 or argv[0] not in SHELLS:
        print(t("completion.usage", program=PROGRAM), file=sys.stderr)
        return 2
    renderer = (BODY_RENDERERS if body else RENDERERS).get(argv[0])
    if renderer is None:
        print(t("completion.usage", program=PROGRAM), file=sys.stderr)
        return 2
    try:
        commands = load()
    except (OSError, ValueError) as error:
        print(t("completion.error", error=str(error)), file=sys.stderr)
        return 1
    sys.stdout.write(renderer(commands))
    return 0


if __name__ == "__main__":
    sys.exit(main())
