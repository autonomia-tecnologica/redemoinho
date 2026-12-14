"""Guard: the CLI package draws nothing and runs no terminal multiplexer.

With the drawing layer gone there is no allowed exception: a module-level raw-terminal import, a
full-screen clear, cursor home, alt-screen or a SIGWINCH redraw is an error. The same is true for
running `tmux` from `subprocess`/`os`; the session tool is external.

Terminal effects and socket ownership are enforced directly here. Project decisions are canonical
in JSONL; this test does not read Markdown as a rule source.
"""
import ast
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
REPO = ROOT.parent.parent.parent
PACKAGE = ROOT / "redemoinho_cli"
# The headless target has no old surface: these words may only appear as LEGACY_* constants or in a
# declared debt line. The architecture document and the short headless docs must stay clean.
LEGACY_SURFACE = ("viewer", "tmux", "painel", "statusbar", "ai-tmux-workspace",
                  "ambiente-de-trabalho", "pkexec")
HEADLESS_DOCS = (
    REPO / "docs" / "tools" / "redemoinho-cli" / "redemoinho-cli.md",
    REPO / "docs" / "tools" / "redemoinho-cli" / "security.md",
)

# No module may emit a guarded terminal effect: the drawing layer was removed.
ALLOWED = {}
EXPECTED_ALLOWED = frozenset()

# The core opens no socket, with no exception: the loopback viewer is a capability of the
# `3d` extension (`tools/desktop/redemoinho-cli/3d/`), which has its own suite.
SERVER_EXCEPTIONS = {}

# Escape literals as they appear in the source text (`\\x1b` is the two characters backslash-x1b).
CLEAR_SCREEN = re.compile(r"\\x1b\[2J")
CURSOR_HOME = re.compile(r"\\x1b\[H")
ALTERNATE_SCREEN = re.compile(r"\\x1b\[\?1049h")

# A module-level import owns raw mode for the module's lifetime. Function-local imports are one-shot
# key reads and are intentionally out of this guard (see the module docstring).
RAW_IMPORT = re.compile(r"^(?:import[ \t]+(?:termios|tty)\b|from[ \t]+(?:termios|tty)[ \t]+import\b)",
                        re.M)

SIGWINCH = re.compile(r"^[ \t]*signal\.signal\(\s*signal\.SIGWINCH\s*,\s*(.+?)\)[ \t]*$", re.M)
DRAW_CALL = re.compile(r"\b(?:draw|paint|redraw|render|_draw|_paint|_redraw)\s*\(")
STDOUT_WRITE = re.compile(r"\bsys\.stdout\.write\s*\(")

# The workspace consumes an external session tool; it never opens a socket or serves its own API.
SOCKET_SERVER = re.compile(
    r"(?:^[ \t]*import[ \t]+socket\b|^[ \t]*from[ \t]+socket[ \t]+import\b"
    r"|\.listen[ \t]*\(|\.bind[ \t]*\(|serve_forever[ \t]*\()",
    re.M,
)


def _function_body(text, name):
    """Body of the top-level `def name(...)`, or None when it is not defined in this file."""
    lines = text.splitlines()
    header = re.compile(rf"^(\s*)def\s+{re.escape(name)}\s*\(")
    for i, line in enumerate(lines):
        match = header.match(line)
        if not match:
            continue
        indent = len(match.group(1))
        body = []
        for following in lines[i + 1:]:
            if following.strip() and len(following) - len(following.lstrip()) <= indent:
                break
            body.append(following)
        return "\n".join(body)
    return None


def handler_redraws(text, handler):
    """True when the SIGWINCH `handler` paints directly instead of only waking the owner loop."""
    handler = handler.strip()
    if handler.startswith("lambda"):
        body = handler.split(":", 1)[1] if ":" in handler else ""
    else:
        body = _function_body(text, handler)
        if body is None:      # cannot prove that it is not a redraw: fail closed
            return True
    return bool(DRAW_CALL.search(body) or STDOUT_WRITE.search(body))


def effects(text):
    """Names of the guarded terminal effects found in `text`."""
    found = []
    if CLEAR_SCREEN.search(text):
        found.append("full-screen clear (\\x1b[2J)")
    if CURSOR_HOME.search(text):
        found.append("cursor home (\\x1b[H)")
    if ALTERNATE_SCREEN.search(text):
        found.append("alt-screen (\\x1b[?1049h)")
    if RAW_IMPORT.search(text):
        found.append("module-level raw terminal import")
    if any(handler_redraws(text, match.group(1)) for match in SIGWINCH.finditer(text)):
        found.append("SIGWINCH handler that redraws")
    return found


def offenders():
    """module name -> effects it emits, for every module outside the allowlist."""
    found = {}
    for path in sorted(PACKAGE.rglob("*.py")):
        if path.name in ALLOWED:
            continue
        emitted = effects(path.read_text(encoding="utf-8"))
        if emitted:
            found[path.name] = emitted
    return found


