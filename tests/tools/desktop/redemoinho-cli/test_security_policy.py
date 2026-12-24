"""Item 307: the deterministic harness of the Claude side, tested without a model in the loop.

Covers the rendered settings of the real `docs/harness/enforced.yaml` (deny for every path of the
Aceite, sandbox on), the honest `aplicacao` marks, the merge into the global settings, and the
versioned pre-commit (F01) run against a throwaway git repo. The gate hook itself (what it denies, and
that it fails closed) is exercised in test_harness.py with fixture rules; here it also runs against the
real rules."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
REPO = ROOT.parent.parent.parent
GATE = ROOT / "security" / "gate.py"
HARNESS = REPO / "docs" / "harness"
PRE_COMMIT = REPO / ".githooks" / "pre-commit"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "security"))
import gate  # noqa: E402

SECRETS = ["~/.ssh", "~/.config/sops/age", "~/.config/painel", "~/.config/redemoinho-api",
           "~/.config/gh", "~/.config/sunshine/credentials"]
BRAKES = ["~/.config/git/hooks", "~/.config/forced-harness/state", "~/.config/forced-harness/config.yaml",
          "~/.config/systemd/user"]


class RenderedPolicyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = gate.load_rules(HARNESS)
        cls.settings = gate.build_settings(cls.document)
        cls.deny = cls.settings["permissions"]["deny"]

    def test_committed_settings_is_the_render_of_the_repo_harness(self):
        committed = json.loads((ROOT / "security" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(committed, json.loads(json.dumps(self.settings)))

    def test_every_secret_is_denied_to_read_and_bash(self):
        for path in SECRETS:
            with self.subTest(path=path):
                self.assertIn(f"Read({path}/**)", self.deny)
                self.assertIn(f"Bash(*{path}/*)", self.deny)
                self.assertIn(f"Bash(*{path.replace('~', '$HOME', 1)}/*)", self.deny)

    def test_every_brake_is_denied_to_write(self):
        for path in BRAKES:
            with self.subTest(path=path):
                self.assertTrue(f"Edit({path}/**)" in self.deny or f"Edit({path})" in self.deny)
        self.assertFalse(any(entry.startswith("Write(") for entry in self.deny))

    def test_previous_denies_are_kept(self):
        for entry in ("Bash(sudo:*)", "Bash(git push:*)", "Bash(ssh:*)", "Edit(./**/.env)"):
            self.assertIn(entry, self.deny)

    def test_sandbox_on_off_is_left_to_the_person(self):
        sandbox = self.settings["sandbox"]
        self.assertNotIn("enabled", sandbox)
        self.assertIs(sandbox["allowUnsandboxedCommands"], False)
        files = sandbox["filesystem"]
        self.assertEqual(files["allowWrite"], ["/tmp", "~/.config"])
        self.assertEqual(files["denyRead"], SECRETS)
        self.assertEqual(files["denyWrite"], BRAKES)
        domains = sandbox["network"]["allowedDomains"]
        self.assertIn("github.com", domains)
        self.assertNotIn("*", domains)

    def test_security_tools_reach_the_hook(self):
        matcher = self.settings["hooks"]["PreToolUse"][0]["matcher"].split("|")
        for tool in ("Read", "Glob", "Grep", "Bash", "Write", "Edit", "NotebookEdit",
                     "Task", "Agent"):
            self.assertIn(tool, matcher)

    def test_sandbox_item_without_lists_is_an_error(self):
        document = {"itens": [{"id": "F13", "tipo": "sandbox"}], "listas": {}}
        with self.assertRaises(ValueError):
            gate.sandbox_settings(document)


class AplicacaoTest(unittest.TestCase):
    def test_every_item_says_applied_or_pending_and_why(self):
        for item in gate.load_rules(HARNESS)["itens"]:
            with self.subTest(item=item["id"]):
                text = str(item.get("aplicacao") or "")
                self.assertRegex(text, r"^(aplicado|pendente): \S")

    def test_f01_is_the_gitleaks_staged_hook_and_reports_the_clone_state(self):
        item = gate.find_item(gate.load_rules(HARNESS), "F01")
        self.assertIn("gitleaks git --staged --redact", item["parametro"])
        self.assertEqual(item["falha"], "fechar")
        if item["aplicacao"].startswith("aplicado"):
            self.assertTrue(self.hooks_are_wired(),
                            "F01 says aplicado but this clone has no hooks; run `make hooks`")
        else:
            self.assertIn("make hooks", item["aplicacao"])

    def hooks_are_wired(self):
        """True when this clone's .git/hooks point at the repo's .githooks (what `make hooks` does)."""
        common = subprocess.run(
            ["git", "-C", str(REPO), "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True, text=True)
        if common.returncode != 0:
            return False
        hooks = Path(common.stdout.strip()) / "hooks"
        for name in ("pre-commit", "pre-push"):
            link = hooks / name
            if not link.is_file() or link.resolve() != (REPO / ".githooks" / name).resolve():
                return False
        return True

    def test_f15_is_applied_and_declares_the_other_tools_gap(self):
        item = gate.find_item(gate.load_rules(HARNESS), "F15")
        self.assertEqual(item["tipo"], "hook")
        self.assertEqual(item["alvo"], "Task|Agent")
        self.assertEqual(item["falha"], "fechar")
        self.assertTrue(item["aplicacao"].startswith("aplicado"))
        self.assertIn("Codex", item["lacunas"])


class GlobalMergeTest(unittest.TestCase):
    def merge(self, config):
        from redemoinho_cli.features.harness import hooks
        base = gate.build_settings(gate.load_rules(HARNESS))
        hooks._merge_global_policy(config, base)
        return config

    def test_merge_is_a_union_idempotent_and_keeps_the_persons_entries(self):
        config = self.merge({"permissions": {"deny": ["Bash(rm -rf /:*)"], "allow": ["Bash(ls:*)"]},
                             "sandbox": {"filesystem": {"allowWrite": ["~/mine"]}}, "model": "x"})
        self.assertIn("Bash(rm -rf /:*)", config["permissions"]["deny"])
        self.assertIn("Read(~/.ssh/**)", config["permissions"]["deny"])
        self.assertEqual(config["permissions"]["allow"], ["Bash(ls:*)"])
        self.assertEqual(config["model"], "x")
        self.assertNotIn("enabled", config["sandbox"])
        self.assertEqual(config["sandbox"]["filesystem"]["allowWrite"], ["~/mine", "/tmp", "~/.config"])
        again = json.loads(json.dumps(config))
        self.assertEqual(self.merge(again), config)

    def test_install_claude_hooks_writes_deny_and_sandbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            target = home / ".claude" / "settings.json"
            script = (
                "import sys; sys.path.insert(0, %r); import json; from redemoinho_cli.features.harness import hooks; "
                "print(json.dumps(hooks.install_claude_hooks(%r)))" % (str(ROOT), str(target)))
            env = dict(os.environ, CLAUDE_PROJECT_DIR=str(REPO), HOME=str(home), AT_HARNESS_DIR=str(HARNESS),
                       WS_STATE=str(home / "s"))
            env.pop("WS_PYTHON", None)
            proc = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            written = json.loads(target.read_text(encoding="utf-8"))
            self.assertIn("Read(~/.ssh/**)", written["permissions"]["deny"])
            self.assertNotIn("enabled", written["sandbox"])
            self.assertIn("PreToolUse", written["hooks"])


class RealRulesHookTest(unittest.TestCase):
    """The hook with the repo's own enforced.yaml and a throwaway HOME."""

    def run_gate(self, home, payload):
        env = dict(os.environ, CLAUDE_PROJECT_DIR=str(REPO), HOME=str(home), AT_HARNESS_DIR=str(HARNESS),
                   AT_HARNESS_STATE=str(home / "state"))
        env.pop("WS_PYTHON", None)
        proc = subprocess.run([sys.executable, str(GATE)], input=json.dumps(payload), env=env,
                              capture_output=True, text=True)
        out = json.loads(proc.stdout) if proc.stdout.strip() else {}
        return out.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"

    def test_cat_ssh_key_and_write_git_hook_are_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            pre = {"hook_event_name": "PreToolUse", "session_id": "s"}
            self.assertTrue(self.run_gate(home, dict(pre, tool_name="Bash",
                            tool_input={"command": "cat ~/.ssh/id_ed25519"})))
            self.assertTrue(self.run_gate(home, dict(pre, tool_name="Write",
                            tool_input={"file_path": str(home / ".config/git/hooks/x")})))
            self.assertFalse(self.run_gate(home, dict(pre, tool_name="Read",
                             tool_input={"file_path": str(home / "repo/x")})))

    def test_environment_rule_sources_are_denied_to_writes_and_bash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            (root / "docs" / "harness").mkdir(parents=True)
            (root / "instance" / "harness").mkdir(parents=True)
            pre = {"hook_event_name": "PreToolUse", "session_id": "s", "cwd": str(root)}
            protected = ("docs/harness/environment.json", "instance/harness/environment.json",
                         "instance/harness/environment-pending.json")
            for relative in protected:
                path = root / relative
                for tool in ("Write", "Edit"):
                    with self.subTest(tool=tool, path=relative):
                        self.assertTrue(self.run_gate(root, dict(
                            pre, tool_name=tool, tool_input={"file_path": str(path)})))
                with self.subTest(tool="Write-relative", path=relative):
                    self.assertTrue(self.run_gate(root, dict(
                        pre, tool_name="Write", tool_input={"file_path": relative})))
            commands = (
                "echo x > docs/harness/environment.json",
                "echo x>docs/harness/environment.json",
                "printf x | tee instance/harness/environment.json",
                "sed -i 's/a/b/' instance/harness/environment-pending.json",
                "cp /tmp/x docs/harness/environment.json",
                "mv x instance/harness/environment.json",
                "rm -f instance/harness/environment.json",
                "git checkout -- docs/harness/environment.json",
                f"python3 -c \"open('{root}/docs/harness/environment.json','w').write('x')\"",
            )
            for command in commands:
                with self.subTest(command=command):
                    self.assertTrue(self.run_gate(root, dict(
                        pre, tool_name="Bash", tool_input={"command": command})))
            self.assertFalse(self.run_gate(root, dict(
                pre, tool_name="Read", tool_input={"file_path": str(root / protected[0])})))
            self.assertFalse(self.run_gate(root, dict(
                pre, tool_name="Bash", tool_input={"command": "cat docs/harness/environment.json"})))
            self.assertFalse(self.run_gate(root, dict(
                pre, tool_name="Write", tool_input={"file_path": str(root / "docs/harness/other.json")})))


