"""Forced harness context (har-209, har-210): the gate injects the rules, the session does not choose to read them."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SECURITY = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli" / "security"
spec = importlib.util.spec_from_file_location("gate_context", SECURITY / "gate_context.py")
gate_context = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate_context)


class GateContextTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "decisions" / "data").mkdir(parents=True)
        (self.root / "AGENTS.md").write_text("# AGENTS\nregra do repo", encoding="utf-8")
        self.sent = []

    def handle(self, event, cwd=None):
        return gate_context.handle_context({"hook_event_name": event, "cwd": str(cwd or self.root)}, self.sent.append)

    def test_session_start_injects_role_agents_and_decisions(self):
        with mock.patch.object(gate_context, "_decisions", return_value=("- `har-209` triagem", None)):
            self.assertTrue(self.handle("SessionStart"))
        out = self.sent[0]["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "SessionStart")
        for expected in ("har-210", "regra do repo", "har-209` triagem", "redemoinho triagem"):
            self.assertIn(expected, out["additionalContext"])

    def test_failure_to_load_decisions_is_said_not_silent(self):
        with mock.patch.object(gate_context, "_decisions", return_value=(None, "boom")):
            self.handle("SessionStart")
        self.assertIn("NÃO foram carregadas", self.sent[0]["hookSpecificOutput"]["additionalContext"])

    def test_prompt_gets_the_triage_reminder(self):
        self.assertTrue(self.handle("UserPromptSubmit", cwd=self.root / "decisions"))
        self.assertIn("redemoinho triagem", self.sent[0]["hookSpecificOutput"]["additionalContext"])

    def test_outside_a_checkout_and_other_events_do_nothing(self):
        with tempfile.TemporaryDirectory() as other:
            self.assertFalse(self.handle("SessionStart", cwd=other))
        self.assertFalse(self.handle("PreToolUse"))
        self.assertEqual(self.sent, [])

    def run_gate(self, opened, cwd):
        payload = {"hook_event_name": "PreToolUse", "session_id": "s", "cwd": str(cwd),
                   "tool_name": "Read", "tool_input": {"file_path": "/x"}}
        env = {**os.environ, "AT_HARNESS_DIR": str(self.root / "missing")}  # no rules: in scope it denies
        env.pop("CLAUDE_PROJECT_DIR", None)
        if opened:
            env["CLAUDE_PROJECT_DIR"] = str(opened)
        return subprocess.run([sys.executable, str(SECURITY / "gate.py")], input=json.dumps(payload),
                              env=env, capture_output=True, text=True, check=True).stdout

    def test_gate_only_acts_when_opened_inside_a_checkout(self):
        with tempfile.TemporaryDirectory() as other:
            self.assertEqual(self.run_gate(other, other), "")
            self.assertEqual(self.run_gate(None, other), "")
            self.assertIn("deny", self.run_gate(self.root, self.root))
            self.assertIn("deny", self.run_gate(self.root / "decisions", other))  # `cd` out keeps the gate


if __name__ == "__main__":
    unittest.main()


class LegacyEntriesTest(unittest.TestCase):
    def test_install_drops_entries_naming_the_retired_folder(self):
        import sys
        sys.path.insert(0, str(SECURITY.parent))
        from redemoinho_cli.features.harness import hooks
        config = {"permissions": {"deny": ["Edit(~/.config/ai-workspace/a/**)", "Bash(sudo:*)"]},
                  "sandbox": {"filesystem": {"denyWrite": ["~/.config/ai-workspace/b.yaml", "~/x"]}}}
        base = {"permissions": {"deny": ["Edit(~/.config/forced-harness/a/**)"]}}
        self.assertTrue(hooks._merge_global_policy(config, base))
        self.assertEqual(config["permissions"]["deny"],
                         ["Bash(sudo:*)", "Edit(~/.config/forced-harness/a/**)"])
        self.assertEqual(config["sandbox"]["filesystem"]["denyWrite"], ["~/x"])