class ArchitectureTest(unittest.TestCase):
    def test_only_allowed_modules_emit_terminal_effects(self):
        bad = offenders()
        self.assertEqual(
            bad, {},
            "no module may draw: the drawing layer was removed: " + repr(bad),
        )

    def test_allowlist_is_exactly_the_known_debt(self):
        self.assertEqual(set(ALLOWED), EXPECTED_ALLOWED)

    def test_every_exception_has_a_reason(self):
        for name, reason in ALLOWED.items():
            with self.subTest(module=name):
                self.assertTrue(reason.strip(), f"{name} needs a reason")

    def test_full_screen_clear_is_an_effect(self):
        self.assertTrue(effects(r'print("\x1b[2J")'))
        self.assertTrue(effects(r'out = "\x1b[H"'))
        self.assertTrue(effects(r'out = "\x1b[?1049h"'))

    def test_sigwinch_handler_that_redraws_is_an_effect(self):
        text = "def redraw(*_):\n    draw()\n\nsignal.signal(signal.SIGWINCH, redraw)\n"
        self.assertIn("SIGWINCH handler that redraws", effects(text))

    def test_sigwinch_handler_that_only_wakes_is_not_an_effect(self):
        text = "signal.signal(signal.SIGWINCH, lambda *_: self._wake())\n"
        self.assertNotIn("SIGWINCH handler that redraws", effects(text))

    def test_stdout_write_is_not_an_effect(self):
        self.assertEqual(effects('sys.stdout.write("{\\"ok\\": true}")\n'), [])

    def test_core_package_opens_no_socket(self):
        package = PACKAGE
        bad = {}
        for path in sorted(package.rglob("*.py")):
            if SOCKET_SERVER.search(path.read_text(encoding="utf-8")):
                bad[path.relative_to(package).as_posix()] = "socket/server"
        # The one approved exception (layer-144): the page base listens on loopback only.
        page_server = package / "ui/web/server.py"
        self.assertIn('HOST = "127.0.0.1"', page_server.read_text(encoding="utf-8"))
        self.assertIn("ThreadingHTTPServer((HOST, 0)", page_server.read_text(encoding="utf-8"))
        bad.pop("ui/web/server.py", None)
        self.assertEqual(
            bad, {},
            "the core package opens no socket; a loopback server is a capability of the extension "
            "(target-architecture.md): " + repr(bad),
        )

    def test_socket_or_server_is_reproved(self):
        self.assertTrue(SOCKET_SERVER.search("import socket\n"))
        self.assertTrue(SOCKET_SERVER.search("from socket import socket\n"))
        self.assertTrue(SOCKET_SERVER.search("server.listen(5)\n"))
        self.assertFalse(SOCKET_SERVER.search("self.listen_count = 0\n"))


class HeadlessDocsTest(unittest.TestCase):
    def test_headless_docs_have_no_legacy_surface(self):
        bad = {}
        for path in HEADLESS_DOCS:
            text = path.read_text(encoding="utf-8")
            found = [term for term in LEGACY_SURFACE if term in text]
            if found:
                bad[str(path.relative_to(REPO))] = found
        self.assertEqual(
            bad, {},
            "the headless docs must not name the old surface: " + repr(bad),
        )


# No module may run the tmux command: the session tool is external.
TMUX_ALLOWED = {}
EXPECTED_TMUX_ALLOWED = frozenset()

SUBPROCESS_CALLS = frozenset({"run", "Popen", "call", "check_call", "check_output",
                              "getoutput", "getstatusoutput"})
TMUX_COMMAND = re.compile(r"tmux(\s|$)")


def tmux_calls(text):
    """Line numbers of subprocess/os calls whose argv runs the `tmux` command.

    Follows `import subprocess as sp` and `from subprocess import run` to the real module name.
    """
    tree = ast.parse(text)
    modules = {"subprocess": "subprocess", "os": "os"}   # local name -> module it stands for
    direct = {}                                          # local name -> (module, function)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in ("subprocess", "os"):
                    modules[alias.asname or alias.name] = alias.name
        elif isinstance(node, ast.ImportFrom) and node.module in ("subprocess", "os"):
            for alias in node.names:
                direct[alias.asname or alias.name] = (node.module, alias.name)
    lines = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            owner, name = modules.get(func.value.id), func.attr
        elif isinstance(func, ast.Name) and func.id in direct:
            owner, name = direct[func.id]
        else:
            continue
        runs_process = ((owner == "subprocess" and name in SUBPROCESS_CALLS)
                        or (owner == "os" and name in {"system", "popen"}))
        if not runs_process:
            continue
        if any(isinstance(item, ast.Constant) and isinstance(item.value, str)
               and TMUX_COMMAND.match(item.value) for item in ast.walk(node)):
            lines.append(node.lineno)
    return lines



