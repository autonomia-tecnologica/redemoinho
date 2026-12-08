"""Tests for the isolated Chromium harness.

No real Chromium is launched: a fake executable writes its argv and selected
environment variables to JSON, prints a fake DOM, can sleep and can exit with a
chosen code.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli" / "web-helper" / "web_helper.py"

FAKE_BODY = r'''#!/usr/bin/env python3
import json
import os
import sys
import time

record = os.environ.get("FAKE_RECORD")
payload = {
    "argv": sys.argv[1:],
    "env": {
        key: os.environ.get(key)
        for key in ("HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME")
    },
}
if record:
    with open(record, "w", encoding="utf-8") as handle:
        json.dump(payload, handle)
if os.environ.get("FAKE_SLEEP"):
    time.sleep(float(os.environ["FAKE_SLEEP"]))
if os.environ.get("FAKE_DOM"):
    sys.stdout.write(os.environ["FAKE_DOM"])
sys.exit(int(os.environ.get("FAKE_EXIT", "0")))
'''


class HarnessCase(unittest.TestCase):
    """Fixture: temporary fake Chromium plus a clean environment for the CLI."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="web-helper-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.fake = self.tmp / "chromium"
        self.fake.write_text(FAKE_BODY, encoding="utf-8")
        self.fake.chmod(0o755)
        self.record = self.tmp / "record.json"
        self.env = os.environ.copy()
        self.env.pop("WEB_HELPER_CHROMIUM", None)

    def run_cli(self, *args: str, env: dict[str, str] | None = None):
        full_env = dict(self.env)
        if env:
            full_env.update(env)
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            env=full_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )

    def invocation(self, *args: str, env: dict[str, str] | None = None):
        full_env = {"FAKE_RECORD": str(self.record)}
        if env:
            full_env.update(env)
        return self.run_cli(
            "--chromium",
            str(self.fake),
            *args,
            env=full_env,
        )

    def recorded(self) -> dict:
        self.assertTrue(self.record.is_file(), "fake Chromium was not executed")
        return json.loads(self.record.read_text(encoding="utf-8"))

    def recorded_profile(self) -> Path:
        argv = self.recorded()["argv"]
        flag = next(item for item in argv if item.startswith("--user-data-dir="))
        return Path(flag.split("=", 1)[1])


class RequiredFlags(HarnessCase):
    def test_required_isolation_flags(self):
        result = self.invocation("--url", "https://example.test/")
        self.assertEqual(result.returncode, 0, result.stderr)
        record = self.recorded()
        argv = record["argv"]
        self.assertIn("--headless=new", argv)
        self.assertIn("--password-store=basic", argv)
        profile = self.recorded_profile()

        env = record["env"]
        self.assertEqual(env["XDG_CONFIG_HOME"], str(profile / "xdg" / "config"))
        self.assertEqual(env["XDG_CACHE_HOME"], str(profile / "xdg" / "cache"))
        self.assertEqual(env["XDG_DATA_HOME"], str(profile / "xdg" / "data"))
        self.assertEqual(env["HOME"], os.environ.get("HOME"))
        self.assertFalse(str(profile).startswith(os.path.expanduser("~/.config")))
        self.assertFalse(str(profile).startswith(os.path.expanduser("~/.cache")))
        self.assertFalse(profile.exists(), "temporary profile should be removed")

    def test_no_sandbox_is_opt_in(self):
        result = self.invocation("--url", "https://example.test/")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("--no-sandbox", self.recorded()["argv"])

        self.record.unlink()
        result = self.invocation("--url", "https://example.test/", "--no-sandbox")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--no-sandbox", self.recorded()["argv"])

    def test_window_size_accepts_x_and_comma(self):
        result = self.invocation("--url", "https://example.test/", "--window-size", "800x600")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--window-size=800,600", self.recorded()["argv"])

        self.record.unlink()
        result = self.invocation("--url", "https://example.test/", "--window-size", "640,480")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--window-size=640,480", self.recorded()["argv"])

    def test_virtual_time_budget_can_be_disabled(self):
        result = self.invocation("--url", "https://example.test/", "--virtual-time-budget", "0")
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = self.recorded()["argv"]
        self.assertFalse(any(item.startswith("--virtual-time-budget=") for item in argv))