@unittest.skipUnless(shutil.which("gitleaks") and shutil.which("git"), "gitleaks/git ausente")
class PreCommitTest(unittest.TestCase):
    FAKE = "AKIA" + "QYLPMN5HHHFPZAM1"      # AWS-shaped fake assembled at runtime: no key-like literal in the repo

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name) / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.git("config", "core.hooksPath", str(self.repo / ".git" / "hooks"))   # no global dispatcher
        hook = self.repo / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.symlink_to(PRE_COMMIT)

    def git(self, *args, path=None):
        env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
        if path is not None:
            env["PATH"] = path
        return subprocess.run(["git", "-C", str(self.repo), *args], env=env, capture_output=True, text=True)

    def test_clean_commit_passes(self):
        (self.repo / "a.txt").write_text("hello\n", encoding="utf-8")
        self.git("add", "a.txt")
        proc = self.git("commit", "-q", "-m", "x")
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_commit_with_a_secret_is_blocked(self):
        (self.repo / "k.env").write_text(f"aws_access_key_id = {self.FAKE}\naws_secret_access_key = "
                                         "wJalrXUtnFEMI/K7MDENG/bPxRfiCYzZ3rQp9n2B\n", encoding="utf-8")
        self.git("add", "k.env")
        proc = self.git("commit", "-q", "-m", "x")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("bloqueado", proc.stderr)
        self.assertNotIn(self.FAKE, proc.stdout + proc.stderr)       # --redact

    def test_missing_gitleaks_blocks_the_commit(self):
        (self.repo / "a.txt").write_text("hello\n", encoding="utf-8")
        self.git("add", "a.txt")
        bin_dir = Path(self._tmp.name) / "bin"
        bin_dir.mkdir()
        for tool in ("git", "sh", "dirname", "basename", "cat", "sed", "grep"):
            found = shutil.which(tool)
            if found:
                (bin_dir / tool).symlink_to(found)
        proc = self.git("commit", "-q", "-m", "x", path=str(bin_dir))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("gitleaks ausente", proc.stderr)


if __name__ == "__main__":
    unittest.main()
