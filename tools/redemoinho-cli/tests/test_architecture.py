"""Guard: `src/` draws nothing and runs no terminal multiplexer.

With the drawing layer gone there is no allowed exception: a module-level raw-terminal import, a
full-screen clear, cursor home, alt-screen or a SIGWINCH redraw is an error. The same is true for
running `tmux` from `subprocess`/`os`; the session tool is external.

The architecture document keeps its minimum sections and names every top-level `src/*.py`. The layer
rule is read from the `## Camadas` table of `ARCH.md`: a module-level import may only go to the same
layer or a lower one. Function-local imports are the declared way to break a cycle and are not
checked here. The import and tmux allowlists are empty and must stay empty.
"""
import ast
import re
import unittest
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent.parent
SRC = ROOT / "src"
DOCS = REPO / "docs" / "tools" / "redemoinho-cli"
ARCH = DOCS / "ARCH.md"

# Exact titles required by harness/arch-format.md.
ARCH_SECTIONS = (
    "## Camadas",
    "## Direção de dependência",
    "## Dono único por efeito",
    "## Eventos",
    "## Ciclo de vida do agente",
    "## Adaptadores de agente",
    "## Integração externa",
    "## Config e estado",
    "## Idioma e contratos",
    "## Dívidas conhecidas",
    "## Manutenção",
)

# The headless target has no old surface: these words may only appear as LEGACY_* constants or in a
# declared debt line. The architecture document and the short headless docs must stay clean.
LEGACY_SURFACE = ("viewer", "tmux", "painel", "statusbar", "ai-tmux-workspace",
                  "ambiente-de-trabalho", "pkexec")
HEADLESS_DOCS = (
    DOCS / "redemoinho-cli.md",
    DOCS / "SECURITY.md",
)

# No module may emit a guarded terminal effect: the drawing layer was removed.
ALLOWED = {}
EXPECTED_ALLOWED = frozenset()

# The one declared server: the local read-only GLB viewer (architect decision, 2026-12-03; ARCH.md,
# "Visualizador 3D"). It may only listen on the loopback address and serve files.
SERVER_EXCEPTIONS = {
    "view3d_cmd.py": "redemoinho 3d: read-only viewer on 127.0.0.1 for one GLB (architect decision, 2026-12-03)",
}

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
    for path in sorted(SRC.glob("*.py")):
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
            "no src module may draw: the drawing layer was removed: " + repr(bad),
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

    def test_no_src_module_opens_a_socket_or_server(self):
        bad = {}
        for path in sorted(SRC.glob("*.py")):
            if path.name in SERVER_EXCEPTIONS:
                continue
            if SOCKET_SERVER.search(path.read_text(encoding="utf-8")):
                bad[path.name] = "socket/server"
        self.assertEqual(
            bad, {},
            "the workspace consumes the external session tool and never opens its own socket or "
            "server (ARCH.md, Integração externa): " + repr(bad),
        )

    def test_socket_or_server_is_reproved(self):
        self.assertTrue(SOCKET_SERVER.search("import socket\n"))
        self.assertTrue(SOCKET_SERVER.search("from socket import socket\n"))
        self.assertTrue(SOCKET_SERVER.search("server.listen(5)\n"))
        self.assertFalse(SOCKET_SERVER.search("self.listen_count = 0\n"))


def arch_headings(text):
    """Level-2 headings of `text`, stripped, so a section title is matched as a heading."""
    return {line.strip() for line in text.splitlines() if line.startswith("## ")}


