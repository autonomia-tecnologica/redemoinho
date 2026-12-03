"""Item 308: the OpenCode `permission` carries the same deny policy as the Claude settings."""
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "security"))

import agents  # noqa: E402
import gate  # noqa: E402
import yaml_min  # noqa: E402
from agents import opencode  # noqa: E402

HARNESS = REPO / "docs" / "harness"


def claude_denies():
    return set(gate.deny_entries(gate.load_rules(HARNESS)))


def opencode_denies(permission):
    """Back to Claude entry syntax, so both policies compare as plain sets."""
    found = set()
    for pattern, action in permission["bash"].items():
        if action == "deny" and not pattern.endswith(" *"):
            twin = f"{pattern} *"
            found.add(f"Bash({pattern}:*)" if permission["bash"].get(twin) == "deny" else f"Bash({pattern})")
        elif action == "deny" and permission["bash"].get(pattern[:-2]) != "deny":
            found.add(f"Bash({pattern})")
    for pattern, action in permission["read"].items():
        if action == "deny":
            found.add(f"Read({pattern})")
    for pattern, action in permission["edit"].items():
        if action == "deny":
            found.add(f"Edit({pattern if pattern.startswith(('/', '~')) else './' + pattern})")
    return found


class ParityTest(unittest.TestCase):
    def test_every_claude_deny_is_an_opencode_deny_and_the_reverse(self):
        entries = claude_denies()
        permission = opencode.permission_from_deny(sorted(entries))
        self.assertEqual(opencode_denies(permission), entries)

    def test_aceite_cases(self):
        permission = opencode.permission_from_deny(sorted(claude_denies()))
        for command in ("sudo", "sudo *", "ssh", "ssh *", "git push", "git push *", "doas *", "su *", "pkexec *"):
            self.assertEqual(permission["bash"].get(command), "deny", command)
        for path in ("~/.ssh/**", "~/.config/sops/age/**", "~/.config/gh/**"):
            self.assertEqual(permission["read"][path], "deny")
            self.assertEqual(permission["bash"][f"*{path[:-3]}/*"], "deny")
        for path in ("**/.env", "**/*.pem", "~/.config/git/hooks/**", "~/.config/opencode/**"):
            self.assertEqual(permission["edit"][path], "deny")
        self.assertEqual(permission["bash"]["*"], "ask")

    def test_denies_come_after_the_catch_all_and_allowlist(self):
        # OpenCode applies the last matching rule: a deny listed before `*` would be lost.
        permission = opencode.permission_from_deny(sorted(claude_denies()))
        for kind in ("bash", "read", "edit"):
            actions = list(permission[kind].values())
            first_deny = actions.index("deny")
            self.assertNotIn("allow", actions[first_deny:])
            self.assertNotIn("ask", actions[first_deny:])

    def test_unknown_entry_fails_closed(self):
        with self.assertRaises(ValueError):
            opencode.permission_from_deny(["WebFetch(domain:x)"])

    def test_allowlist_is_not_a_deny_bypass(self):
        denied = {p for p in opencode.permission_from_deny(sorted(claude_denies()))["bash"].items() if p[1] == "deny"}
        for allowed in opencode.BASH_ALLOW:
            self.assertFalse(re.match(r"^(sudo|doas|su|pkexec|ssh|scp|sftp|git push)\b", allowed), allowed)
        self.assertTrue(denied)


class GeneratedConfigTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        self.cfg = home / "config.yaml"
        env = mock.patch.dict(os.environ, {
            "HOME": str(home), "WS_STATE": str(home / "state"), "AT_WS_CONFIG": str(self.cfg),
            "AT_HARNESS_DIR": str(HARNESS), "AT_SECURITY_DIR": str(ROOT / "security"), "NO_COLOR": "1"})
        env.start()
        self.addCleanup(env.stop)

    def test_generated_config_policy_equals_the_claude_policy(self):
        self.cfg.write_text(yaml_min.dumps(
            {"profiles": {"oc": {"harness": "opencode", "command": "opencode"}}}), encoding="utf-8")
        import lib
        path = agents.adapter_for("oc").prepare("oc")
        permission = json.loads(Path(path).read_text(encoding="utf-8"))["permission"]
        claude = set(lib.security_base_settings()["permissions"]["deny"])
        self.assertEqual(opencode_denies(permission), claude)

    def test_declared_permission_cannot_lift_a_deny(self):
        declared = Path(os.environ["HOME"]) / "oc.json"
        declared.write_text(json.dumps({"permission": {"bash": {"sudo *": "allow"}, "edit": "ask"}}),
                            encoding="utf-8")
        self.cfg.write_text(yaml_min.dumps({"profiles": {"oc": {
            "harness": "opencode", "command": "opencode", "config": str(declared)}}}), encoding="utf-8")
        path = agents.adapter_for("oc").prepare("oc")
        permission = json.loads(Path(path).read_text(encoding="utf-8"))["permission"]
        self.assertEqual(permission["bash"]["sudo *"], "deny")
        self.assertEqual(permission["edit"]["~/.config/opencode/**"], "deny")


if __name__ == "__main__":
    unittest.main()