class Outputs(HarnessCase):
    def test_dump_dom_to_file(self):
        target = self.tmp / "page.html"
        result = self.invocation(
            "--url", "https://example.test/", "--dump-dom", str(target),
            env={"FAKE_RECORD": str(self.record), "FAKE_DOM": "<p>hello</p>"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(target.read_text(encoding="utf-8"), "<p>hello</p>")
        self.assertIn("--dump-dom", self.recorded()["argv"])

    def test_dump_dom_to_stdout(self):
        result = self.invocation(
            "--url", "https://example.test/", "--dump-dom", "-",
            env={"FAKE_RECORD": str(self.record), "FAKE_DOM": "<p>hello</p>"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "<p>hello</p>")

    def test_screenshot_passes_path_and_prints_it(self):
        target = self.tmp / "shot.png"
        result = self.invocation(
            "--url", "https://example.test/", "--screenshot", str(target),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"--screenshot={target}", self.recorded()["argv"])
        self.assertEqual(result.stdout.strip(), str(target))

    def test_dump_and_screenshot_are_mutually_exclusive(self):
        result = self.invocation(
            "--url", "https://example.test/",
            "--dump-dom", "-", "--screenshot", str(self.tmp / "shot.png"),
        )
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.record.exists())


class DryRun(HarnessCase):
    def test_dry_run_prints_command_without_executing(self):
        result = self.invocation("--url", "https://example.test/", "--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--headless=new", result.stdout)
        self.assertIn("--password-store=basic", result.stdout)
        self.assertIn("profile:", result.stdout)
        self.assertFalse(self.record.exists(), "dry-run must not launch Chromium")

        match = re.search(r"^profile: (.+)$", result.stdout, re.MULTILINE)
        self.assertIsNotNone(match)
        self.assertFalse(Path(match.group(1)).exists(), "dry-run profile should be removed")

    def test_dry_run_keep_profile_keeps_it(self):
        result = self.invocation(
            "--url", "https://example.test/", "--dry-run", "--keep-profile",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        match = re.search(r"^profile: (.+)$", result.stdout, re.MULTILINE)
        self.assertIsNotNone(match)
        profile = Path(match.group(1))
        self.addCleanup(shutil.rmtree, profile, True)
        self.assertTrue(profile.is_dir())


class ProfileLifecycle(HarnessCase):
    def test_keep_profile_keeps_and_prints_path(self):
        result = self.invocation("--url", "https://example.test/", "--keep-profile")
        self.assertEqual(result.returncode, 0, result.stderr)
        match = re.search(r"^profile: (.+)$", result.stderr, re.MULTILINE)
        self.assertIsNotNone(match, result.stderr)
        profile = Path(match.group(1))
        self.addCleanup(shutil.rmtree, profile, True)
        self.assertTrue(profile.is_dir())
        self.assertEqual(profile, self.recorded_profile())


class Failures(HarnessCase):
    def test_timeout_returns_124(self):
        result = self.invocation(
            "--url", "https://example.test/", "--timeout", "0.2",
            env={"FAKE_RECORD": str(self.record), "FAKE_SLEEP": "5"},
        )
        self.assertEqual(result.returncode, 124, result.stderr)

    def test_missing_binary_returns_2(self):
        missing = self.tmp / "does-not-exist"
        result = self.run_cli(
            "--chromium", str(missing), "--url", "https://example.test/",
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("dotfiles/pkg/pkglist.txt", result.stderr)

    def test_child_exit_code_is_propagated(self):
        result = self.invocation(
            "--url", "https://example.test/",
            env={"FAKE_RECORD": str(self.record), "FAKE_EXIT": "7"},
        )
        self.assertEqual(result.returncode, 7)


if __name__ == "__main__":
    unittest.main()
