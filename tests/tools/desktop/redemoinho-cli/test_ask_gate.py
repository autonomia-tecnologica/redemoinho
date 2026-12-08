"""Tests for the ask gate: the PreToolUse hook on AskUserQuestion in security/gate.py.

A question with a "(Recomendada)" option that is not a big decision is nudged (warn: additionalContext;
block: deny with the same message). A big decision ("Grande:" header, or no Recomendada option) passes.
The hook is a child process with simulated stdin, the same way Claude Code invokes it. Config, state and
home are temporary, so no real config.yaml or $WS_STATE is read or written."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
HARNESS = ROOT / "security" / "gate.py"
REPO_SETTINGS = ROOT / "security" / "settings.json"
PRODUCTION_COMMAND = '"${WS_PYTHON:-python3}" "$HOME/.local/share/ai-workspace/security/gate.py"'


def option(label):
    return {"label": label, "description": f"details of {label}"}


RECOMMENDED = [option("Sim (Recomendada)"), option("Não")]
PLAIN = [option("Sim"), option("Não")]


def question(text, options, header="Commit"):
    return {"question": text, "header": header, "multiSelect": False, "options": options}


class AskGateTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        self.home = self.root / "home"
        self.state = self.root / "state"
        self.config = self.root / "config.yaml"
        self.harness = self.root / "harness"   # empty: the ask gate does not read the harness
        for folder in (self.home, self.state, self.harness):
            folder.mkdir(parents=True)

    def set_mode(self, mode):
        self.config.write_text(f"notifications: true\nask_gate: {mode}\n", encoding="utf-8")

    def test_legacy_config_is_read_when_the_new_path_is_absent(self):
        legacy = self.home / ".config" / "ai-tmux-workspace" / "config.yaml"
        legacy.parent.mkdir(parents=True)
        legacy.write_text("ask_gate: block\n", encoding="utf-8")
        env = self.env()
        env.pop("AT_WS_CONFIG")
        payload = {"hook_event_name": "PreToolUse", "session_id": "sess-legacy",
                   "cwd": "/work/some-repo", "tool_name": "AskUserQuestion",
                   "tool_input": {"questions": [question("Fazer commit?", RECOMMENDED)]}}
        proc = subprocess.run([sys.executable, str(HARNESS)], input=json.dumps(payload), env=env,
                              capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")

    def env(self):
        env = dict(os.environ, HOME=str(self.home), AT_WS_CONFIG=str(self.config),
                   WS_STATE=str(self.state), AT_HARNESS_DIR=str(self.harness),
                   AT_HARNESS_STATE=str(self.root / "harness-state"))
        env.pop("WS_PYTHON", None)
        return env

    def ask(self, questions, session_id="sess-ask", cwd="/work/some-repo", raw=None):
        payload = {"hook_event_name": "PreToolUse", "session_id": session_id, "cwd": cwd,
                   "tool_name": "AskUserQuestion", "tool_input": {"questions": questions}}
        data = raw if raw is not None else json.dumps(payload)
        proc = subprocess.run([sys.executable, str(HARNESS)], input=data, env=self.env(),
                              capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        output = json.loads(proc.stdout) if proc.stdout.strip() else None
        return (output or {}).get("hookSpecificOutput", {})

    def log_rows(self):
        path = self.state / "ask_gate.jsonl"
        if not path.is_file():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    # warn (default) ---------------------------------------------------------------------------
    def test_recommended_small_question_is_nudged_in_warn_mode(self):
        self.set_mode("warn")
        out = self.ask([question("Fazer commit agora?", RECOMMENDED, header="Commit")])
        self.assertIn("additionalContext", out)
        self.assertIn("Recomendada", out["additionalContext"])
        self.assertIn("Decidido (pela sessão, por padrão)", out["additionalContext"])
        self.assertNotIn("permissionDecision", out)     # warn never denies

    def test_warn_is_the_default_when_config_is_missing_or_invalid(self):
        out = self.ask([question("Fazer commit?", RECOMMENDED)])   # no config.yaml at all
        self.assertIn("additionalContext", out)
        self.set_mode("maybe")
        out = self.ask([question("Fazer commit?", RECOMMENDED)])
        self.assertIn("additionalContext", out)
        self.assertNotIn("permissionDecision", out)

    def test_each_nudged_question_is_logged_with_session_repo_header_and_question(self):
        self.set_mode("warn")
        self.ask([question("Fazer commit?", RECOMMENDED, header="Commit"),
                  question("Usar qual nome?", RECOMMENDED, header="Nome")])
        rows = self.log_rows()
        self.assertEqual([(r["header"], r["question"]) for r in rows],
                         [("Commit", "Fazer commit?"), ("Nome", "Usar qual nome?")])
        for row in rows:
            self.assertEqual((row["session"], row["repo"], row["mode"]), ("sess-ask", "some-repo", "warn"))

    def test_option_texts_are_never_logged(self):
        self.set_mode("warn")
        self.ask([question("Fazer commit?", [option("Sim (Recomendada)"), option("SEGREDO-OPCAO")])])
        self.assertNotIn("SEGREDO-OPCAO", (self.state / "ask_gate.jsonl").read_text(encoding="utf-8"))

    # passes --------------------------------------------------------------------------------------
    def test_question_without_recommended_option_passes_silently(self):
        self.set_mode("block")
        out = self.ask([question("Qual caminho?", PLAIN)])
        self.assertEqual(out, {})
        self.assertEqual(self.log_rows(), [])

    def test_big_decision_header_passes_even_with_recommended_option(self):
        self.set_mode("block")
        out = self.ask([question("Apagar o banco?", RECOMMENDED, header="Grande: apagar")])
        self.assertEqual(out, {})
        self.assertEqual(self.log_rows(), [])

    def test_mixed_batch_nudges_only_the_small_question(self):
        self.set_mode("warn")
        out = self.ask([question("Qual caminho?", PLAIN, header="Caminho"),
                        question("Fazer commit?", RECOMMENDED, header="Commit")])
        self.assertIn("Commit", out["additionalContext"])
        self.assertNotIn("Caminho", out["additionalContext"])
        self.assertEqual([r["header"] for r in self.log_rows()], ["Commit"])

    # block -----------------------------------------------------------------------------------------
    def test_block_mode_denies_with_the_same_message(self):
        self.set_mode("block")
        out = self.ask([question("Fazer commit?", RECOMMENDED, header="Commit")])
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("Recomendada", out["permissionDecisionReason"])
        self.assertIn("Decidido (pela sessão, por padrão)", out["permissionDecisionReason"])
        self.assertNotIn("additionalContext", out)
        self.assertEqual([r["mode"] for r in self.log_rows()], ["block"])

    # off -----------------------------------------------------------------------------------------
    def test_off_mode_does_nothing(self):
        self.set_mode("off")
        self.assertEqual(self.ask([question("Fazer commit?", RECOMMENDED)]), {})
        self.assertEqual(self.log_rows(), [])

    # fail open -------------------------------------------------------------------------------------
    def test_malformed_questions_fail_open(self):
        self.set_mode("block")
        for questions in ("not a list", None, [None, 3, "x"], [{"options": 7}]):
            with self.subTest(questions=questions):
                payload = {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": "AskUserQuestion",
                           "tool_input": {"questions": questions}}
                self.assertEqual(self.ask(None, raw=json.dumps(payload)), {})

    def test_unwritable_log_still_nudges(self):
        self.set_mode("warn")
        self.state.rmdir()
        self.state.write_text("a file, not a folder", encoding="utf-8")
        out = self.ask([question("Fazer commit?", RECOMMENDED)])
        self.assertIn("additionalContext", out)

    def test_invalid_json_fails_closed(self):
        """Unparseable stdin cannot be told apart from a security event: it is refused (exit 2)."""
        proc = subprocess.run([sys.executable, str(HARNESS)], input="{not json", env=self.env(),
                              capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("falha fechada", proc.stderr)

    # registration ----------------------------------------------------------------------------------
    def test_render_registers_the_ask_matcher_next_to_the_write_gate(self):
        settings = json.loads(REPO_SETTINGS.read_text(encoding="utf-8"))
        pre = settings["hooks"]["PreToolUse"]
        self.assertEqual([entry["matcher"] for entry in pre],
                         ["Write|Edit|NotebookEdit|Read|Glob|Grep|Bash|Task|Agent",
                          "AskUserQuestion"])
        self.assertEqual(pre[1]["hooks"][0]["command"], PRODUCTION_COMMAND)


if __name__ == "__main__":
    unittest.main()
