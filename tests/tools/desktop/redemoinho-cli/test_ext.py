"""Extension loader: schema 2, manifest-only help, code 70 and the exec type.

The fixture is a temporary checkout with the real dispatcher and package copied; extension code
runs in a subprocess, exactly like `redemoinho` runs it.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_redemoinho import Fixture  # noqa: E402

MANIFEST = {
    "schema": 1,
    "id": "hello",
    "api": 1,
    "commands": {
        "hello": {
            "description": "diz oi",
            "entry": "hello_pkg.command:main",
        }
    },
}

CONTEXT_COMMAND = """import json, os


def main(ctx, argv):
    with open(os.environ["RECORD"], "w", encoding="utf-8") as handle:
        json.dump(
            {
                "argv": argv,
                "id": ctx.id,
                "repo": str(ctx.paths.repo),
                "state": str(ctx.paths.state),
                "config": dict(ctx.config),
            },
            handle,
        )
    return 5
"""


class ExtensionFixture(Fixture):
    def write_extension(self, relative: str, manifest: dict, files: dict[str, str] | None = None):
        root = self.root / relative
        root.mkdir(parents=True, exist_ok=True)
        (root / "redemoinho-extension.json").write_text(
            json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
        )
        for name, content in (files or {}).items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            if name.endswith((".sh", "run")):
                path.chmod(0o755)
        return root


class ExtensionTest(unittest.TestCase):
    def setUp(self):
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fixture = ExtensionFixture(self._tmp.name)
        self.record = self.fixture.root / "record.json"
        self.state = self.fixture.root / "state"
        self.config = self.fixture.root / "config.yaml"
        self.env = {
            "RECORD": str(self.record),
            "WS_STATE": str(self.state),
            "AT_WS_CONFIG": str(self.config),
        }

    def run_cli(self, *args):
        return self.fixture.run(*args, env=self.env)

    def core(self, name: str = "echo") -> dict:
        self.fixture.write_executable(f"tools/{name}")
        return {name: {"description": "core", "path": f"tools/{name}"}}

    def test_schema_2_extension_receives_context_and_returns_its_code(self):
        self.fixture.write_commands({}, schema=2, extensions=["ext/hello"])
        self.fixture.write_extension(
            "ext/hello",
            MANIFEST,
            {
                "hello_pkg/__init__.py": "",
                "hello_pkg/command.py": CONTEXT_COMMAND,
            },
        )
        self.config.write_text(
            "extensions:\n  hello:\n    key: value\n", encoding="utf-8"
        )

        result = self.run_cli("hello", "a", "b")

        self.assertEqual(result.returncode, 5, result.stderr)
        record = json.loads(self.record.read_text(encoding="utf-8"))
        self.assertEqual(record["argv"], ["a", "b"])
        self.assertEqual(record["id"], "hello")
        self.assertEqual(record["repo"], str(self.fixture.root.resolve()))
        self.assertEqual(record["state"], str(self.state.resolve() / "ext" / "hello"))
        self.assertEqual(record["config"], {"key": "value"})

    def test_help_and_list_read_the_manifest_without_importing_the_extension(self):
        marker = self.fixture.root / "imported"
        self.fixture.write_commands({}, schema=2, extensions=["ext/hello"])
        self.fixture.write_extension(
            "ext/hello",
            MANIFEST,
            {
                "hello_pkg/__init__.py": "",
                "hello_pkg/command.py": (
                    "import os\nopen(os.environ['MARK'], 'w').write('imported')\n"
                    "def main(ctx, argv):\n    return 0\n"
                ),
            },
        )
        env = dict(self.env)
        env["MARK"] = str(marker)

        helped = self.fixture.run("--help", env=env)
        self.assertEqual(helped.returncode, 0, helped.stderr)
        self.assertIn("hello", helped.stdout)
        self.assertFalse(marker.exists(), "help imported the extension")

        listed = self.fixture.run("list", env=env)
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertIn("hello", listed.stdout)
        self.assertFalse(marker.exists(), "list imported the extension")

    def test_broken_import_fails_only_its_call_and_help_still_works(self):
        self.fixture.write_commands({}, schema=2, extensions=["ext/broken"])
        self.fixture.write_extension(
            "ext/broken",
            {
                "schema": 1,
                "id": "broken",
                "api": 1,
                "commands": {
                    "broken": {"description": "quebrado", "entry": "broken_pkg.command:main"}
                },
            },
            {"broken_pkg/__init__.py": "", "broken_pkg/command.py": "raise ImportError('boom')\n"},
        )

        failed = self.run_cli("broken")
        self.assertEqual(failed.returncode, 70, failed.stderr)
        self.assertIn("boom", failed.stderr)
        self.assertNotIn("Traceback", failed.stderr)

        helped = self.run_cli("--help")
        self.assertEqual(helped.returncode, 0, helped.stderr)
        self.assertIn("broken", helped.stdout)

    def test_missing_extension_folder_is_skipped(self):
        self.fixture.write_commands({}, schema=2, extensions=["ext/missing"])

        helped = self.run_cli("--help")

        self.assertEqual(helped.returncode, 0, helped.stderr)
        self.assertNotIn("missing", helped.stdout)

    def test_command_collision_keeps_the_core_and_skips_the_extension(self):
        marker = self.fixture.root / "imported"
        self.fixture.write_commands(self.core("hello"), schema=2, extensions=["ext/hello"])
        self.fixture.write_extension(
            "ext/hello",
            MANIFEST,
            {
                "hello_pkg/__init__.py": "",
                "hello_pkg/command.py": (
                    "import os\nopen(os.environ['MARK'], 'w').write('imported')\n"
                    "def main(ctx, argv):\n    return 0\n"
                ),
            },
        )
        env = dict(self.env)
        env["MARK"] = str(marker)

        result = self.fixture.run("hello", "x", env=env)
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertEqual(json.loads(self.record.read_text(encoding="utf-8")), ["x"])
        self.assertFalse(marker.exists(), "the shadowed extension was imported")

        listed = self.fixture.run("list", env=env)
        self.assertIn("ignorada", listed.stderr)

    def test_exec_extension_returns_its_code_and_argv(self):
        self.fixture.write_commands({}, schema=2, extensions=["ext/run"])
        self.fixture.write_extension(
            "ext/run",
            {
                "schema": 1,
                "id": "run",
                "api": 1,
                "type": "exec",
                "commands": {"run": {"description": "roda", "path": "bin/run"}},
            },
            {"bin/run": '#!/bin/sh\nprintf "%s" "$*" > "$RECORD"\nexit 7\n'},
        )

        result = self.run_cli("run", "a", "b")

        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertEqual(self.record.read_text(encoding="utf-8"), "a b")

    def test_own_help_is_api_2_and_passes_help_to_the_command(self):
        manifest = {
            "schema": 1,
            "id": "own",
            "api": 2,
            "commands": {
                "own": {"description": "ajuda", "subcommands": {"a": "a"}, "own_help": True,
                        "entry": "own_help_pkg:main"}
            },
        }
        self.fixture.write_commands({}, schema=2, extensions=["ext/own"])
        self.fixture.write_extension(
            "ext/own", manifest, {"own_help_pkg.py": "def main(ctx, argv):\n    return 6\n"}
        )
        self.assertEqual(self.run_cli("own", "--help").returncode, 6)

        manifest["api"] = 1
        self.fixture.write_extension("ext/own", manifest)
        self.assertIn("own_help", self.run_cli("list").stderr)

    def test_invalid_manifest_is_skipped_with_a_warning(self):
        self.fixture.write_commands({}, schema=2, extensions=["ext/old"])
        self.fixture.write_extension(
            "ext/old",
            {
                "schema": 1,
                "id": "old",
                "api": 6,
                "commands": {"old": {"description": "velho", "entry": "old:main"}},
            },
            {"old.py": "def main(ctx, argv):\n    return 0\n"},
        )

        helped = self.run_cli("--help")
        self.assertEqual(helped.returncode, 0, helped.stderr)
        self.assertNotIn("old", helped.stdout)

        listed = self.run_cli("list")
        self.assertIn("api deve ser um de 1, 2, 3, 4, 5", listed.stderr)

    def test_help_without_arguments_comes_from_the_manifest_with_its_notes(self):
        marker = self.fixture.root / "imported"
        manifest = json.loads(json.dumps(MANIFEST))
        manifest["commands"]["hello"].update(
            subcommands={"wave": "acena", "names": "lista os nomes"},
            complete={"wave": "names"},
            notes=["dica: acene com calma"],
        )
        self.fixture.write_commands({}, schema=2, extensions=["ext/hello"])
        self.fixture.write_extension(
            "ext/hello",
            manifest,
            {
                "hello_pkg/__init__.py": "",
                "hello_pkg/command.py": (
                    "import os\nopen(os.environ['MARK'], 'w').write('imported')\n"
                    "def main(ctx, argv):\n    return 0\n"
                ),
            },
        )
        env = dict(self.env, MARK=str(marker))

        for argv in ((), ("--help",), ("-h",)):
            with self.subTest(argv=argv):
                result = self.fixture.run("hello", *argv, env=env)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("wave", result.stdout)
                self.assertIn("dica: acene com calma", result.stdout)
        self.assertFalse(marker.exists(), "the extension help imported the extension")

    def test_complete_must_point_at_declared_subcommands(self):
        cli_root = str(HERE.parents[3] / "tools" / "desktop" / "redemoinho-cli")
        if cli_root not in sys.path:
            sys.path.append(cli_root)
        from redemoinho_cli.ext import manifest as manifest_module

        for complete in ({"wave": "missing"}, {"missing": "names"}, ["wave"]):
            with self.subTest(complete=complete):
                bad = json.loads(json.dumps(MANIFEST))
                bad["commands"]["hello"].update(
                    subcommands={"wave": "acena", "names": "lista"}, complete=complete
                )
                root = self.fixture.write_extension("ext/bad", bad)
                with self.assertRaises(manifest_module.ManifestError):
                    manifest_module.load(root)

    def test_schema_1_refuses_extensions(self):
        self.fixture.write_commands(self.core(), schema=1, extensions=["ext/hello"])

        result = self.run_cli("--help")

        self.assertEqual(result.returncode, 2)
        self.assertIn("schema 2", result.stderr)


class InstallStep(unittest.TestCase):
    """`redemoinho install` is the only install: extensions declare a script, not a command."""

    def test_no_extension_offers_its_own_install_command(self):
        from redemoinho_cli.app import allowlist
        from redemoinho_cli.ext import manifest

        for folder in allowlist.load_allowlist().extensions:
            for command in manifest.load(folder).commands.values():
                with self.subTest(command=command.name):
                    self.assertNotIn("install", command.subcommands)

    def test_dry_run_runs_no_script(self):
        from redemoinho_cli.app import builtins

        with mock.patch.object(builtins.subprocess, "run") as run, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(builtins.extension_installs(dry=True), 0)
        run.assert_not_called()
        self.assertIn("teach", out.getvalue())


if __name__ == "__main__":
    unittest.main()
