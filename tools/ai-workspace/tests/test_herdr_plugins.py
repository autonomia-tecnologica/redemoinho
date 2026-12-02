"""Herdr plugin popups: manifests, context, and fake `herdr`/`git`/`gh`.

Every binary is a temporary fake on `PATH` (or `HERDR_BIN_PATH`); no real Herdr, git repository,
network or window is touched. The plugins are plain Python scripts run with the current interpreter.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

try:
    import tomllib
except ImportError:                     # Python 3.9/3.10: read the few fields as text
    tomllib = None

ROOT = Path(__file__).resolve().parent.parent
PLUGINS = ROOT / "herdr-plugin"
NAMES = ("repos", "diff", "sessions")

FAKE_HERDR = r'''#!/usr/bin/env python3
import json
import os
import sys

args = sys.argv[1:]
log = os.environ.get("FAKE_HERDR_LOG")
if log:
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(args) + "\n")

def emit(value):
    print(json.dumps(value))

if args[:2] == ["workspace", "list"]:
    emit({"result": {"type": "workspace_list", "workspaces": []}})
elif args[:2] == ["pane", "list"]:
    emit({"result": {"type": "pane_list", "panes": []}})
elif args[:2] == ["agent", "list"]:
    path = os.environ.get("FAKE_HERDR_AGENTS")
    agents = []
    if path and os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            agents = json.load(handle)
    emit({"result": {"type": "agent_list", "agents": agents}})
elif args[:2] == ["workspace", "create"]:
    emit({"result": {"workspace": {"workspace_id": "w1"},
                     "tab": {"tab_id": "t1"},
                     "root_pane": {"pane_id": "w1:p1"}}})
elif args[:2] == ["agent", "start"]:
    emit({"result": {"agent": {"name": args[2] if len(args) > 2 else "agent"}}})
elif args[:2] == ["workspace", "report-metadata"]:
    pass
else:
    emit({"result": {}})
'''

FAKE_GIT = r'''#!/usr/bin/env python3
import json
import os
import sys

args = sys.argv[1:]
log = os.environ.get("FAKE_GIT_LOG")
if log:
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(args) + "\n")
env_log = os.environ.get("FAKE_GIT_ENV_LOG")
if env_log:
    with open(env_log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({
            "args": args,
            "GIT_SSH_COMMAND": os.environ.get("GIT_SSH_COMMAND"),
            "GIT_TERMINAL_PROMPT": os.environ.get("GIT_TERMINAL_PROMPT"),
            "GIT_ASKPASS": os.environ.get("GIT_ASKPASS"),
            "SSH_ASKPASS_REQUIRE": os.environ.get("SSH_ASKPASS_REQUIRE"),
        }) + "\n")

if "rev-parse" in args:
    if os.environ.get("FAKE_GIT_NOT_REPO") == "1":
        print("fatal: not a git repository", file=sys.stderr)
        sys.exit(1)
    if "--abbrev-ref" in args:
        print("HEAD" if os.environ.get("FAKE_GIT_DETACHED") == "1"
              else os.environ.get("FAKE_GIT_BRANCH", "main"))
    elif "--short" in args:
        print("abc1234")
    else:
        print("/repo")
elif "status" in args:
    print(" M file.txt")
elif "diff" in args:
    print("diff --git a/file.txt b/file.txt")
    print("+hello")
elif "add" in args:
    if os.environ.get("FAKE_GIT_ADD_FAIL") == "1":
        print("fatal: pathspec did not match any files", file=sys.stderr)
        sys.exit(1)
elif "commit" in args:
    if os.environ.get("FAKE_GIT_COMMIT_FAIL") == "1":
        print("nothing to commit, working tree clean", file=sys.stderr)
        sys.exit(1)
elif "push" in args:
    if os.environ.get("FAKE_GIT_PUSH_FAIL") == "1":
        print("Permission denied (publickey).", file=sys.stderr)
        sys.exit(128)
'''

class PluginTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        self.repo = self.root / "repo-main"
        self.extra = self.root / "repo-extra"
        for path in (self.repo, self.extra):
            path.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.empty_bin = self.root / "empty-bin"
        self.empty_bin.mkdir()
        self.herdr = self._fake("herdr", FAKE_HERDR)
        self.git = self._fake("git", FAKE_GIT)
        bash = shutil.which("bash")
        if bash:
            (self.bin / "bash").symlink_to(bash)
        self.herdr_log = self.root / "herdr.log"
        self.git_log = self.root / "git.log"
        self.git_env_log = self.root / "git-env.log"
        self.agents = self.root / "agents.json"
        self.config = self.root / "config.yaml"
        self.config.write_text(
            f"main: {self.repo}\n"
            f"repos_extra:\n  - {self.extra}\n"
            "profiles:\n  claude: claude\n",
            encoding="utf-8",
        )
        self.env = {key: value for key, value in os.environ.items()
                    if key not in ("HERDR_BIN_PATH", "HERDR_PLUGIN_CONTEXT_JSON",
                                   "HERDR_WORKSPACE_ID", "HERDR_ENV", "AT_WS_CONFIG",
                                   "WS_STATE", "AT_HARNESS_DIR", "AT_SECURITY_DIR", "WS_PYTHON",
                                   "FAKE_HERDR_LOG", "FAKE_HERDR_AGENTS", "FAKE_GIT_LOG",
                                   "FAKE_GIT_ENV_LOG", "FAKE_GIT_NOT_REPO", "FAKE_GIT_BRANCH",
                                   "FAKE_GIT_DETACHED", "FAKE_GIT_ADD_FAIL", "FAKE_GIT_COMMIT_FAIL",
                                   "FAKE_GIT_PUSH_FAIL")}
        self.env.update(
            HOME=str(self.root / "home"),
            PATH=f"{self.bin}:/usr/bin:/bin",
            NO_COLOR="1",
            WS_PYTHON=sys.executable,
            AT_WS_CONFIG=str(self.config),
            WS_STATE=str(self.root / "state"),
            AT_HARNESS_DIR=str(self.root / "no-harness"),
            HERDR_BIN_PATH=str(self.herdr),
            FAKE_HERDR_LOG=str(self.herdr_log),
            FAKE_HERDR_AGENTS=str(self.agents),
            FAKE_GIT_LOG=str(self.git_log),
            FAKE_GIT_ENV_LOG=str(self.git_env_log),
        )

    def _fake(self, name, body):
        path = self.bin / name
        path.write_text(body, encoding="utf-8")
        path.chmod(0o755)
        return path

    def entries(self, path):
        if not path.is_file():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
                if line.strip()]

    def run_plugin(self, name, *args, env=None, text_input=None, timeout=90):
        return subprocess.run(
            [sys.executable, str(PLUGINS / name / f"{name}.py"), *args],
            cwd=str(self.root), env=env or self.env, input=text_input,
            capture_output=True, text=True, timeout=timeout, check=False,
        )

    def context(self, **values):
        return dict(self.env, HERDR_PLUGIN_CONTEXT_JSON=json.dumps(values))

    def manifest(self, name):
        path = PLUGINS / name / "herdr-plugin.toml"
        if tomllib is not None:
            return tomllib.loads(path.read_text(encoding="utf-8"))
        return {"text": path.read_text(encoding="utf-8")}

    # manifests -------------------------------------------------------------------------------
    def test_each_plugin_is_linkable_with_the_tasks_popup_geometry(self):
        for name in NAMES:
            with self.subTest(plugin=name):
                directory = PLUGINS / name
                self.assertTrue((directory / "herdr-plugin.toml").is_file())
                self.assertTrue((directory / f"{name}.py").is_file())
                manifest = self.manifest(name)
                if "text" in manifest:
                    text = manifest["text"]
                    self.assertIn(f'id = "redemoinho.{name}"', text)
                    self.assertIn('placement = "popup"', text)
                    self.assertIn('width = "80%"', text)
                    self.assertIn('height = "70%"', text)
                    self.assertIn(f'"{name}.py"', text)
                    continue
                self.assertEqual(manifest["id"], f"redemoinho.{name}")
                self.assertEqual(manifest["min_herdr_version"], "0.9.5")
                self.assertEqual(len(manifest["panes"]), 1)
                pane = manifest["panes"][0]
                self.assertEqual(pane["id"], name)
                self.assertEqual(pane["placement"], "popup")
                self.assertEqual(pane["width"], "80%")
                self.assertEqual(pane["height"], "70%")
                self.assertEqual(pane["command"], ["python3", f"{name}.py"])

    # repos -----------------------------------------------------------------------------------
    def test_repos_lists_the_config_and_opens_the_selected_repo(self):
        result = self.run_plugin("repos", "2")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("repo-main", result.stdout)
        self.assertIn("repo-extra", result.stdout)
        self.assertIn("abrindo", result.stdout)
        creates = [entry for entry in self.entries(self.herdr_log)
                   if entry[:2] == ["workspace", "create"]]
        self.assertEqual(len(creates), 1, self.entries(self.herdr_log))
        self.assertEqual(creates[0][:4], ["workspace", "create", "--cwd", str(self.extra)])
        self.assertFalse([entry for entry in self.entries(self.herdr_log)
                          if entry[:2] in (["worktree", "create"], ["worktree", "remove"])])

    def test_repos_marks_the_current_repo_from_the_context(self):
        result = self.run_plugin("repos", env=self.context(workspace_cwd=str(self.repo)))
        self.assertEqual(result.returncode, 0, result.stderr)
        line = next(line for line in result.stdout.splitlines() if "repo-main" in line)
        self.assertIn("atual", line)
        self.assertFalse(self.herdr_log.exists(), "listing alone must not open a workspace")

    def test_repos_without_repos_in_the_config_explains_the_empty_list(self):
        self.config.write_text("profiles:\n  claude: claude\n", encoding="utf-8")
        result = self.run_plugin("repos")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("nenhum repositório", result.stdout)

    def test_repos_unknown_selection_does_not_open_anything(self):
        result = self.run_plugin("repos", "missing-repo")
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing-repo", result.stdout)
        self.assertFalse(self.herdr_log.exists())

    # diff ------------------------------------------------------------------------------------
    def test_diff_reads_status_and_diff_with_read_only_git(self):
        result = self.run_plugin("diff", env=self.context(workspace_cwd=str(self.repo)))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("file.txt", result.stdout)
        self.assertIn("+hello", result.stdout)
        calls = self.entries(self.git_log)
        self.assertTrue(calls)
        for call in calls:
            self.assertEqual(call[:3], ["--no-optional-locks", "-C", str(self.repo)])
            self.assertIn(call[3], ("rev-parse", "status", "diff"))
        self.assertFalse([call for call in calls if "push" in call or "reset" in call
                          or "commit" in call or "checkout" in call])

    def test_diff_outside_a_git_repository_stays_readable(self):
        env = dict(self.context(workspace_cwd=str(self.repo)), FAKE_GIT_NOT_REPO="1")
        result = self.run_plugin("diff", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("não é um repositório git", result.stdout)
        self.assertNotIn("Traceback", result.stderr)

    def test_diff_without_git_warns_short(self):
        env = dict(self.context(workspace_cwd=str(self.repo)), PATH=str(self.empty_bin))
        result = self.run_plugin("diff", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("git não encontrado", result.stdout)

    # sessions --------------------------------------------------------------------------------
    def write_agents(self, entries):
        self.agents.write_text(json.dumps(entries), encoding="utf-8")

    def test_sessions_lists_only_the_current_workspace_agents(self):
        self.write_agents([
            {"agent": "opencode", "agent_status": "working", "focused": True,
             "workspace_id": "w1", "pane_id": "w1:p1", "tab_id": "w1:t1",
             "terminal_title": "OC | repo-main", "terminal_title_stripped": "OC | repo-main"},
            {"agent": "claude", "agent_status": "idle", "focused": False,
             "workspace_id": "w2", "pane_id": "w2:p1", "tab_id": "w2:t1",
             "terminal_title": "CL | other", "terminal_title_stripped": "CL | other"},
        ])
        self.config.write_text("profiles:\n  claude: claude\n", encoding="utf-8")
        env = self.context(workspace_id="w1")
        result = self.run_plugin("sessions", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("opencode", result.stdout)
        self.assertIn("working", result.stdout)
        self.assertIn("*opencode", result.stdout)
        self.assertIn("OC | repo-main", result.stdout)
        self.assertNotIn("claude", result.stdout)
        self.assertEqual(self.entries(self.herdr_log), [["agent", "list"]])

    def test_sessions_without_a_workspace_context_lists_every_agent(self):
        self.write_agents([
            {"agent": "opencode", "agent_status": "working", "focused": False,
             "workspace_id": "w1", "pane_id": "w1:p1",
             "terminal_title_stripped": "OC | repo-main"},
            {"agent": "claude", "agent_status": "idle", "focused": False,
             "workspace_id": "w2", "pane_id": "w2:p1",
             "terminal_title_stripped": "CL | other"},
        ])
        result = self.run_plugin("sessions")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("opencode", result.stdout)
        self.assertIn("claude", result.stdout)
        self.assertIn("working", result.stdout)
        self.assertIn("idle", result.stdout)

    def test_sessions_keeps_the_older_name_kind_state_as_fallback(self):
        self.write_agents([
            {"name": "alpha", "workspace_id": "w1", "pane_id": "w1:p1",
             "kind": "claude", "state": "idle"},
        ])
        result = self.run_plugin("sessions")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("alpha", result.stdout)
        self.assertIn("idle", result.stdout)
        self.assertIn("claude", result.stdout)

    def test_sessions_without_herdr_warns_short(self):
        env = dict(self.env, PATH=str(self.empty_bin), HERDR_BIN_PATH="")
        result = self.run_plugin("sessions", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Herdr não encontrado", result.stdout)

    # static boundary -------------------------------------------------------------------------
    def test_plugins_do_not_control_agents_sessions_or_worktrees(self):
        forbidden = ("agent start", "agent prompt", "pane run", "pane send-text",
                     "pane send-keys", "pane close", "pane kill", "worktree create",
                     "worktree remove", "git reset", "gh pr merge", "gh pr close")
        for name in NAMES:
            text = (PLUGINS / name / f"{name}.py").read_text(encoding="utf-8")
            with self.subTest(plugin=name):
                found = [word for word in forbidden if word in text]
                self.assertEqual(found, [])

    def test_no_plugin_commits_or_pushes(self):
        for name in NAMES:
            text = (PLUGINS / name / f"{name}.py").read_text(encoding="utf-8")
            with self.subTest(plugin=name):
                self.assertNotIn('"push"', text)
                self.assertNotIn('"commit"', text)

    def test_plugins_do_not_duplicate_the_backlog_parser_or_open_a_socket(self):
        for name in NAMES:
            text = (PLUGINS / name / f"{name}.py").read_text(encoding="utf-8")
            with self.subTest(plugin=name):
                self.assertNotIn("BACKLOG", text)
                self.assertNotIn("import backlog", text)
                self.assertNotIn("import socket", text)
        self.assertIn("configured_repos", (PLUGINS / "repos" / "repos.py").read_text(encoding="utf-8"))
        self.assertIn("agent\", \"list", (PLUGINS / "sessions" / "sessions.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
