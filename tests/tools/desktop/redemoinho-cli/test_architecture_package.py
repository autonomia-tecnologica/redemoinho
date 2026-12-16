"""Guard of the package layers, the lazy dispatcher and the command folders.

Companion of `test_architecture.py`, which keeps the terminal/socket, documentation, import direction
and tmux effects. This file owns the `redemoinho_cli/` layer table, the `src/` aliases, the lazy
internal-command loading and the `redemoinho <name>` folder rule. Project decisions are canonical in
JSONL; this test does not read Markdown as a rule source.
"""
import ast
import json
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"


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

# The `src/` folder of module aliases is gone; the code lives only in the package and in extensions.
def src_files(root):
    """Files under `root`/src; bytecode left behind by an older checkout does not count."""
    folder = root / "src"
    if folder.is_file() or folder.is_symlink():
        return [folder]
    return sorted(path for path in folder.rglob("*")
                  if (path.is_file() or path.is_symlink()) and "__pycache__" not in path.parts)


class NoSrcFolderTest(unittest.TestCase):
    def test_src_does_not_exist(self):
        self.assertEqual(src_files(ROOT), [], "src/ must not come back: move the code into redemoinho_cli/")

    def test_a_returning_src_is_reproved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src" / "__pycache__").mkdir(parents=True)
            (root / "src" / "__pycache__" / "lib.pyc").write_bytes(b"")
            self.assertEqual(src_files(root), [])
            (root / "src" / "lib.py").write_text("", encoding="utf-8")
            self.assertEqual(src_files(root), [root / "src" / "lib.py"])


# The only modules of the package allowed to import Textual or Rich when they load.
SCREEN_MODULES = frozenset({"features/backlog/tui/app.py", "features/backlog/tui/screens.py",
                            "features/backlog/tui/layout.py", "features/backlog/tui/diff.py",
                            "features/decisions/tui/app.py", "features/decisions/tui/rows.py"})


class ScreenImportTest(unittest.TestCase):
    def test_only_screen_modules_import_textual_at_load(self):
        bad = [path.relative_to(PACKAGE).as_posix() for path in sorted(PACKAGE.rglob("*.py"))
               if path.relative_to(PACKAGE).as_posix() not in SCREEN_MODULES
               and {name.split(".")[0] for name in eager_imports(path.read_text(encoding="utf-8"))}
               & {"textual", "rich"}]
        self.assertEqual(bad, [], "Textual loads only when a screen opens")


# `app/allowlist.py` import at module level only the stdlib and `redemoinho_cli.base`; the entry script
# imports only the dispatcher.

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


# An extension folder reaches the core only through its public API (tests live outside the folder).
EXTENSION_API = "redemoinho_cli.ext.api"


def extension_violations(text):
    """Every `redemoinho_cli` import, at any depth, that is not the public extension API."""
    bad = []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = ([f"{node.module}.{alias.name}" for alias in node.names]
                     if node.module in (PACKAGE_NAME, f"{PACKAGE_NAME}.ext") else [node.module])
        else:
            continue
        bad.extend(name for name in names
                   if name.split(".")[0] == PACKAGE_NAME
                   and name != EXTENSION_API and not name.startswith(EXTENSION_API + "."))
    return bad


class ExtensionImportTest(unittest.TestCase):
    def test_extensions_import_only_the_public_api(self):
        repo = ROOT.parent.parent.parent
        folders = json.loads((ROOT / "commands.json").read_text(encoding="utf-8"))["extensions"]
        bad = {}
        for folder in folders:
            for path in sorted((repo / folder).rglob("*.py")):
                found = extension_violations(path.read_text(encoding="utf-8"))
                if found:
                    bad[path.relative_to(repo).as_posix()] = found
        self.assertEqual(bad, {}, "an extension imports only redemoinho_cli.ext.api: " + repr(bad))

    def test_other_imports_are_reproved(self):
        self.assertEqual(extension_violations("def f():\n    from redemoinho_cli.base import colors\n"),
                         ["redemoinho_cli.base"])
        self.assertEqual(extension_violations("from redemoinho_cli.ext import api, loader\n"),
                         ["redemoinho_cli.ext.loader"])
        self.assertEqual(extension_violations("from redemoinho_cli.ext import api\n"
                                              "from redemoinho_cli.ext.api import Context\n"), [])


if __name__ == "__main__":
    unittest.main()