class TmuxOwnerTest(unittest.TestCase):
    def test_no_module_runs_the_tmux_command(self):
        bad = {}
        for path in sorted(PACKAGE.rglob("*.py")):
            module = path.relative_to(ROOT).as_posix()
            if module in TMUX_ALLOWED:
                continue
            lines = tmux_calls(path.read_text(encoding="utf-8"))
            if lines:
                bad[module] = lines
        self.assertEqual(
            bad, {},
            "the session tool is external: no module runs `tmux` (ARCH.md, Dono único): "
            + repr(bad),
        )

    def test_tmux_allowlist_is_empty(self):
        self.assertEqual(set(TMUX_ALLOWED), EXPECTED_TMUX_ALLOWED)

    def test_subprocess_running_tmux_is_an_effect(self):
        self.assertEqual(tmux_calls('subprocess.run(["tmux", "ls"], capture_output=True)\n'), [1])
        self.assertEqual(tmux_calls('os.system("tmux kill-server")\n'), [1])

    def test_aliased_subprocess_running_tmux_is_an_effect(self):
        self.assertEqual(tmux_calls('import subprocess as sp\nsp.run(["tmux", "ls"])\n'), [2])
        self.assertEqual(tmux_calls('from subprocess import run\nrun(["tmux", "ls"])\n'), [2])

    def test_subprocess_running_other_commands_is_not_an_effect(self):
        self.assertEqual(tmux_calls('subprocess.run(["git", "status"])\n'), [])


# Every command the person runs has a homonymous folder in the CLI. Synonyms declare the owner
# folder in `commands.json` (`set`, `get` and `unset` belong to `vars/`). The dispatcher meta
# (`list`, `help`, `version`) is not a command. The migration is in progress, so the folders that
# do not exist yet are frozen here with a reason; this allowlist only shrinks.
COMMAND_META = frozenset({"list", "help", "version"})
COMMAND_FOLDER_DEBT = {
    "backlog": "lives in redemoinho_cli/features/backlog/; no homonymous folder yet",
    "completion": "lives in redemoinho_cli/app/completion.py; no homonymous folder yet",
    "decisions": "lives in redemoinho_cli/features/decisions/; no homonymous folder yet",
    "doctor": "lives in redemoinho_cli/features/doctor/; no homonymous folder yet",
    "harness": "lives in redemoinho_cli/features/harness/; no homonymous folder yet",
    "hooks": "hook registration lives in redemoinho_cli/features/harness/hooks.py; no homonymous folder yet",
    "install": "link installer lives in redemoinho_cli/features/harness/links.py; no homonymous folder yet",
    "logo": "lives in redemoinho_cli/features/logo/ and app/banner.py; no homonymous folder yet",
}


def command_folders(commands):
    """command name -> folder that owns it, ignoring the dispatcher meta."""
    return {
        name: entry.get("folder", name)
        for name, entry in commands.items()
        if name not in COMMAND_META
    }


class CommandFolderTest(unittest.TestCase):
    """The CLI tree follows the command: `redemoinho <name>` -> `tools/desktop/redemoinho-cli/<name>/`."""

    def setUp(self):
        path = ROOT / "commands.json"
        self.commands = json.loads(path.read_text(encoding="utf-8"))["commands"]
        self.folders = command_folders(self.commands)

    def test_every_command_has_a_folder_or_declared_debt(self):
        missing = {
            name: folder
            for name, folder in self.folders.items()
            if not (ROOT / folder).is_dir() and folder not in COMMAND_FOLDER_DEBT
        }
        self.assertEqual(
            missing, {},
            "command without a homonymous folder and without debt: " + repr(missing),
        )

    def test_debt_allowlist_only_shrinks(self):
        moved = {
            folder: reason
            for folder, reason in COMMAND_FOLDER_DEBT.items()
            if (ROOT / folder).is_dir()
        }
        self.assertEqual(
            moved, {},
            "folder exists; remove it from the debt allowlist: " + repr(moved),
        )
        requested = set(self.folders.values())
        stale = sorted(set(COMMAND_FOLDER_DEBT) - requested)
        self.assertEqual(stale, [], "debt folder no command asks for: " + repr(stale))
        empty = sorted(folder for folder, reason in COMMAND_FOLDER_DEBT.items() if not reason.strip())
        self.assertEqual(empty, [], "debt folder without a reason: " + repr(empty))

    def test_synonyms_declare_the_owner_folder(self):
        manifest = json.loads((ROOT / "vars" / "redemoinho-extension.json").read_text(encoding="utf-8"))
        for name in ("vars", "set", "get", "unset"):
            with self.subTest(command=name):
                self.assertIn(name, manifest["commands"])

    def test_group_one_commands_already_have_their_folder(self):
        for name in ("vm", "emulation"):
            with self.subTest(command=name):
                self.assertEqual(self.folders[name], name)
                self.assertTrue((ROOT / name).is_dir(), f"{name}/ must exist")

if __name__ == "__main__":
    unittest.main()