class ArchDocumentTest(unittest.TestCase):
    def test_arch_md_exists(self):
        self.assertTrue(
            ARCH.is_file(),
            "ARCH.md is missing at the repo root: it declares the layers, the dependency direction "
            "and the single owner per effect (see harness/arch-format.md)",
        )

    def test_arch_md_has_every_minimum_section(self):
        headings = arch_headings(ARCH.read_text(encoding="utf-8"))
        missing = [section for section in ARCH_SECTIONS if section not in headings]
        self.assertEqual(
            missing, [],
            "ARCH.md is missing the minimum section(s): " + ", ".join(missing),
        )

    def test_every_src_module_is_named_in_arch_md(self):
        text = ARCH.read_text(encoding="utf-8")
        missing = [path.name for path in sorted(SRC.glob("*.py"))
                   if f"src/{path.name}" not in text]
        self.assertEqual(
            missing, [],
            "ARCH.md must name every top-level src/*.py in a layer table; missing: "
            + ", ".join(missing) + " (src/agents/ enters by layer, not by this test)",
        )

    def test_arch_md_has_no_legacy_surface(self):
        text = ARCH.read_text(encoding="utf-8")
        found = [term for term in LEGACY_SURFACE if term in text]
        self.assertEqual(
            found, [],
            "ARCH.md describes the headless target: the old surface may only appear in a declared "
            "debt line: " + repr(found),
        )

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


# No module-level import may go up a layer; the old debts were removed with the layers.
IMPORT_ALLOWED = {}
EXPECTED_IMPORT_ALLOWED = frozenset()

# No module may run the tmux command: the session tool is external.
TMUX_ALLOWED = {}
EXPECTED_TMUX_ALLOWED = frozenset()

SUBPROCESS_CALLS = frozenset({"run", "Popen", "call", "check_call", "check_output",
                              "getoutput", "getstatusoutput"})
TMUX_COMMAND = re.compile(r"tmux(\s|$)")


def layer_rows(arch_text):
    """(layer, paths) per row of the `## Camadas` table, in table order (bottom to top)."""
    section = arch_text.split("## Camadas", 1)[1].split("\n## ", 1)[0]
    rows = []
    for line in section.splitlines():
        if not line.startswith("|") or set(line) <= set("|- "):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 2 or cells[0] == "camada":
            continue
        paths = [path for token in re.findall(r"`([^`]+)`", cells[1])
                 for path in re.split(r",\s*", token)]
        rows.append((cells[0], paths))
    return rows


def src_ranks(arch_text):
    """{module: (rank, layer)} for each src module or folder the table names; rank 0 is the bottom.

    Rows that name no src path (`harness/`, `tests/`, `i18n/`) take no rank.
    """
    ranks = {}
    rank = 0
    for layer, paths in layer_rows(arch_text):
        modules = [path[len("src/"):] for path in paths if path.startswith("src/")]
        if not modules:
            continue
        for module in modules:
            ranks[module] = (rank, layer)
        rank += 1
    return ranks


def layer_for(module, ranks):
    """(rank, layer) of a src module (`lib.py`, `agents/base.py`), or None when the table omits it."""
    if module in ranks:
        return ranks[module]
    for key, value in ranks.items():
        if key.endswith("/") and module.startswith(key):
            return value
    return None


def known_src_modules():
    """Every src module path relative to src/, `agents/__init__.py` included."""
    return frozenset(path.relative_to(SRC).as_posix() for path in SRC.rglob("*.py"))


def _module_level_nodes(tree):
    """AST nodes that run at import time: everything except the bodies of functions."""
    stack = list(tree.body)
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            stack.extend(ast.iter_child_nodes(node))


def _resolve(parts, known):
    """The src module a dotted name points to, or None (stdlib and third-party names)."""
    for size in range(len(parts), 0, -1):
        stem = "/".join(parts[:size])
        for candidate in (stem + ".py", stem + "/__init__.py"):
            if candidate in known:
                return candidate
    return None


