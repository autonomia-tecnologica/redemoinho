"""Item 530: the harness forces the AI tools' own memory off (decision har-202)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[4]
CLI = REPO / "tools" / "desktop" / "redemoinho-cli"
sys.path.insert(0, str(CLI))

from redemoinho_cli.core.config import profiles, settings, tool_memory  # noqa: E402
from redemoinho_cli.features.harness import hooks  # noqa: E402


class ToolMemoryTest(unittest.TestCase):
    def test_every_supported_tool_has_memory_forced_off(self):
        for harness in profiles.HARNESSES:
            with self.subTest(harness=harness):
                forced = tool_memory.memory_off(harness)
                self.assertTrue(forced)
                self.assertTrue(all(value is False for value in forced.values()))
        with self.assertRaises(KeyError):
            tool_memory.memory_off("ferramenta-sem-memoria-desligada")

    def test_security_base_settings_carries_memory_off(self):
        with mock.patch.object(settings, "_gate_base_settings", return_value={}):
            base = settings.security_base_settings()
        for key, value in tool_memory.memory_off("claude").items():
            self.assertIs(base[key], value)

    def test_profile_cannot_turn_memory_on(self):
        with mock.patch.object(settings.store, "manage_enabled", return_value=True), \
                mock.patch.object(settings.profiles, "agent_name", return_value="claude"), \
                mock.patch.object(settings.profiles, "is_claude_harness", return_value=True), \
                mock.patch.object(settings.profiles, "profile_command", return_value="claude"), \
                mock.patch.object(settings.profiles, "profile_harness", return_value="claude"), \
                mock.patch.object(settings.profiles, "profile_settings",
                                  return_value={"autoMemoryEnabled": True, "autoDreamEnabled": True}):
            with mock.patch.object(settings, "security_base_settings", return_value={}):
                out = settings.expected_profile_settings("claude")
        self.assertIs(out["autoMemoryEnabled"], False)
        self.assertIs(out["autoDreamEnabled"], False)

    def test_install_claude_hooks_forces_memory_off_even_when_config_says_true(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".claude" / "settings.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({"autoMemoryEnabled": True, "autoDreamEnabled": True,
                                        "model": "x"}), encoding="utf-8")
            base = {"permissions": {"deny": ["Bash(sudo:*)"]},
                    "sandbox": {"enabled": True}, "hooks": {}}
            with mock.patch.object(settings, "security_base_settings", return_value=base):
                hooks.install_claude_hooks(path)
            written = json.loads(path.read_text(encoding="utf-8"))
            self.assertIs(written["autoMemoryEnabled"], False)
            self.assertIs(written["autoDreamEnabled"], False)
            self.assertEqual(written["model"], "x")


if __name__ == "__main__":
    unittest.main()
