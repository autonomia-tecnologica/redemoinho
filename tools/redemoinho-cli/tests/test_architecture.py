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

# The one declared server: the local read-only GLB viewer (architect decision; ARCH.md,
# "Visualizador 3D"). It may only listen on the loopback address and serve files.
SERVER_EXCEPTIONS = {
    "view3d_cmd.py": "redemoinho 3d: read-only viewer on 127.0.0.1 for one GLB (architect decision)",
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


# The package layers (`redemoinho_cli/`, docs/tools/redemoinho-cli/arquitetura-alvo.md, `Direção de
# dependência`). A module-level import may only reach the layers listed for its own layer; `app/` is
# the one place that knows every feature, and a feature never imports another feature.
PACKAGE = ROOT / "redemoinho_cli"
PACKAGE_NAME = "redemoinho_cli"
PACKAGE_ALLOWED = {
    "base": frozenset({"base"}),
    "core": frozenset({"base", "core"}),
    "ui": frozenset({"base", "ui"}),
    "features": frozenset({"base", "core", "ui", "features"}),
    "ext": frozenset({"base", "core", "ui", "ext"}),
    "app": frozenset({"base", "core", "ui", "features", "ext", "app"}),
}


def package_layer(relative):
    """(layer, feature) of a module given relative to redemoinho_cli/, or None outside the layers.

    `features/backlog/tui/app.py` is ('features', 'backlog'); `base/paths.py` is ('base', None).
    """
    parts = PurePosixPath(relative).parts
    if len(parts) < 2 or parts[0] not in PACKAGE_ALLOWED:
        return None
    feature = parts[1] if parts[0] == "features" and len(parts) > 2 else None
    return parts[0], feature


def package_imports(text):
    """Dotted names of `redemoinho_cli` modules imported at module level by `text`."""
    names = set()
    for node in _module_level_nodes(ast.parse(text)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            if node.module == PACKAGE_NAME:
                names.update(f"{PACKAGE_NAME}.{alias.name}" for alias in node.names)
            else:
                names.add(node.module)
    return {name for name in names if name.split(".")[0] == PACKAGE_NAME}


def package_violations(text, importer):
    """Imports that `importer` (relative to redemoinho_cli/) makes at module level against the table."""
    own = package_layer(importer)
    if own is None:
        return []
    layer, feature = own
    found = []
    for name in sorted(package_imports(text)):
        pieces = name.split(".")
        if len(pieces) < 2:
            continue
        target = pieces[1]
        if target not in PACKAGE_ALLOWED or target not in PACKAGE_ALLOWED[layer]:
            found.append(name)
        elif (layer == "features" and target == "features" and len(pieces) > 2
              and pieces[2] != feature):
            found.append(name)
    return found


class PackageLayerTest(unittest.TestCase):
    """Freio das camadas do pacote. Sem `redemoinho_cli/` no checkout, os testes do repositório
    passam vazios; os casos planted abaixo provam a regra antes da migração começar."""

    def test_base_imports_no_other_layer(self):
        self.assertEqual(
            package_violations("from redemoinho_cli.core import config\n", "base/paths.py"),
            ["redemoinho_cli.core"],
        )

    def test_core_does_not_import_ui_or_features(self):
        text = "import redemoinho_cli.ui.prompt\nfrom redemoinho_cli.features import session\n"
        self.assertEqual(
            package_violations(text, "core/config/store.py"),
            ["redemoinho_cli.features", "redemoinho_cli.ui.prompt"],
        )

    def test_ui_does_not_import_core(self):
        self.assertEqual(
            package_violations("from redemoinho_cli.core.config import store\n", "ui/output.py"),
            ["redemoinho_cli.core.config"],
        )

    def test_feature_does_not_import_another_feature(self):
        text = "from redemoinho_cli.features.backlog import view\n"
        self.assertEqual(
            package_violations(text, "features/sessions/queue.py"),
            ["redemoinho_cli.features.backlog"],
        )

    def test_feature_may_import_its_own_feature_and_base_core_ui(self):
        text = ("from redemoinho_cli.base import paths\n"
                "from redemoinho_cli.core import config\n"
                "from redemoinho_cli.ui import output\n"
                "from redemoinho_cli.features.backlog import spec\n")
        self.assertEqual(package_violations(text, "features/backlog/runner.py"), [])

    def test_ext_does_not_import_features_or_app(self):
        text = "from redemoinho_cli.features.sessions import spec\nimport redemoinho_cli.app.main\n"
        self.assertEqual(
            package_violations(text, "ext/loader.py"),
            ["redemoinho_cli.app.main", "redemoinho_cli.features.sessions"],
        )

    def test_app_may_import_every_layer(self):
        text = ("from redemoinho_cli.features.sessions import spec\n"
                "from redemoinho_cli.ext import loader\n"
                "from redemoinho_cli import base\n")
        self.assertEqual(package_violations(text, "app/main.py"), [])

    def test_function_local_import_is_not_checked(self):
        text = "def run():\n    from redemoinho_cli.features.backlog import view\n"
        self.assertEqual(package_violations(text, "base/paths.py"), [])

    def test_package_has_only_known_layers(self):
        if not PACKAGE.is_dir():
            return
        unknown = [path.relative_to(PACKAGE).as_posix() for path in sorted(PACKAGE.rglob("*.py"))
                   if package_layer(path.relative_to(PACKAGE).as_posix()) is None
                   and path.relative_to(PACKAGE).as_posix() != "__init__.py"]
        self.assertEqual(unknown, [], "every redemoinho_cli module must sit in a layer folder")

    def test_package_obeys_the_layer_table(self):
        if not PACKAGE.is_dir():
            return
        bad = {}
        for path in sorted(PACKAGE.rglob("*.py")):
            relative = path.relative_to(PACKAGE).as_posix()
            found = package_violations(path.read_text(encoding="utf-8"), relative)
            if found:
                bad[relative] = found
        self.assertEqual(bad, {}, "package import against arquitetura-alvo.md: " + repr(bad))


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


# Fatia 1: the foundation modules live in redemoinho_cli/base/; each old src/<name>.py is only an
# alias, the same module object, so `import paths` and `patch.object(paths, ...)` keep working.
MOVED_TO_BASE = ("paths", "yaml_min", "i18n", "colors")
ALIAS_LINE = "sys.modules[__name__] = _module"


class BaseAliasTest(unittest.TestCase):
    def test_moved_modules_exist_in_base(self):
        for name in MOVED_TO_BASE:
            self.assertTrue((PACKAGE / "base" / f"{name}.py").is_file(), name)

    def test_src_file_is_only_an_alias(self):
        for name in MOVED_TO_BASE:
            text = (SRC / f"{name}.py").read_text(encoding="utf-8")
            self.assertIn(ALIAS_LINE, text, f"src/{name}.py must be an alias of redemoinho_cli.base")
            self.assertLess(len(text.splitlines()), 15, f"src/{name}.py grew beyond an alias")

    def test_alias_is_the_same_object(self):
        import importlib
        import sys
        sys.path.insert(0, str(SRC))
        try:
            for name in MOVED_TO_BASE:
                alias = importlib.import_module(name)
                real = importlib.import_module(f"{PACKAGE_NAME}.base.{name}")
                self.assertIs(alias, real, name)
        finally:
            sys.path.remove(str(SRC))


# Fatia 2: the dispatcher is thin and loads an internal command only when it runs. `app/main.py` and
# `app/allowlist.py` import at module level only the stdlib and `redemoinho_cli.base`; the entry script
# imports only the dispatcher. `src/cli.py` is the same module object as `redemoinho_cli/app/builtins.py`.
import sys  # noqa: E402

APP = PACKAGE / "app"
DISPATCHER_FILES = (APP / "main.py", APP / "allowlist.py")
ENTRY = ROOT / "redemoinho"
EAGER_PACKAGE = frozenset({"redemoinho_cli.base", "redemoinho_cli.app.allowlist"})
ENTRY_PACKAGE = EAGER_PACKAGE | {"redemoinho_cli.app.main"}


def eager_imports(text):
    """Dotted names imported at module level by `text`: stdlib, package and third-party alike."""
    names = set()
    for node in _module_level_nodes(ast.parse(text)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            if node.module == PACKAGE_NAME:
                names.update(f"{PACKAGE_NAME}.{alias.name}" for alias in node.names)
            else:
                names.add(node.module)
    return names


def lazy_violations(text, allowed=EAGER_PACKAGE):
    """Module-level imports that are neither stdlib nor one of the `allowed` package modules."""
    bad = []
    for name in sorted(eager_imports(text)):
        if name.split(".")[0] in sys.stdlib_module_names:
            continue
        if any(name == ok or name.startswith(ok + ".") for ok in allowed):
            continue
        bad.append(name)
    return bad


def function_local_imports(text):
    """Dotted names imported inside a function body of `text`."""
    names = set()
    for func in ast.walk(ast.parse(text)):
        if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for node in ast.walk(func):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


class LazyBuiltinTest(unittest.TestCase):
    def test_dispatcher_imports_no_builtin_or_feature_at_module_level(self):
        bad = {path.name: lazy_violations(path.read_text(encoding="utf-8"))
               for path in DISPATCHER_FILES}
        bad = {name: found for name, found in bad.items() if found}
        self.assertEqual(bad, {}, "the dispatcher must import internal commands lazily: " + repr(bad))

    def test_entry_script_imports_only_the_dispatcher(self):
        found = lazy_violations(ENTRY.read_text(encoding="utf-8"), allowed=ENTRY_PACKAGE)
        self.assertEqual(found, [], "the `redemoinho` script is a launcher: " + repr(found))

    def test_entry_script_is_a_launcher(self):
        text = ENTRY.read_text(encoding="utf-8")
        self.assertLess(len(text.splitlines()), 40, "the `redemoinho` script grew beyond a launcher")
        self.assertNotIn("def ", text, "the dispatcher lives in redemoinho_cli/app/")

    def test_builtins_are_imported_inside_run_builtin(self):
        text = (APP / "main.py").read_text(encoding="utf-8")
        self.assertIn(f"{PACKAGE_NAME}.app.builtins", function_local_imports(text))

    def test_lazy_import_is_reproved(self):
        self.assertEqual(lazy_violations("from redemoinho_cli.app import builtins\n"),
                         ["redemoinho_cli.app"])
        self.assertEqual(lazy_violations("import backlog_cmd\n"), ["backlog_cmd"])
        self.assertEqual(lazy_violations("def run():\n    import backlog_cmd\n"), [])

    def test_help_does_not_load_builtins(self):
        import subprocess
        code = (f"import sys; sys.path.insert(0, {str(ROOT)!r}); "
                "from redemoinho_cli.app import main as m; m.main(['--help']); "
                "print('builtins-loaded:', 'redemoinho_cli.app.builtins' in sys.modules)")
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                                check=False, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip().splitlines()[-1], "builtins-loaded: False")


class AppAliasTest(unittest.TestCase):
    def test_src_cli_is_only_an_alias_of_builtins(self):
        text = (SRC / "cli.py").read_text(encoding="utf-8")
        self.assertIn(ALIAS_LINE, text, "src/cli.py must be an alias of redemoinho_cli.app.builtins")
        self.assertLess(len(text.splitlines()), 15, "src/cli.py grew beyond an alias")

    def test_src_cli_is_the_same_object(self):
        import importlib
        sys.path.insert(0, str(SRC))
        try:
            alias = importlib.import_module("cli")
            real = importlib.import_module(f"{PACKAGE_NAME}.app.builtins")
            self.assertIs(alias, real)
        finally:
            sys.path.remove(str(SRC))
