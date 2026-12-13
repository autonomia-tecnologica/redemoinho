"""Guard of the package layers, the lazy dispatcher and the command folders.

Companion of `test_architecture.py`, which keeps the terminal/socket, documentation, import direction
and tmux effects. This file owns the `redemoinho_cli/` layer table, the `src/` aliases, the lazy
internal-command loading and the `redemoinho <name>` folder rule. Project decisions are canonical in
JSONL; this test does not read Markdown as a rule source.
"""
import ast
import sys
import unittest
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
SRC = ROOT / "src"


def _module_level_nodes(tree):
    """AST nodes that run at import time: everything except the bodies of functions."""
    stack = list(tree.body)
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            stack.extend(ast.iter_child_nodes(node))


# The package layers (`redemoinho_cli/`, docs/tools/redemoinho-cli/target-architecture.md, `Direção de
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
        self.assertEqual(bad, {}, "package import against target-architecture.md: " + repr(bad))

# Fatia 1: the foundation modules live in redemoinho_cli/base/; each old src/<name>.py is only an
# alias, the same module object, so `import paths` and `patch.object(paths, ...)` keep working.
MOVED_TO_BASE = ("paths", "yaml_min", "i18n", "colors")
ALIAS_LINE = "sys.modules[__name__] = _module"


# Fatias 3 e 6: the backlog and the session Fila live in redemoinho_cli/features/backlog/, the
# decisions in redemoinho_cli/features/decisions/, the shared
# screen standard in redemoinho_cli/ui/. Each old src/<name>.py is only an alias.
MOVED_OUT = {
    "backlog": "features.backlog.items",
    "backlog_cmd": "features.backlog.command",
    "backlog_store": "features.backlog.store",
    "backlog_tui": "features.backlog.tui.app",
    "backlog_view": "features.backlog.view",
    "spaces": "features.backlog.spaces",
    "session": "features.backlog.model",
    "session_core": "features.backlog.runner",
    "session_queue": "features.backlog.queue",
    "session_relations": "features.backlog.relations",
    "session_spec": "features.backlog.spec",
    "session_state": "features.backlog.state",
    "session_tui": "features.backlog.tui.screens",
    "session_tui_text": "features.backlog.tui.text",
    "session_wait": "features.backlog.wait",
    "tui_common": "ui.screen",
    "ai_env": "core.ai_env.rules",
    "ai_env_render": "core.ai_env.render",
    "ai_env_cmd": "features.harness.ai_env_command",
    "config_cmd": "features.harness.update",
    "links": "features.harness.links",
    "decisions": "features.decisions.records",
    "decisions_cmd": "features.decisions.command",
    "decisions_edit": "features.decisions.edit",
    "decisions_import": "features.decisions.importer",
    "decisions_layers": "features.decisions.layers",
    "decisions_rows": "features.decisions.tui.rows",
    "decisions_seal": "features.decisions.seal",
    "decisions_tui": "features.decisions.tui.app",
    "decisions_validate": "features.decisions.validate",
    "decisions_view": "features.decisions.view",
}
# The only modules of the package allowed to import Textual or Rich when they load.
SCREEN_MODULES = frozenset({"features/backlog/tui/app.py", "features/backlog/tui/screens.py",
                            "features/decisions/tui/app.py", "features/decisions/tui/rows.py"})


class FeatureAliasTest(unittest.TestCase):
    def test_src_file_is_only_an_alias(self):
        for name, target in MOVED_OUT.items():
            text = (SRC / f"{name}.py").read_text(encoding="utf-8")
            parent, leaf = f"{PACKAGE_NAME}.{target}".rsplit(".", 1)
            self.assertIn(f"from {parent} import {leaf} as _module", text, name)
            self.assertIn(ALIAS_LINE, text, name)
            self.assertLess(len(text.splitlines()), 15, f"src/{name}.py grew beyond an alias")

    def test_alias_is_the_same_object(self):
        import importlib
        import importlib.util
        sys.path.insert(0, str(SRC))
        try:
            for name, target in MOVED_OUT.items():
                if (name.endswith("_tui") or name == "decisions_rows") and importlib.util.find_spec("textual") is None:
                    continue
                alias = importlib.import_module(name)
                self.assertIs(alias, importlib.import_module(f"{PACKAGE_NAME}.{target}"), name)
        finally:
            sys.path.remove(str(SRC))

    def test_only_screen_modules_import_textual_at_load(self):
        bad = [path.relative_to(PACKAGE).as_posix() for path in sorted(PACKAGE.rglob("*.py"))
               if path.relative_to(PACKAGE).as_posix() not in SCREEN_MODULES
               and {name.split(".")[0] for name in eager_imports(path.read_text(encoding="utf-8"))}
               & {"textual", "rich"}]
        self.assertEqual(bad, [], "Textual loads only when a screen opens")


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


# `app/allowlist.py` import at module level only the stdlib and `redemoinho_cli.base`; the entry script
# imports only the dispatcher. `src/cli.py` is the same module object as `redemoinho_cli/app/builtins.py`.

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


# Fatia 4: config and agents live in redemoinho_cli/core/. `config_merge` and `agents` are whole-module
# aliases; `lib` was split, so it forwards each name to the module that owns it.
CORE_ALIASES = {"config_merge": "core.config.merge", "agents": "core.agents",
                "agents.base": "core.agents.base", "agents.claude": "core.agents.claude"}


class CoreAliasTest(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(SRC))
        self.addCleanup(sys.path.remove, str(SRC))

    def test_alias_is_the_same_object(self):
        import importlib
        for old, new in CORE_ALIASES.items():
            self.assertIs(importlib.import_module(old),
                          importlib.import_module(f"{PACKAGE_NAME}.{new}"), old)

    def test_patching_lib_reaches_the_owner_and_is_undone(self):
        import importlib
        from unittest import mock
        lib = importlib.import_module("lib")
        store = importlib.import_module(f"{PACKAGE_NAME}.core.config.store")
        original = store.manage_enabled
        with mock.patch.object(lib, "manage_enabled", return_value="patched"):
            self.assertEqual(store.manage_enabled(), "patched")
        self.assertIs(store.manage_enabled, original)
        self.assertIs(lib.manage_enabled, original)
        self.assertNotIn("manage_enabled", vars(lib))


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


if __name__ == "__main__":
    unittest.main()
