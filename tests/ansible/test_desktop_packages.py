"""Role `trusted_device_packages`: a base publica (`dotfiles/pkg/arch-base.txt`) entra sempre; a lista da
instancia e acrescimo. Um teste estatico varre exec/on-click do Sway e da Waybar e reprova binario
sem pacote declarado (tabela em `fixtures/desktop_binaries.yml`). Nada de rede, pacman real ou
janela: o teste so le arquivos e, se `ansible-playbook` existir, roda o role com `pacman` de mentira."""

from __future__ import annotations

import json
import re
import shlex
import subprocess
import stat
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ansible as base  # noqa: E402

ROOT = base.ANSIBLE.parent
ARCH_BASE = ROOT / "dotfiles" / "pkg" / "arch-base.txt"
DOTFILES_HOME = ROOT / "dotfiles" / "home"
SWAY_FILES = (DOTFILES_HOME / ".config" / "sway" / "config", DOTFILES_HOME / ".config" / "sway" / "redemoinho-sway.conf")
WAYBAR_FILES = (DOTFILES_HOME / ".config" / "waybar" / "config.jsonc", DOTFILES_HOME / ".config" / "waybar" / "top.jsonc")
TABLE = base.FIXTURES / "desktop_binaries.yml"
WAYBAR_KEYS = ("exec", "on-click", "on-click-right", "on-click-middle")
SHELL_WORDS = {
    "if", "then", "else", "elif", "fi", "do", "done", "while", "until", "for", "in", "case", "esac",
    "{", "}", "!", "[", "[[", "]]", "]", "test", "true", "false", "exit", "cd", "set", "export", "local",
    "return", "wait", "trap", "read", "shift", "break", "continue", "command", "echo", "printf", "kill",
}
SEPARATORS = {"|", "||", "&&", "&", ";", ";;", "(", ")"}
WRAPPER_FLAG = {"ghostty": "-e"}  # o que vem depois da flag tambem e um comando
ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def _strip_subshells(text: str) -> tuple[str, list[str]]:
    """Tira `$(...)` (com parenteses aninhados) do texto e devolve o conteudo de cada um."""
    out: list[str] = []
    inner: list[str] = []
    i = 0
    while i < len(text):
        if text.startswith("$(", i):
            depth, j = 0, i + 1
            while j < len(text):
                if text[j] == "(":
                    depth += 1
                elif text[j] == ")":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            inner.append(text[i + 2:j])
            out.append(" ")
            i = j + 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out), inner


