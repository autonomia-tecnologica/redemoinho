"""O hook que mantém a sessão de IA na CLI `redemoinho` (.claude/settings.json). Só stdlib."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude" / "hooks" / "cli_first.py"
spec = importlib.util.spec_from_file_location("cli_first", HOOK)
cli_first = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli_first)

REFUSED = (
    "ssh admin@192.0.2.5 uptime",
    "cd /x && timeout 20 ssh -o BatchMode=yes admin@192.0.2.5 'docker ps'",
    "A=1 /usr/bin/scp file admin@192.0.2.5:/tmp/",
    "echo $(ssh nas id)",
    "bash -c 'ssh nas id'",
    "true\nsshfs nas:/mnt /mnt",
    "ansible-playbook -i inventory.yml ansible/playbooks/nas.yml",
    "tailscale ssh admin@nas",
)
ALLOWED = (
    "redemoinho deploy nas",
    "redemoinho logs radicale --tail 20",
    "grep -rn ssh ansible/",
    "git commit -m 'ssh com login'",
    "ssh -p 2222 lab@127.0.0.1 true",
    "ssh -V",
    "ansible-playbook --syntax-check ansible/playbooks/nas.yml",
    "cat > x <<'EOF'\nssh nas id\nEOF",
    "tailscale status",
    "git log --grep=ssh",
)


def run(command):
    payload = json.dumps({"tool_input": {"command": command}})
    return subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True, text=True)


class CliFirst(unittest.TestCase):
    def test_refuses_direct_remote_commands(self):
        for command in REFUSED:
            with self.subTest(command=command):
                self.assertTrue(cli_first.refused(command))

    def test_lets_the_rest_through(self):
        for command in ALLOWED:
            with self.subTest(command=command):
                self.assertIsNone(cli_first.refused(command))

    def test_hook_protocol(self):
        refused = run("ssh nas")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("redemoinho logs", refused.stderr)
        self.assertEqual(run("ls").returncode, 0)

    def test_the_repository_settings_run_it(self):
        settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
        commands = [h["command"] for entry in settings["hooks"]["PreToolUse"] for h in entry["hooks"]]
        self.assertTrue(any("cli_first.py" in command for command in commands))