def imported_modules(text, importer, known):
    """src modules imported at module level by `text`, which lives at `importer` (src-relative)."""
    found = set()
    for node in _module_level_nodes(ast.parse(text)):
        if isinstance(node, ast.Import):
            targets = [alias.name.split(".") for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            head = []
            if node.level:
                head = list(PurePosixPath(importer).parent.parts)
                head = head[:max(0, len(head) - (node.level - 1))]
            if node.module is None:
                targets = [head + [alias.name] for alias in node.names]
            else:
                targets = [head + node.module.split(".")]
        else:
            continue
        for parts in targets:
            resolved = _resolve(parts, known)
            if resolved:
                found.add(resolved)
    return found


def upward_imports(text, importer, ranks, known):
    """Modules that `importer` imports at module level from a higher layer."""
    own = layer_for(importer, ranks)
    found = []
    for target in sorted(imported_modules(text, importer, known)):
        theirs = layer_for(target, ranks)
        if own and theirs and theirs[0] > own[0]:
            found.append(target)
    return found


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


class LayerRuleTest(unittest.TestCase):
    def setUp(self):
        self.ranks = src_ranks(ARCH.read_text(encoding="utf-8"))
        self.known = known_src_modules()

    def test_every_src_module_has_a_layer(self):
        missing = [module for module in sorted(self.known) if layer_for(module, self.ranks) is None]
        self.assertEqual(
            missing, [],
            "ARCH.md Camadas table must place every src module in a layer: " + ", ".join(missing),
        )

    def test_module_level_imports_never_go_up_a_layer(self):
        bad = {}
        for module in sorted(self.known):
            text = (SRC / module).read_text(encoding="utf-8")
            for target in upward_imports(text, module, self.ranks, self.known):
                if (module, target) not in IMPORT_ALLOWED:
                    bad[f"{module} -> {target}"] = (f"{layer_for(module, self.ranks)[1]} -> "
                                                    f"{layer_for(target, self.ranks)[1]}")
        self.assertEqual(
            bad, {},
            "a lower layer must not import a higher one (ARCH.md, Direção de dependência); "
            "break the cycle with a function-local import and a reason: " + repr(bad),
        )

    def test_import_allowlist_is_exactly_the_known_debt(self):
        self.assertEqual(set(IMPORT_ALLOWED), EXPECTED_IMPORT_ALLOWED)

    def test_upward_import_is_reproved(self):
        # Planted: foundation (`i18n.py`) importing a higher layer must fail.
        found = upward_imports("import lib\n", "i18n.py", self.ranks, self.known)
        self.assertEqual(found, ["lib.py"])

    def test_upward_from_import_is_reproved(self):
        found = upward_imports("from config_cmd import main\n", "lib.py", self.ranks, self.known)
        self.assertEqual(found, ["config_cmd.py"])

    def test_downward_and_same_layer_imports_pass(self):
        self.assertEqual(upward_imports("import lib\n", "config_cmd.py", self.ranks, self.known), [])
        self.assertEqual(upward_imports("import config_cmd\n", "cli.py", self.ranks, self.known), [])

    def test_function_local_import_is_not_module_level(self):
        text = "def load():\n    import config_cmd\n"
        self.assertEqual(upward_imports(text, "lib.py", self.ranks, self.known), [])


class TmuxOwnerTest(unittest.TestCase):
    def setUp(self):
        self.known = known_src_modules()

    def test_no_module_runs_the_tmux_command(self):
        bad = {}
        for module in sorted(self.known):
            if module in TMUX_ALLOWED:
                continue
            lines = tmux_calls((SRC / module).read_text(encoding="utf-8"))
            if lines:
                bad[module] = lines
        self.assertEqual(
            bad, {},
            "the session tool is external: no src module runs `tmux` (ARCH.md, Dono único): "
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


    def test_the_server_exception_is_exactly_the_loopback_viewer(self):
        self.assertEqual(set(SERVER_EXCEPTIONS), {"view3d_cmd.py"})
        text = (SRC / "view3d_cmd.py").read_text(encoding="utf-8")
        self.assertIn('HOST = "127.0.0.1"', text)
        for forbidden in ("0.0.0.0", "do_POST", "do_PUT", "do_DELETE", "directory="):
            self.assertNotIn(forbidden, text, forbidden)


if __name__ == "__main__":
    unittest.main()
