"""Testes do waydroid-apk.sh com waydroid e aapt2 falsos.

Nenhum Waydroid real é iniciado: os binários falsos vivem num PATH temporário e registram as
chamadas em `calls.log`. Os APKs também são arquivos vazios — quem responde o pacote é o aapt2
falso (ou o packages.json, quando o aapt2 não está disponível).
"""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "waydroid-apk.sh"
PACKAGES = {
    "apps": "stream.redemoinho.apps",
    "alertas": "stream.redemoinho.alerts",
    "lauda": "stream.redemoinho.lauda",
    "visualizer": "stream.redemoinho.visualizer",
}


FAKE_WAYDROID = """#!/usr/bin/env python3
import os
import pathlib
import sys

state = pathlib.Path(os.environ["FAKE_STATE"])
log = state / "calls.log"
args = sys.argv[1:]


def record(line):
    with log.open("a", encoding="utf-8") as handle:
        handle.write(line + "\\n")


if args[:1] == ["status"]:
    current = (state / "session").read_text(encoding="utf-8").strip()
    print(f"Session:\\t{current}")
    print("Vendor type:\\tMAINLINE")
elif args[:2] == ["session", "start"]:
    record("session start")
    (state / "session").write_text("RUNNING\\n", encoding="utf-8")
elif args[:2] == ["app", "install"]:
    record("app install " + args[2])
elif args[:1] == ["app"] and args[1:2] == ["list"]:
    record("app list")
    for package in (
        "stream.redemoinho.apps",
        "stream.redemoinho.alertas",
        "stream.redemoinho.lauda",
    ):
        print(package)
elif args[:2] == ["app", "launch"]:
    record("app launch " + args[2])
else:
    sys.stderr.write("fake waydroid: comando inesperado: " + repr(args) + "\\n")
    sys.exit(2)
"""


FAKE_AAPT2 = """#!/usr/bin/env python3
import os
import pathlib
import sys

packages = {
    "apps.apk": "stream.redemoinho.apps",
    "alertas.apk": "stream.redemoinho.alerts",
    "lauda.apk": "stream.redemoinho.lauda",
    "visualizer.apk": "stream.redemoinho.visualizer",
}
args = sys.argv[1:]
log = pathlib.Path(os.environ["FAKE_STATE"]) / "aapt2.log"
with log.open("a", encoding="utf-8") as handle:
    handle.write(" ".join(args) + "\\n")
name = pathlib.Path(args[-1]).name
package = packages.get(name)
if not package:
    sys.stderr.write(f"fake aapt2: APK desconhecido: {name}\\n")
    sys.exit(1)
print(f"package: name='{package}' versionCode='1' versionName='1.0'")
"""


class WaydroidApkTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="waydroid-apk-test-")
        self.root = Path(self.tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.state = self.root / "state"
        self.state.mkdir()
        self.apk_dir = self.root / "apps"
        self.apk_dir.mkdir()
        for name in ("apps.apk", "alertas.apk", "lauda.apk", "visualizer.apk"):
            (self.apk_dir / name).touch()
        self._write_tool("waydroid", FAKE_WAYDROID)
        self._write_tool("aapt2", FAKE_AAPT2)
        self._set_state("STOPPED")

    def tearDown(self):
        self.tmp.cleanup()

    def _write_tool(self, name: str, content: str) -> None:
        path = self.bin / name
        path.write_text(content, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    def _set_state(self, value: str) -> None:
        (self.state / "session").write_text(value + "\n", encoding="utf-8")

    def _env(self, *, waydroid: str | None = None, aapt2: str | None = None) -> dict[str, str]:
        env = os.environ.copy()
        env.update(
            HOME=str(self.root),
            XDG_CACHE_HOME=str(self.root / "cache"),
            APK_DIR=str(self.apk_dir),
            WAYDROID=waydroid or str(self.bin / "waydroid"),
            AAPT2=aapt2 or str(self.bin / "aapt2"),
            FAKE_STATE=str(self.state),
            PATH=str(self.bin) + os.pathsep + env.get("PATH", "/usr/bin:/bin"),
        )
        return env

    def _run(self, *args: str, **env_kwargs: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(SCRIPT), *args],
            env=self._env(**env_kwargs),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    def _calls(self) -> list[str]:
        log = self.state / "calls.log"
        if not log.exists():
            return []
        return log.read_text(encoding="utf-8").splitlines()

    def test_missing_waydroid_exits_1(self):
        result = self._run("status", waydroid=str(self.root / "nao-existe"))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("waydroid", result.stderr.lower())

    def test_stopped_session_is_started(self):
        result = self._run("install", "--apk", str(self.apk_dir / "apps.apk"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self._calls()
        self.assertIn("session start", calls)
        self.assertIn(f"app install {self.apk_dir / 'apps.apk'}", calls)
        start = calls.index("session start")
        install = calls.index(f"app install {self.apk_dir / 'apps.apk'}")
        self.assertLess(start, install)
        self.assertEqual((self.state / "session").read_text(encoding="utf-8").strip(), "RUNNING")

    def test_install_one_apk_uses_manifest_package(self):
        self._set_state("RUNNING")
        result = self._run("install", "--apk", str(self.apk_dir / "lauda.apk"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("stream.redemoinho.lauda", result.stdout)
        self.assertIn(f"app install {self.apk_dir / 'lauda.apk'}", self._calls())

    def test_install_all(self):
        self._set_state("RUNNING")
        result = self._run("install", "--all")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        installed = [line for line in self._calls() if line.startswith("app install ")]
        self.assertEqual(len(installed), 4, installed)
        for slug in PACKAGES:
            self.assertIn(f"app install {self.apk_dir / (slug + '.apk')}", installed)

    def test_launch_by_slug(self):
        self._set_state("RUNNING")
        result = self._run("launch", "alertas")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("app launch stream.redemoinho.alerts", self._calls())

    def test_list(self):
        self._set_state("RUNNING")
        result = self._run("list")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("app list", self._calls())
        self.assertIn("stream.redemoinho.lauda", result.stdout)

    def test_install_falls_back_to_packages_json_without_aapt2(self):
        self._set_state("RUNNING")
        result = self._run(
            "install", "--apk", str(self.apk_dir / "alertas.apk"),
            aapt2=str(self.root / "sem-aapt2"),
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("stream.redemoinho.alerts", result.stdout)

    def test_command_test_installs_and_launches_all(self):
        self._set_state("RUNNING")
        result = self._run("test")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self._calls()
        self.assertEqual(len([c for c in calls if c.startswith("app install ")]), 4, calls)
        self.assertEqual(len([c for c in calls if c.startswith("app launch ")]), 4, calls)

    def test_packages_json_matches_real_manifests(self):
        data = json.loads((ROOT / "packages.json").read_text(encoding="utf-8"))
        repo = ROOT.parents[1]
        manifest = re.compile(r'package="([^"]+)"')
        for slug in ("alertas", "lauda", "visualizer"):
            path = repo / "apps" / slug / "android" / "AndroidManifest.xml"
            text = path.read_text(encoding="utf-8")
            self.assertEqual(data[slug], manifest.search(text).group(1))
        # apps.apk nasce com package="apps.launcher" e o build troca pelo package_id do config.
        config = json.loads((repo / "apps" / "apps" / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(data["apps"], config["package_id"])


if __name__ == "__main__":
    unittest.main()
