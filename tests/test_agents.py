"""Agent adapters: they prepare harness files and print a launch line; they never execute it."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import agents  # noqa: E402
import lib  # noqa: E402
import yaml_min  # noqa: E402


class AdapterTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name).resolve()
        self.state = self.home / "state"
        self.cfg = self.home / "config.yaml"
        self.harness = self.home / "harness"
        self.harness.mkdir()
        (self.harness / "HARNESS.md").write_text("# harness\n", encoding="utf-8")
        env = mock.patch.dict(os.environ, {
            "HOME": str(self.home), "WS_STATE": str(self.state),
            "AT_WS_CONFIG": str(self.cfg), "AT_HARNESS_DIR": str(self.harness),
            "AT_SECURITY_DIR": str(ROOT / "security"),
            "NO_COLOR": "1",
        })
        env.start()
        self.addCleanup(env.stop)

    def configure(self, data):
        self.cfg.write_text(yaml_min.dumps(data), encoding="utf-8")

    def test_adapter_for_follows_the_profile_harness(self):
        self.configure({"profiles": {"claude": "claude",
                                     "oc": {"harness": "opencode", "command": "opencode"}}})
        self.assertIsInstance(agents.adapter_for("claude"), agents.ClaudeAdapter)
        self.assertIsInstance(agents.adapter_for("oc"), agents.OpenCodeAdapter)

    def test_claude_prepare_writes_the_generated_settings(self):
        self.configure({"profiles": {"claude": "claude"}})
        adapter = agents.adapter_for("claude")
        path = adapter.prepare("claude")
        self.assertTrue(Path(path).is_file())
        settings = json.loads(Path(path).read_text(encoding="utf-8"))
        self.assertIn("PreToolUse", settings["hooks"])
        self.assertIn("gate.py", settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"])

    def test_claude_launch_adds_settings_and_never_executes(self):
        self.configure({"profiles": {"claude": "claude"}})
        line = agents.adapter_for("claude").launch("claude")
        self.assertTrue(line.startswith("claude"))
        self.assertIn("--settings", line)
        self.assertNotIn("--permission-mode", line)

    def test_manage_false_prints_the_pure_command(self):
        self.configure({"manage": False, "profiles": {"claude": "claude"}})
        self.assertEqual(agents.adapter_for("claude").launch("claude"), "claude")

    def test_opencode_prepare_writes_a_config_without_plugin(self):
        self.configure({"profiles": {"oc": {"harness": "opencode", "command": "opencode"}}})
        adapter = agents.adapter_for("oc")
        path = Path(adapter.prepare("oc"))
        config = json.loads(path.read_text(encoding="utf-8"))
        self.assertNotIn("plugins", config)
        self.assertTrue(any(item.endswith("HARNESS.md") for item in config.get("instructions", [])))

    def test_opencode_launch_exports_the_config_and_no_claude_flag(self):
        self.configure({"profiles": {"oc": {"harness": "opencode", "command": "opencode"}}})
        line = agents.adapter_for("oc").launch("oc")
        self.assertIn("OPENCODE_CONFIG=", line)
        self.assertIn("opencode --standalone", line)
        for flag in ("--settings", "--permission-mode", "--continue", "ENABLE_TOOL_SEARCH"):
            self.assertNotIn(flag, line)

    def test_lib_launch_command_refuses_a_literal_key(self):
        self.configure({"profiles": {"claude": "claude --key sk-ant-abcdefghijk"}})
        with self.assertRaises(lib.SettingsError):
            lib.launch_command("claude")


if __name__ == "__main__":
    unittest.main()