def command_words(script: str) -> list[str]:
    """Palavras que estao em posicao de comando (inicio de cada segmento do shell). `sh -c` recursivo."""
    body, subs = _strip_subshells(script)
    names: list[str] = []
    for sub in subs:
        names += command_words(sub)
    lex = shlex.shlex(body, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    toks = list(lex)
    at_start, i = True, 0
    while i < len(toks):
        tok = toks[i]
        i += 1
        if tok in SEPARATORS:
            at_start = True
            continue
        if tok[0] in "<>":
            i += 1  # alvo do redirecionamento nao e comando
            continue
        if not at_start:
            continue
        if tok in SHELL_WORDS or ASSIGN.match(tok) or tok.startswith("-"):
            continue
        names.append(tok)
        at_start = False
        if PurePosixPath(tok).name in ("sh", "bash") and i + 1 < len(toks) and toks[i] == "-c":
            names += command_words(toks[i + 1])
            i += 2
        elif WRAPPER_FLAG.get(tok) and i < len(toks) and toks[i] == WRAPPER_FLAG[tok]:
            i += 1  # `ghostty -e yazi`: o argumento depois do -e e o programa que roda
            at_start = True
    return names


def _sway_commands(text: str) -> list[str]:
    """Comandos de `exec`, `bindsym ... exec` e `swaybar_command`, com `set $var` substituido."""
    variables: dict[str, str] = {}
    lines = [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]
    for line in lines:
        m = re.match(r"set\s+\$(\w+)\s+(.+)$", line)
        if m:
            variables[m.group(1)] = m.group(2)
    commands: list[str] = []
    for line in lines:
        m = re.search(r"(?:^|\s)exec(?:_always)?\s+(.+)$", line) or re.match(r"swaybar_command\s+(.+)$", line)
        if not m:
            continue
        cmd = m.group(1)
        for _ in range(3):
            cmd = re.sub(r"\$(\w+)", lambda v: variables.get(v.group(1), v.group(0)), cmd)
        commands.append(cmd)
    return commands


def _waybar_commands(text: str) -> list[str]:
    cleaned = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//"))
    found: list[str] = []

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in WAYBAR_KEYS and isinstance(value, str):
                    found.append(value)
                elif key == "menu-actions" and isinstance(value, dict):
                    found.extend(v for v in value.values() if isinstance(v, str))
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(json.loads(cleaned))
    return found


def exec_surface() -> list[tuple[str, str]]:
    """(arquivo de origem, comando) de cada exec/on-click do Sway e da Waybar."""
    out: list[tuple[str, str]] = []
    for path in SWAY_FILES:
        out += [(path.name, cmd) for cmd in _sway_commands(path.read_text(encoding="utf-8"))]
    for path in WAYBAR_FILES:
        out += [(path.name, cmd) for cmd in _waybar_commands(path.read_text(encoding="utf-8"))]
    return out


def classify(word: str, table: dict) -> tuple[str, str]:
    """Devolve (situacao, nome). Situacao: repo, pacote, fora, sem-pacote ou caminho-ruim."""
    if word.startswith("~/"):
        return ("repo", word[2:]) if (DOTFILES_HOME / word[2:]).is_file() else ("caminho-ruim", word)
    if "/" in word:
        if word.startswith(("/usr/", "/bin/")):
            word = PurePosixPath(word).name
        else:
            return ("caminho-ruim", word)
    if (DOTFILES_HOME / ".local" / "bin" / word).is_file():
        return ("repo", word)
    entry = table.get(word)
    if entry is None:
        return ("sem-pacote", word)
    return ("pacote", word) if "pacote" in entry else ("fora", word)


def _table() -> dict:
    return yaml.safe_load(TABLE.read_text(encoding="utf-8"))["binarios"]


def _arch_base() -> list[str]:
    return [line.strip() for line in ARCH_BASE.read_text(encoding="utf-8").splitlines() if line.strip()]


class ArchBase(unittest.TestCase):
    def test_one_package_per_line_no_duplicates(self):
        names = _arch_base()
        self.assertEqual(len(names), len(set(names)), "pacote repetido em arch-base.txt")
        for name in names:
            self.assertRegex(name, r"^[a-z0-9@._+-]+$", name)
        self.assertEqual(names, sorted(names), "arch-base.txt fora de ordem alfabetica")


class Table(unittest.TestCase):
    def test_entries_have_package_or_reason(self):
        for name, entry in _table().items():
            has_pkg, has_fora = "pacote" in entry, "fora" in entry
            self.assertNotEqual(has_pkg, has_fora, f"{name}: use so `pacote` ou so `fora`")
            if has_fora:
                self.assertTrue(str(entry["fora"]).strip(), f"{name}: `fora` sem motivo")

    def test_declared_packages_are_in_arch_base(self):
        base_names = set(_arch_base())
        missing = sorted(
            f"{name} -> {entry['pacote']}"
            for name, entry in _table().items()
            if "pacote" in entry and entry["pacote"] not in base_names
        )
        self.assertEqual([], missing, "pacote da tabela fora de dotfiles/pkg/arch-base.txt")

    def test_theme_packages_are_in_arch_base(self):
        base_names = set(_arch_base())
        theme = yaml.safe_load(TABLE.read_text(encoding="utf-8"))["tema"]
        missing = sorted(name for name, entry in theme.items() if entry["pacote"] not in base_names)
        self.assertEqual([], missing, "pacote que o tema referencia fora do arch-base.txt")

    def test_no_unused_entry(self):
        used = set()
        for _source, cmd in exec_surface():
            for word in command_words(cmd):
                kind, name = classify(word, _table())
                if kind in ("pacote", "fora"):
                    used.add(name)
        stale = sorted(set(_table()) - used)
        self.assertEqual([], stale, "entrada da tabela que nenhum exec/on-click usa (tire ou corrija)")


class ExecSurface(unittest.TestCase):
    def test_surface_is_not_empty(self):
        sources = {source for source, _ in exec_surface()}
        self.assertTrue({"redemoinho-sway.conf", "config.jsonc", "top.jsonc"} <= sources, sources)
        self.assertGreaterEqual(len(exec_surface()), 30)

    def test_every_binary_has_package_or_repo_script(self):
        table = _table()
        problems = []
        for source, cmd in exec_surface():
            for word in command_words(cmd):
                kind, name = classify(word, table)
                if kind in ("sem-pacote", "caminho-ruim"):
                    problems.append(f"{name} (em {source}: {cmd[:60]})")
        self.assertEqual([], problems, "binario do exec/on-click sem pacote nem arquivo no repo")



class Parser(unittest.TestCase):
    def test_sh_c_pipeline_and_substitution(self):
        cmd = "sh -c 'g=$(slurp) && grim -g \"$g\" - | wl-copy'"
        self.assertEqual({"sh", "slurp", "grim", "wl-copy"}, set(command_words(cmd)))

    def test_nested_parentheses_inside_subshell(self):
        cmd = "sh -c 'g=$(swaymsg -t get_tree | jq -r \".. | select(.focused? == true)\") && grim -g \"$g\" -'"
        self.assertEqual({"sh", "swaymsg", "jq", "grim"}, set(command_words(cmd)))

    def test_flags_redirects_and_repo_paths(self):
        self.assertEqual(["nmtui"], command_words("--no-startup-id nmtui"))
        self.assertEqual(["~/.local/bin/sway-menu"], command_words("~/.local/bin/sway-menu"))
        self.assertEqual(
            ["~/.config/i3blocks/scripts/temperature", "sed"],
            command_words("~/.config/i3blocks/scripts/temperature 2>/dev/null | sed 's/^[^ ]* //'"),
        )

    def test_unknown_binary_and_missing_repo_script_are_reported(self):
        table = _table()
        self.assertEqual(("sem-pacote", "binario-que-nao-existe"), classify("binario-que-nao-existe", table))
        self.assertEqual(("caminho-ruim", "~/.local/bin/nao-existe"), classify("~/.local/bin/nao-existe", table))
        self.assertEqual(("caminho-ruim", "./script"), classify("./script", table))
        self.assertEqual(("pacote", "grim"), classify("/usr/bin/grim", table))

    def test_sway_variables_are_substituted(self):
        text = "set $menu ~/.local/bin/sway-menu\nset $files ghostty -e yazi\nbindsym $mod+e exec $files\n"
        self.assertEqual(["ghostty -e yazi"], _sway_commands(text))
        self.assertEqual({"ghostty", "yazi"}, set(command_words(_sway_commands(text)[0])))


@unittest.skipUnless(base.HAVE_ANSIBLE, "ansible-playbook nao instalado")
class Run(unittest.TestCase):
    def test_instance_list_first_then_public_base_without_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            (tmp / "home").mkdir()
            (tmp / "bin").mkdir()
            log = tmp / "pacman.log"
            pacman = tmp / "bin" / "pacman"
            pacman.write_text(f'#!/bin/sh\necho "$@" >> {log}\nexit 0\n', encoding="utf-8")
            pacman.chmod(pacman.stat().st_mode | stat.S_IXUSR)
            lista = tmp / "lista.txt"
            lista.write_text("# comentario\nfaltando-um\n\nvim  # inline\nbash\n", encoding="utf-8")
            inv = tmp / "inv.yml"
            inv.write_text(yaml.safe_dump({"all": {
                "vars": {"redemoinho_instance_marker": "teste"},
                "hosts": {"desktop": {
                    "ansible_connection": "local",
                    "redemoinho_features": ["trusted_device_packages"],
                    "trusted_device_home": str(tmp / "home"),
                    "trusted_device_checkout": str(ROOT),
                    "trusted_device_packages_enabled": True,
                    "trusted_device_packages_files": [str(lista)],
                }},
            }}), encoding="utf-8")
            env = base._env(str(tmp / "ans"))
            env.update(HOME=str(tmp / "home"), PATH=f"{tmp / 'bin'}:{env['PATH']}")
            result = subprocess.run(
                [*base._command(), "-i", str(inv), str(base.SITE), "--tags", "packages"],
                capture_output=True, text=True, env=env, cwd=tmp, timeout=180,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            argv = log.read_text(encoding="utf-8").splitlines()[0].split()
            self.assertEqual(["-T", "faltando-um", "vim"], argv[:3], argv[:5])
            self.assertEqual(1, argv.count("bash"), argv)
            self.assertIn("waybar", argv)
            self.assertIn("grim", argv)
            self.assertEqual(len(argv), len(set(argv)), "pacote repetido na chamada do pacman")


if __name__ == "__main__":
    unittest.main()
