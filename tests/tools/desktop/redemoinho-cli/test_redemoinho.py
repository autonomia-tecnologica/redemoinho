"""Testes do dispatcher `redemoinho` e da allowlist real.

Tudo roda em um repositório temporário: o dispatcher é copiado para
`<tmp>/tools/desktop/redemoinho-cli/redemoinho` e o `commands.json` é escrito pela fixture. Nenhum
teste executa um comando real da máquina.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent.parent.parent
DISPATCHER = REPO / "tools" / "desktop" / "redemoinho-cli" / "redemoinho"
COMMANDS = REPO / "tools" / "desktop" / "redemoinho-cli" / "commands.json"

FAKE_BODY = """#!/usr/bin/env python3
import json, os, sys
with open(os.environ["RECORD"], "w", encoding="utf-8") as handle:
    json.dump(sys.argv[1:], handle)
sys.exit(int(os.environ.get("FAKE_EXIT", "7")))
"""


class Fixture:
    """Repositório temporário com o dispatcher copiado e comandos de teste."""

    def __init__(self, tmp: str):
        self.root = Path(tmp)
        self.cli = self.root / "tools" / "desktop" / "redemoinho-cli"
        self.cli.mkdir(parents=True)
        self.script = self.cli / "redemoinho"
        shutil.copy2(DISPATCHER, self.script)
        self.script.chmod(0o755)
        # The dispatcher lives in redemoinho_cli/app/: the copy brings the package with it, so the
        # allowlist resolves the fixture's own root (ROOT is computed from the package's location).
        shutil.copytree(REPO / "tools" / "desktop" / "redemoinho-cli" / "redemoinho_cli", self.cli / "redemoinho_cli",
                        ignore=shutil.ignore_patterns("__pycache__"))

    def write_commands(self, commands: dict, schema: int = 1,
                       extensions: list[str] | None = None) -> None:
        payload = {"schema": schema, "commands": commands}
        if extensions is not None:
            payload["extensions"] = extensions
        (self.cli / "commands.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )

    def write_executable(self, relative: str, body: str = FAKE_BODY) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
        path.chmod(0o755)
        return path

    def run(self, *args: str, env: dict[str, str] | None = None, cwd: Path | None = None):
        full_env = os.environ.copy()
        if env:
            full_env.update(env)
        return subprocess.run(
            [str(self.script), *args],
            capture_output=True,
            text=True,
            env=full_env,
            cwd=str(cwd or self.root),
        )


class DispatcherTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fixture = Fixture(self.tmp.name)
        self.outside = tempfile.TemporaryDirectory()
        self.addCleanup(self.outside.cleanup)
        self.record = self.fixture.root / "argv.json"
        self.env = {"RECORD": str(self.record)}

    def test_dispatcher_is_executable(self) -> None:
        self.assertTrue(os.access(DISPATCHER, os.X_OK))

    def test_fake_receives_argv_and_preserves_exit_code(self) -> None:
        self.fixture.write_commands(
            {"fake": {"description": "comando fake", "path": "tools/fake"}}
        )
        self.fixture.write_executable("tools/fake")

        result = self.fixture.run("fake", "a", "b", env=self.env)

        self.assertEqual(result.returncode, 7)
        self.assertEqual(json.loads(self.record.read_text(encoding="utf-8")), ["a", "b"])

    def test_unknown_name_does_not_fall_back_to_path(self) -> None:
        self.fixture.write_commands(
            {"fake": {"description": "comando fake", "path": "tools/fake"}}
        )
        self.fixture.write_executable("tools/fake")
        called = self.fixture.root / "malware-called"
        self.fixture.write_executable(
            "bin/malware",
            f"#!/bin/sh\ntouch {called}\nexit 0\n",
        )
        env = dict(self.env)
        env["PATH"] = str(self.fixture.root / "bin") + os.pathsep + os.environ.get("PATH", "")

        result = self.fixture.run("malware", env=env)

        self.assertEqual(result.returncode, 2)
        self.assertFalse(called.exists())
        self.assertIn("malware", result.stderr)
        self.assertIn("fake", result.stderr)
        self.assertFalse(self.record.exists())

    def test_partial_name_does_not_match(self) -> None:
        self.fixture.write_commands(
            {"forced-harness": {"description": "workspace", "path": "tools/fake"}}
        )
        self.fixture.write_executable("tools/fake")

        result = self.fixture.run("ai", env=self.env)

        self.assertEqual(result.returncode, 2)
        self.assertIn("forced-harness", result.stderr)
        self.assertFalse(self.record.exists())

    def test_invalid_names_are_rejected(self) -> None:
        self.fixture.write_commands(
            {"fake": {"description": "comando fake", "path": "tools/fake"}}
        )
        self.fixture.write_executable("tools/fake")

        for name in ("../fora", "foo/bar", "foo.bar", "foo bar", "Foo", "-x"):
            with self.subTest(name=name):
                result = self.fixture.run(name, env=self.env)
                self.assertEqual(result.returncode, 2)
                self.assertFalse(self.record.exists())

    def test_path_outside_root_is_rejected(self) -> None:
        for raw in ("../fora", "/bin/sh"):
            with self.subTest(path=raw):
                self.fixture.write_commands(
                    {"fake": {"description": "fora", "path": raw}}
                )
                result = self.fixture.run("fake", env=self.env)
                self.assertEqual(result.returncode, 2)
                self.assertIn("path", result.stderr)
                self.assertFalse(self.record.exists())

    def test_symlink_escaping_root_is_rejected(self) -> None:
        outside = Path(self.outside.name) / "fora-do-repo"
        outside.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        outside.chmod(0o755)
        link = self.fixture.root / "tools" / "link"
        link.symlink_to(outside)
        self.fixture.write_commands(
            {"fake": {"description": "link", "path": "tools/link"}}
        )

        result = self.fixture.run("fake", env=self.env)

        self.assertEqual(result.returncode, 2)
        self.assertIn("sai da raiz", result.stderr)

    def test_fallback_is_used_when_path_is_missing(self) -> None:
        self.fixture.write_commands(
            {
                "fallback": {
                    "description": "usa fallback",
                    "path": "missing/tool",
                    "fallback": [sys.executable, "fallback.py"],
                    "cwd": "work",
                }
            }
        )
        self.fixture.write_executable("work/fallback.py")

        result = self.fixture.run("fallback", "x", env=self.env)

        self.assertEqual(result.returncode, 7)
        self.assertEqual(json.loads(self.record.read_text(encoding="utf-8")), ["x"])

    def test_fallback_is_not_used_when_path_is_not_executable(self) -> None:
        self.fixture.write_commands(
            {
                "fake": {
                    "description": "sem exec",
                    "path": "tools/fake",
                    "fallback": [sys.executable, "fallback.py"],
                }
            }
        )
        path = self.fixture.write_executable("tools/fake")
        path.chmod(0o644)
        self.fixture.write_executable("fallback.py")

        result = self.fixture.run("fake", env=self.env)

        self.assertEqual(result.returncode, 2)
        self.assertIn("executável", result.stderr)
        self.assertFalse(self.record.exists())

    def test_cwd_outside_root_is_rejected(self) -> None:
        self.fixture.write_commands(
            {
                "fake": {
                    "description": "cwd fora",
                    "path": "tools/fake",
                    "cwd": "../fora",
                }
            }
        )
        self.fixture.write_executable("tools/fake")

        result = self.fixture.run("fake", env=self.env)

        self.assertEqual(result.returncode, 2)
        self.assertIn("cwd", result.stderr)

    def test_list_help_and_version(self) -> None:
        self.fixture.write_commands(
            {"fake": {"description": "comando fake", "path": "tools/fake"}}
        )

        list_result = self.fixture.run("list")
        self.assertEqual(list_result.returncode, 0)
        self.assertIn("fake", list_result.stdout)
        self.assertIn("comando fake", list_result.stdout)

        for flag in ("--help", "-h"):
            with self.subTest(flag=flag):
                result = self.fixture.run(flag)
                self.assertEqual(result.returncode, 0)
                self.assertIn("Comandos permitidos", result.stdout)
                self.assertIn("fake", result.stdout)

        no_args = self.fixture.run()
        self.assertEqual(no_args.returncode, 0)
        self.assertIn("Comandos permitidos", no_args.stdout)

        for flag in ("--version", "-V"):
            with self.subTest(flag=flag):
                result = self.fixture.run(flag)
                self.assertEqual(result.returncode, 0)
                self.assertTrue(result.stdout.strip())


class RealCommandsTest(unittest.TestCase):
    def test_real_allowlist_has_expected_names(self) -> None:
        data = json.loads(COMMANDS.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], 2)
        self.assertEqual(set(data["commands"]), {"harness", "install", "hooks", "doctor", "backlog",
                                                 "decisions",
                                                 "completion",
                                                 "vm", "emulation", "web-helper",
                                                 "waydroid-helper", "pii-scan", "secrets", "publish", "logo", "lab"})
        cli = "tools/desktop/redemoinho-cli/"
        self.assertEqual(data["extensions"], [*(cli + name for name in (
            "3d", "teach", "deploy", "vars", "theme", "crossing",
            "atchi", "triage", "device"))])

    def test_real_extensions_stay_inside_repo(self) -> None:
        data = json.loads(COMMANDS.read_text(encoding="utf-8"))
        repo = REPO.resolve()
        for raw in data.get("extensions", []):
            with self.subTest(extension=raw):
                path = Path(raw)
                self.assertFalse(path.is_absolute())
                self.assertNotIn("..", path.parts)
                self.assertTrue((repo / path).resolve().is_relative_to(repo))

    def test_real_paths_and_cwd_stay_inside_repo(self) -> None:
        data = json.loads(COMMANDS.read_text(encoding="utf-8"))
        repo = REPO.resolve()
        for name, entry in data["commands"].items():
            if entry.get("builtin"):
                continue
            with self.subTest(name=name):
                raw = Path(entry["path"])
                self.assertFalse(raw.is_absolute())
                self.assertNotIn("..", raw.parts)
                self.assertTrue((repo / raw).resolve().is_relative_to(repo))
                if "cwd" in entry:
                    cwd = Path(entry["cwd"])
                    self.assertFalse(cwd.is_absolute())
                    self.assertNotIn("..", cwd.parts)
                    self.assertTrue((repo / cwd).resolve().is_relative_to(repo))
                if "fallback" in entry:
                    self.assertIsInstance(entry["fallback"], list)
                    self.assertTrue(entry["fallback"])

    def test_builtins_have_a_description_and_no_path(self) -> None:
        data = json.loads(COMMANDS.read_text(encoding="utf-8"))
        for name, entry in data["commands"].items():
            if entry.get("builtin"):
                with self.subTest(name=name):
                    self.assertTrue(entry["description"])
                    self.assertNotIn("path", entry)

    def test_real_external_targets_are_declared_by_a_fallback_or_exist(self) -> None:
        data = json.loads(COMMANDS.read_text(encoding="utf-8"))
        for name, entry in data["commands"].items():
            if not entry.get("builtin"):
                with self.subTest(name=name):
                    self.assertTrue((REPO / entry["path"]).exists() or entry.get("fallback"))


if __name__ == "__main__":
    unittest.main()
