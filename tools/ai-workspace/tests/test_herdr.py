"""Herdr adapter and `workspace open`: a fake `herdr` records argv and answers JSON.

No real Herdr is installed or called. Every repository and a lista de pendencias is temporary.
"""
import ast
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

import herdr  # noqa: E402

CLI = SRC / "cli.py"
HERDR = SRC / "herdr.py"
PLUGIN = ROOT / "herdr-plugin"

# A public adapter function needs a caller outside tests/. The allowlist is empty by design: an
# exception is an explicit edit with a reason, never a quiet addition.
HERDR_ALLOWED = {}
EXPECTED_HERDR_ALLOWED = frozenset()


def public_functions(text):
    """Top-level functions of `text` whose name does not start with `_`, in source order."""
    return [node.name for node in ast.parse(text).body
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")]


def herdr_references(text):
    """Names of `herdr` functions that `text` uses, ignoring definitions, imports and strings."""
    tree = ast.parse(text)
    modules = set()
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "herdr":
                    modules.add(alias.asname or "herdr")
        elif isinstance(node, ast.ImportFrom) and node.module == "herdr":
            for alias in node.names:
                imported.add(alias.asname or alias.name)
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in imported:
            found.add(node.id)
        elif (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
              and node.value.id in modules):
            found.add(node.attr)
    return found


def callers_of(names):
    """Public `names` referenced by `src/*.py` or `herdr-plugin/*.py` outside the adapter itself."""
    found = set()
    for path in sorted(SRC.glob("*.py")) + sorted(PLUGIN.rglob("*.py")):
        if path == HERDR:
            continue
        found |= herdr_references(path.read_text(encoding="utf-8"))
    return found & set(names)

FAKE = r'''#!/usr/bin/env python3
import json
import os
import sys

args = sys.argv[1:]
log = os.environ.get("FAKE_HERDR_LOG")
if log:
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(args) + "\n")

# Global Herdr options come before the subcommand; strip them for dispatch, keep them in the log.
prefix = []
while len(args) >= 2 and args[0] in ("--machine", "--session", "--remote"):
    prefix += args[:2]
    args = args[2:]

fail = os.environ.get("FAKE_HERDR_FAIL")
if fail and " ".join(args[:2]) == fail:
    print("herdr: connection refused", file=sys.stderr)
    print("second line from the remote server", file=sys.stderr)
    sys.exit(1)

state = {}
state_path = os.environ.get("FAKE_HERDR_STATE")
if state_path and os.path.isfile(state_path):
    with open(state_path, encoding="utf-8") as handle:
        state = json.load(handle)

def emit(value):
    print(json.dumps(value))

def live_names():
    return {entry.get("name") for entry in state.get("agents", [])
            if isinstance(entry, dict) and entry.get("name")}

if args[:2] == ["workspace", "list"]:
    emit({"result": {"type": "workspace_list", "workspaces": state.get("workspaces", [])}})
elif args[:2] == ["pane", "list"]:
    emit({"result": {"type": "pane_list", "panes": state.get("panes", [])}})
elif args[:2] == ["agent", "list"]:
    emit({"result": {"type": "agent_list", "agents": state.get("agents", [])}})
elif args[:2] == ["workspace", "focus"]:
    emit({"result": {"type": "workspace_focused",
                     "workspace_id": args[2] if len(args) > 2 else ""}})
elif args[:2] == ["workspace", "close"]:
    emit({"result": {"type": "workspace_closed",
                     "workspace_id": args[2] if len(args) > 2 else ""}})
elif args[:2] == ["status", "server"]:
    running = state.get("server_running", True)
    emit({"status": "running" if running else "stopped", "running": running})
elif args[:2] == ["server", "stop"]:
    emit({"result": {"type": "server_stopped"}})
elif args[:1] == ["server"]:
    emit({"result": {"type": "server_started"}})
elif args[:2] == ["workspace", "create"]:
    emit({"result": {"workspace": {"workspace_id": "w1"},
                     "tab": {"tab_id": "t1"},
                     "root_pane": {"pane_id": "w1:p1"}}})
elif args[:2] == ["agent", "start"]:
    name = args[2] if len(args) > 2 else "agent"
    if name in live_names():
        print("agent name %s is already used" % name, file=sys.stderr)
        sys.exit(1)
    emit({"result": {"agent": {"name": name}}})
elif args[:2] == ["workspace", "report-metadata"]:
    emit({"result": {"ok": True}})
elif args[:2] == ["worktree", "create"]:
    emit({"result": {"type": "worktree_created",
                     "worktree": {"path": "/checkouts/feature", "branch": "feature"},
                     "workspace": {"workspace_id": "w9"}}})
elif args[:2] == ["worktree", "list"]:
    emit({"result": {"type": "worktree_list", "source": {},
                     "worktrees": [{"path": "/repo", "branch": "main",
                                    "open_workspace_id": None}]}})
elif args[:2] == ["worktree", "remove"]:
    emit({"result": {"type": "worktree_removed", "workspace_id": "w9",
                     "path": "/checkouts/feature", "forced": "--force" in args}})
else:
    emit({"result": {}})
'''

BACKLOG = """Próximo id: 200

## Refinadas

### 197. Primeira tarefa
- Descrição: fazer a primeira coisa
- Categoria: Arquitetura
- Prioridade: P1

### 198. Tarefa bloqueada
- Descrição: espera a 197
- Categoria: Arquitetura
- Depende de: 197
"""


def workspace_entry(workspace_id, cwd):
    """A `workspace list` entry for a workspace whose pane sits at `cwd`."""
    return {"workspace_id": workspace_id, "label": Path(cwd).name}


def pane_entry(workspace_id, cwd, pane_id=None, agent=None):
    """A `pane list` entry with `cwd`, `foreground_cwd` and the owning workspace."""
    entry = {"workspace_id": workspace_id, "pane_id": pane_id or f"{workspace_id}:p1",
             "cwd": str(cwd), "foreground_cwd": str(cwd)}
    if agent is not None:
        entry["agent"] = agent
    return entry


class HerdrTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        self.fake = self.root / "herdr"
        self.fake.write_text(FAKE, encoding="utf-8")
        self.fake.chmod(0o755)
        self.log = self.root / "herdr.log"
        self.repo = self.root / "repo"
        self.repo.mkdir()
        (self.repo / "a lista de pendencias").write_text(BACKLOG, encoding="utf-8")
        self.config = self.root / "config.json"
        self.config.write_text(json.dumps({
            "profiles": {"claude": "claude", "opencode": {"harness": "opencode",
                                                          "command": "opencode"}}}),
            encoding="utf-8")
        self.state = self.root / "state"
        self.home = self.root / "home"
        self.home.mkdir()
        self.env = {key: value for key, value in os.environ.items()
                    if key not in ("AT_WS_CONFIG", "WS_STATE", "AT_WS_INSTALL_DIR",
                                   "AT_HARNESS_DIR", "AT_SECURITY_DIR", "HERDR_BIN_PATH",
                                   "HERDR_PLUGIN_CONTEXT_JSON", "HERDR_WORKSPACE_ID",
                                   "FAKE_HERDR_LOG", "FAKE_HERDR_STATE", "FAKE_HERDR_FAIL")}
        self.env.update(HOME=str(self.home), NO_COLOR="1", HERDR_BIN_PATH=str(self.fake),
                        FAKE_HERDR_LOG=str(self.log), AT_WS_CONFIG=str(self.config),
                        WS_STATE=str(self.state), AT_HARNESS_DIR=str(self.root / "no-harness"))
        self._old_bin = os.environ.get("HERDR_BIN_PATH")
        self._old_log = os.environ.get("FAKE_HERDR_LOG")
        self._old_state = os.environ.get("FAKE_HERDR_STATE")
        os.environ["HERDR_BIN_PATH"] = str(self.fake)
        os.environ["FAKE_HERDR_LOG"] = str(self.log)
        os.environ.pop("FAKE_HERDR_STATE", None)
        os.environ.pop("FAKE_HERDR_FAIL", None)

        def restore():
            for name, value in (("HERDR_BIN_PATH", self._old_bin),
                                ("FAKE_HERDR_LOG", self._old_log),
                                ("FAKE_HERDR_STATE", self._old_state)):
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

        self.addCleanup(restore)

    def entries(self):
        if not self.log.is_file():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()
                if line.strip()]

    def write_state(self, workspaces=(), panes=(), agents=(), server_running=None):
        """Herdr state the fake answers `workspace list`, `pane list` and `agent list` with."""
        path = self.root / "herdr-state.json"
        state = {"workspaces": list(workspaces), "panes": list(panes), "agents": list(agents)}
        if server_running is not None:
            state["server_running"] = server_running
        path.write_text(json.dumps(state), encoding="utf-8")
        self.env["FAKE_HERDR_STATE"] = str(path)
        os.environ["FAKE_HERDR_STATE"] = str(path)
        return path

    def run_cli(self, *args, env=None, cwd=None):
        return subprocess.run([sys.executable, str(CLI), *args], env=env or self.env,
                              cwd=str(cwd) if cwd else None,
                              capture_output=True, text=True, check=False, timeout=60)

    # adapter ---------------------------------------------------------------------------------
    def test_available_uses_the_configured_binary(self):
        self.assertTrue(herdr.available())
        os.environ["HERDR_BIN_PATH"] = str(self.root / "absent")
        self.assertFalse(herdr.available())

    def test_create_workspace_parses_the_result_and_keeps_cwd_and_label(self):
        result = herdr.create_workspace(self.repo, "demo")
        self.assertEqual(result, {"workspace_id": "w1", "tab_id": "t1", "pane_id": "w1:p1"})
        self.assertEqual(self.entries()[-1],
                         ["workspace", "create", "--cwd", str(self.repo), "--label", "demo",
                          "--focus"])

    def test_start_agent_passes_kind_pane_and_extra_arguments(self):
        herdr.start_agent("w1:p2", "claude", "claude", ["--settings", "/tmp/settings.json"])
        self.assertEqual(self.entries()[-1],
                         ["agent", "start", "claude", "--kind", "claude", "--pane", "w1:p2",
                          "--", "--settings", "/tmp/settings.json"])

    def test_report_tasks_accepts_an_empty_metadata_response(self):
        self.fake.write_text(
            FAKE.replace('emit({"result": {"ok": True}})', 'pass'),
            encoding="utf-8",
        )
        self.fake.chmod(0o755)
        result = herdr.report_tasks("w1", [{"id": 197}], 197)
        self.assertEqual(result, {"tasks": 1, "next": "197", "task": "", "desc": ""})

    def test_report_tasks_writes_the_four_backlog_tokens(self):
        herdr.report_tasks("w1", [{"id": 197}, {"id": 198}], 197,
                           task_title="Primeira tarefa", task_desc="fazer a primeira coisa")
        entry = self.entries()[-1]
        self.assertEqual(entry[:5], ["workspace", "report-metadata", "w1", "--source",
                                     "redemoinho.tasks"])
        self.assertEqual(entry[5:], ["--token", "tasks=2", "--token", "next=197",
                                     "--token", "task=Primeira tarefa",
                                     "--token", "desc=fazer a primeira coisa"])

    def test_report_tasks_publishes_only_the_backlog_tokens(self):
        herdr.report_tasks("w1", [{"id": 197}], None)
        entry = self.entries()[-1]
        tokens = [entry[index + 1] for index, item in enumerate(entry) if item == "--token"]
        self.assertEqual(tokens, ["tasks=1", "next=", "task=", "desc="])

    def test_report_tasks_truncates_the_description_token(self):
        result = herdr.report_tasks("w1", [{"id": 197}], 197, task_title="Tarefa",
                                    task_desc="palavra " * 40)
        self.assertEqual(len(result["desc"]), 120)
        self.assertTrue(result["desc"].startswith("palavra palavra"))

    def test_readme_documents_every_published_sidebar_token(self):
        herdr.report_tasks("w1", [], None)
        entry = self.entries()[-1]
        names = [entry[index + 1].split("=", 1)[0]
                 for index, item in enumerate(entry) if item == "--token"]
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("[ui.sidebar.spaces]", readme)
        for name in names:
            self.assertIn(f'"${name}"', readme)

    def test_worktree_create_passes_cwd_branch_and_base(self):
        result = herdr.worktree_create(self.repo, "feature", "origin/main")
        self.assertEqual(result, {"path": "/checkouts/feature", "branch": "feature",
                                  "workspace_id": "w9"})
        self.assertEqual(self.entries()[-1],
                         ["worktree", "create", "--cwd", str(self.repo), "--branch", "feature",
                          "--base", "origin/main"])
        self.assertNotIn("--trust-repository", self.entries()[-1])

    def test_worktree_list_returns_herdr_entries(self):
        entries = herdr.worktree_list(self.repo)
        self.assertEqual(entries, [{"path": "/repo", "branch": "main",
                                    "open_workspace_id": None}])
        self.assertEqual(self.entries()[-1], ["worktree", "list", "--cwd", str(self.repo)])

    def test_find_workspace_matches_the_pane_cwd_and_prefers_the_caller(self):
        other = self.root / "other"
        other.mkdir()
        missing = self.root / "missing"
        missing.mkdir()
        self.write_state(
            workspaces=[workspace_entry("w4", self.repo), workspace_entry("w6", self.repo),
                        workspace_entry("w5", other)],
            panes=[pane_entry("w4", self.repo), pane_entry("w6", self.repo),
                   pane_entry("w5", other)])
        self.assertEqual(herdr.find_workspace(self.repo), "w4")
        self.assertEqual(herdr.find_workspace(self.repo, prefer="w6"), "w6")
        self.assertEqual(herdr.find_workspace(other), "w5")
        self.assertEqual(herdr.find_workspace(missing), "")

    def test_focus_workspace_calls_herdr_with_the_id(self):
        self.assertEqual(herdr.focus_workspace("w6"), "w6")
        self.assertEqual(self.entries()[-1], ["workspace", "focus", "w6"])

    def test_agent_kind_returns_the_first_agent_pane_of_the_workspace(self):
        self.write_state(
            workspaces=[workspace_entry("w4", self.repo), workspace_entry("w5", self.repo)],
            panes=[pane_entry("w4", self.repo, "w4:p1"),
                   pane_entry("w4", self.repo, "w4:p2", agent="opencode"),
                   pane_entry("w5", self.repo, "w5:p1", agent="claude")])
        self.assertEqual(herdr.agent_kind("w4"), "opencode")
        self.assertEqual(herdr.agent_kind("w9"), "")
        self.assertEqual(self.entries()[-1], ["pane", "list"])

    def test_agent_kind_is_empty_when_the_workspace_has_no_agent(self):
        self.write_state(workspaces=[workspace_entry("w4", self.repo)],
                         panes=[pane_entry("w4", self.repo)])
        self.assertEqual(herdr.agent_kind("w4"), "")

    def test_idle_pane_returns_the_first_pane_without_an_agent(self):
        self.write_state(workspaces=[workspace_entry("w4", self.repo)],
                         panes=[pane_entry("w4", self.repo, "w4:p1"),
                                pane_entry("w4", self.repo, "w4:p2", agent="claude"),
                                pane_entry("w4", self.repo, "w4:p3")])
        self.assertEqual(herdr.idle_pane("w4"), "w4:p1")
        self.assertEqual(herdr.idle_pane("w9"), "")

    def test_agent_name_is_sanitized_and_free_among_live_agents(self):
        spaced = self.root / "My Repo!"
        spaced.mkdir()
        self.assertEqual(herdr.agent_name(spaced), "my-repo")
        numbered = self.root / "2026-tool"
        numbered.mkdir()
        self.assertEqual(herdr.agent_name(numbered), "repo-2026-tool")
        self.write_state(agents=[{"name": "repo"}, {"name": "claude"}])
        self.assertEqual(herdr.agent_name(self.repo), "repo-2")

    def test_worktree_remove_uses_force_only_when_asked(self):
        self.assertEqual(herdr.worktree_remove("w9"), {"path": "/checkouts/feature",
                                                       "forced": False})
        self.assertEqual(self.entries()[-1], ["worktree", "remove", "--workspace", "w9"])
        self.assertEqual(herdr.worktree_remove("w9", force=True), {"path": "/checkouts/feature",
                                                                   "forced": True})
        self.assertEqual(self.entries()[-1],
                         ["worktree", "remove", "--workspace", "w9", "--force"])
        self.assertNotIn("--trust-repository", self.entries()[-1])

    # global target options -------------------------------------------------------------------
    def test_target_prefix_goes_before_the_subcommand_in_fixed_order(self):
        target = herdr.Target(remote="desktop@nas", session="work", machine="nas")
        herdr.create_workspace(self.repo, "demo", target=target)
        self.assertEqual(self.entries()[-1],
                         ["--machine", "nas", "--session", "work", "--remote", "desktop@nas",
                          "workspace", "create", "--cwd", str(self.repo), "--label", "demo",
                          "--focus"])

    def test_target_is_forwarded_by_every_herdr_call(self):
        target = herdr.Target(machine="nas")
        herdr.find_workspace(self.repo, target=target)
        herdr.focus_workspace("w1", target=target)
        herdr.agent_kind("w1", target=target)
        herdr.agent_name(self.repo, target=target)
        herdr.report_tasks("w1", [], None, target=target)
        herdr.start_agent("w1:p1", "claude", "repo", target=target)
        herdr.worktree_create(self.repo, "feature", target=target)
        herdr.worktree_list(self.repo, target=target)
        herdr.worktree_remove("w9", target=target)
        entries = self.entries()
        self.assertTrue(entries)
        for entry in entries:
            with self.subTest(entry=entry):
                self.assertEqual(entry[:2], ["--machine", "nas"])

    def test_target_omits_the_options_not_given(self):
        herdr.focus_workspace("w1", target=herdr.Target(session="work"))
        self.assertEqual(self.entries()[-1], ["--session", "work", "workspace", "focus", "w1"])
        self.assertNotIn("--machine", self.entries()[-1])
        self.assertNotIn("--remote", self.entries()[-1])

    def test_target_parse_accepts_space_and_equals_forms_anywhere(self):
        target, rest = herdr.Target.parse(
            ["repo", "--machine=nas", "--session", "work", "--remote", "desktop@nas"])
        self.assertEqual(rest, ["repo"])
        self.assertEqual(target.prefix(),
                         ["--machine", "nas", "--session", "work", "--remote", "desktop@nas"])
        empty, rest = herdr.Target.parse(["repo", "feature"])
        self.assertEqual(rest, ["repo", "feature"])
        self.assertEqual(empty.prefix(), [])

    def test_target_parse_refuses_a_missing_or_option_like_value(self):
        for argv in (["--machine"], ["--machine="], ["--session", "--remote", "host"],
                     ["--remote", ""], ["--remote", "-x"]):
            with self.subTest(argv=argv), self.assertRaises(ValueError):
                herdr.Target.parse(argv)

    # CLI -------------------------------------------------------------------------------------
    def test_open_without_herdr_exits_one_with_the_install_hint(self):
        env = {key: value for key, value in self.env.items()
               if key not in ("HERDR_BIN_PATH", "FAKE_HERDR_LOG")}
        env["PATH"] = str(self.root / "empty-bin")
        result = self.run_cli("open", str(self.repo), env=env)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("herdr.dev", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_open_runs_workspace_agent_and_token_in_order(self):
        result = self.run_cli("open", str(self.repo), "--agent", "claude", "--label", "demo")
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        create = next(entry for entry in entries if entry[:2] == ["workspace", "create"])
        agent = next(entry for entry in entries if entry[:2] == ["agent", "start"])
        report = next(entry for entry in entries
                      if entry[:2] == ["workspace", "report-metadata"])
        self.assertEqual(create, ["workspace", "create", "--cwd", str(self.repo),
                                  "--label", "demo", "--focus"])
        self.assertFalse([entry for entry in entries if entry[:2] == ["pane", "split"]],
                         "the main agent owns the workspace root pane: no shell pane to split")
        self.assertEqual(agent[:7], ["agent", "start", "repo", "--kind", "claude",
                                     "--pane", "w1:p1"])
        self.assertEqual(agent[7], "--")
        self.assertIn("--settings", agent)
        self.assertEqual(report[5:], ["--token", "tasks=2", "--token", "next=197",
                                      "--token", "task=Primeira tarefa",
                                      "--token", "desc=fazer a primeira coisa"])
        self.assertFalse([entry for entry in entries if entry[:2] == ["pane", "report-metadata"]],
                         "Herdr already renders agent/title/state; no pane tokens without a consumer")
        self.assertIn("demo", result.stdout)

    def test_open_second_time_focuses_the_existing_workspace(self):
        self.write_state(workspaces=[workspace_entry("w1", self.repo)],
                         panes=[pane_entry("w1", self.repo)])
        result = self.run_cli("open", str(self.repo), "--agent", "claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        self.assertIn(["workspace", "focus", "w1"], entries)
        for command in (["workspace", "create"], ["pane", "split"], ["agent", "start"]):
            self.assertFalse([entry for entry in entries if entry[:2] == command], command)
        report = next(entry for entry in entries if entry[:2] == ["workspace", "report-metadata"])
        self.assertEqual(report[2], "w1")
        self.assertIn("já estava aberto", result.stdout)

    def test_open_ensure_agent_starts_the_agent_and_publishes_tokens_when_missing(self):
        self.write_state(workspaces=[workspace_entry("w1", self.repo)],
                         panes=[pane_entry("w1", self.repo)])
        result = self.run_cli("open", str(self.repo), "--ensure-agent")
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        self.assertIn(["workspace", "focus", "w1"], entries)
        self.assertFalse([entry for entry in entries if entry[:2] == ["workspace", "create"]])
        self.assertFalse([entry for entry in entries if entry[:2] == ["pane", "split"]])
        agent = next(entry for entry in entries if entry[:2] == ["agent", "start"])
        self.assertEqual(agent[:6], ["agent", "start", "repo", "--kind", "claude", "--pane"])
        self.assertEqual(agent[6], "w1:p1")
        report = next(entry for entry in entries
                      if entry[:2] == ["workspace", "report-metadata"])
        self.assertEqual(report[5:], ["--token", "tasks=2", "--token", "next=197",
                                      "--token", "task=Primeira tarefa",
                                      "--token", "desc=fazer a primeira coisa"])

    def test_open_ensure_agent_skips_when_an_agent_is_already_live(self):
        self.write_state(workspaces=[workspace_entry("w1", self.repo)],
                         panes=[pane_entry("w1", self.repo, agent="claude")])
        result = self.run_cli("open", str(self.repo), "--ensure-agent")
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        self.assertFalse([entry for entry in entries if entry[:2] == ["agent", "start"]],
                         "no duplicate agent when one is already live")
        report = next(entry for entry in entries
                      if entry[:2] == ["workspace", "report-metadata"])
        self.assertEqual(report[2], "w1")

    def test_open_prefers_the_callers_workspace_when_the_cwd_matches(self):
        self.write_state(
            workspaces=[workspace_entry("w4", self.repo), workspace_entry("w6", self.repo)],
            panes=[pane_entry("w4", self.repo), pane_entry("w6", self.repo)])
        env = dict(self.env, HERDR_WORKSPACE_ID="w6")
        result = self.run_cli("open", ".", env=env, cwd=self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        focus = [entry for entry in self.entries() if entry[:2] == ["workspace", "focus"]]
        self.assertEqual(focus, [["workspace", "focus", "w6"]])

    def test_open_uses_a_free_agent_name_when_the_profile_name_is_live(self):
        self.write_state(agents=[{"name": "claude", "workspace_id": "w5",
                                  "pane_id": "w5:p2"}])
        result = self.run_cli("open", str(self.repo), "--agent", "claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        agent = next(entry for entry in self.entries() if entry[:2] == ["agent", "start"])
        self.assertNotEqual(agent[2], "claude")
        self.assertRegex(agent[2], r"^[a-z][a-z0-9_-]{0,31}$")

    def test_open_agent_name_gets_a_suffix_when_the_repo_base_is_live(self):
        self.write_state(agents=[{"name": "repo"}])
        result = self.run_cli("open", str(self.repo), "--agent", "claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        agent = next(entry for entry in self.entries() if entry[:2] == ["agent", "start"])
        self.assertEqual(agent[2], "repo-2")

    def test_open_other_repo_still_creates_a_workspace(self):
        other = self.root / "other"
        other.mkdir()
        self.write_state(workspaces=[workspace_entry("w4", other)],
                         panes=[pane_entry("w4", other)])
        result = self.run_cli("open", str(self.repo), "--agent", "claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        self.assertTrue([entry for entry in entries if entry[:2] == ["workspace", "create"]])
        self.assertFalse([entry for entry in entries if entry[:2] == ["workspace", "focus"]])

    def test_tasks_without_herdr_still_lists_the_backlog(self):
        env = {key: value for key, value in self.env.items()
               if key not in ("HERDR_BIN_PATH", "FAKE_HERDR_LOG")}
        env.update(PATH=str(self.root / "empty-bin"), HERDR_WORKSPACE_ID="w1")
        result = self.run_cli("tasks", env=env, cwd=self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Primeira tarefa", result.stdout)
        self.assertFalse(self.log.exists())

    def test_open_opencode_sets_the_generated_config_on_the_workspace(self):
        result = self.run_cli("open", str(self.repo), "--agent", "opencode")
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        create = next(entry for entry in entries if entry[:2] == ["workspace", "create"])
        self.assertIn("OPENCODE_CONFIG=", " ".join(create))
        self.assertFalse([entry for entry in entries if entry[:2] == ["pane", "split"]])
        agent = next(entry for entry in entries if entry[:2] == ["agent", "start"])
        self.assertEqual(agent[6], "w1:p1")
        self.assertIn("--standalone", agent)

    def test_open_accepts_a_worktree_checkout(self):
        checkout = self.root / "worktrees" / "feature"
        checkout.mkdir(parents=True)
        self.write_state(workspaces=[workspace_entry("w4", self.repo)],
                         panes=[pane_entry("w4", self.repo)])
        result = self.run_cli("open", str(checkout), "--agent", "claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        create = next(entry for entry in self.entries() if entry[:2] == ["workspace", "create"])
        self.assertEqual(create[:4], ["workspace", "create", "--cwd", str(checkout)])

    # restart ---------------------------------------------------------------------------------
    def wait_for_entry(self, expected, timeout=3):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if expected in self.entries():
                return True
            time.sleep(0.02)
        return expected in self.entries()

    def test_restart_detached_closes_and_recreates_the_agent_space(self):
        self.write_state(workspaces=[workspace_entry("w4", self.repo)],
                         panes=[pane_entry("w4", self.repo)])
        result = self.run_cli("restart", "--detach", str(self.repo), "--session", "work")
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        close = entries.index(["--session", "work", "workspace", "close", "w4"])
        create = next(index for index, entry in enumerate(entries)
                      if entry[2:4] == ["workspace", "create"])
        agent = next(index for index, entry in enumerate(entries)
                     if entry[2:4] == ["agent", "start"])
        report = next(index for index, entry in enumerate(entries)
                      if entry[2:4] == ["workspace", "report-metadata"])
        self.assertLess(close, create, "close before recreating the space")
        self.assertLess(create, agent, "the new space exists before the agent starts")
        self.assertLess(agent, report, "the tokens are published after the agent")
        for entry in entries:
            with self.subTest(entry=entry):
                self.assertEqual(entry[:2], ["--session", "work"])

    def test_restart_detached_server_stops_and_starts_with_the_target(self):
        prefix = ["--machine", "nas", "--session", "work", "--remote", "desktop@nas"]
        result = self.run_cli("restart", "--detach", "--server", *prefix)
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        self.assertIn(prefix + ["status", "server", "--json"], entries)
        self.assertIn(prefix + ["server", "stop"], entries)
        self.assertTrue(self.wait_for_entry(prefix + ["server"]),
                        "the headless server starts after the stop")
        for entry in entries:
            with self.subTest(entry=entry):
                self.assertEqual(entry[:len(prefix)], prefix)

    def test_restart_server_refuses_a_stopped_server_without_effect(self):
        self.write_state(server_running=False)
        result = self.run_cli("restart", "--server", "--session", "work")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("nada a reiniciar", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        commands = [entry[2:] for entry in self.entries()]
        self.assertEqual(commands, [["status", "server", "--json"]])

    def test_restart_visible_without_a_workspace_does_nothing(self):
        result = self.run_cli("restart", str(self.repo), "--session", "work")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("nenhum workspace", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        commands = [entry[2:] for entry in self.entries()]
        self.assertNotIn(["workspace", "close", "w4"], commands)
        self.assertFalse([command for command in commands if command[:2] == ["workspace", "create"]])

    # global target options -------------------------------------------------------------------
    def test_open_forwards_the_global_options_to_every_herdr_call(self):
        result = self.run_cli("open", str(self.repo), "--agent", "claude",
                              "--machine", "nas", "--session", "work",
                              "--remote", "desktop@nas")
        self.assertEqual(result.returncode, 0, result.stderr)
        prefix = ["--machine", "nas", "--session", "work", "--remote", "desktop@nas"]
        entries = self.entries()
        self.assertTrue(entries)
        for entry in entries:
            with self.subTest(entry=entry):
                self.assertEqual(entry[:len(prefix)], prefix)

    def test_open_sends_only_the_global_options_given(self):
        result = self.run_cli("open", str(self.repo), "--agent", "claude",
                              "--session", "work")
        self.assertEqual(result.returncode, 0, result.stderr)
        for entry in self.entries():
            with self.subTest(entry=entry):
                self.assertEqual(entry[:2], ["--session", "work"])
                self.assertNotIn("--machine", entry)
                self.assertNotIn("--remote", entry)

    def test_open_refuses_an_invalid_global_option_before_herdr(self):
        for args in (["--machine"], ["--machine="], ["--remote", "-x"]):
            with self.subTest(args=args):
                result = self.run_cli("open", str(self.repo), *args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertFalse(self.log.exists(), "no Herdr call for an invalid option")

    def test_open_connection_failure_is_one_line_without_retry(self):
        env = dict(self.env, FAKE_HERDR_FAIL="workspace list")
        result = self.run_cli("open", str(self.repo), "--machine", "nas", env=env)
        self.assertEqual(result.returncode, 1, result.stderr)
        lines = [line for line in result.stderr.splitlines() if line.strip()]
        self.assertEqual(len(lines), 1, result.stderr)
        self.assertIn("workspace list", lines[0])
        self.assertNotIn("Traceback", result.stderr)
        attempts = [entry for entry in self.entries() if entry[-2:] == ["workspace", "list"]]
        self.assertEqual(len(attempts), 1, "no blind retry after a connection failure")

    def test_worktree_new_forwards_the_global_options(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q", "-b", "main"], check=True)
        result = self.run_cli("worktree", "new", str(self.repo), "feature",
                              "--machine", "nas", "--session", "work",
                              "--remote", "desktop@nas")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.entries()[-1],
                         ["--machine", "nas", "--session", "work", "--remote", "desktop@nas",
                          "worktree", "create", "--cwd", str(self.repo), "--branch", "feature"])

    def test_worktree_list_forwards_only_the_options_given(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q", "-b", "main"], check=True)
        result = self.run_cli("worktree", "list", str(self.repo), "--session", "work")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.entries()[-1],
                         ["--session", "work", "worktree", "list", "--cwd", str(self.repo)])

    def test_worktree_connection_failure_is_one_line_without_retry(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q", "-b", "main"], check=True)
        env = dict(self.env, FAKE_HERDR_FAIL="worktree create")
        result = self.run_cli("worktree", "new", str(self.repo), "feature",
                              "--machine", "nas", env=env)
        self.assertEqual(result.returncode, 1, result.stderr)
        lines = [line for line in result.stderr.splitlines() if line.strip()]
        self.assertEqual(len(lines), 1, result.stderr)
        self.assertIn("worktree create", lines[0])
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(len(self.entries()), 1, "no blind retry after a connection failure")

    def test_tasks_does_not_accept_the_global_options(self):
        result = self.run_cli("tasks", "--machine", "nas", cwd=self.repo)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertFalse(self.log.exists())

    def test_help_lists_the_global_options(self):
        result = self.run_cli("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        for option in ("--machine", "--session", "--remote"):
            self.assertIn(option, result.stdout)


class HerdrBrakeTest(unittest.TestCase):
    """`src/herdr.py` is a minimal wrapper: a public function only lives with a real consumer."""

    def test_public_functions_are_the_top_level_defs_without_underscore(self):
        text = ("def available():\n    pass\n\ndef _private():\n    pass\n\n"
                "class C:\n    def method(self):\n        pass\n")
        self.assertEqual(public_functions(text), ["available"])

    def test_definition_import_and_string_are_not_callers(self):
        text = 'import herdr\nfrom herdr import version\n"herdr.available"\n'
        self.assertEqual(herdr_references(text), set())

    def test_attribute_and_from_import_count_as_callers(self):
        self.assertEqual(herdr_references("import herdr\nherdr.available()\n"), {"available"})
        self.assertEqual(herdr_references("from herdr import version\nversion()\n"), {"version"})
        self.assertEqual(herdr_references("import herdr as h\nh.worktree_list(1)\n"),
                         {"worktree_list"})

    def test_every_public_function_has_a_caller_outside_tests(self):
        names = public_functions(HERDR.read_text(encoding="utf-8"))
        referenced = callers_of(names)
        missing = sorted(name for name in names
                         if name not in referenced and name not in HERDR_ALLOWED)
        self.assertEqual(
            missing, [],
            "src/herdr.py is a minimal wrapper: every public function needs a caller in src/ or "
            "herdr-plugin/ (tests/ does not count); orphans: " + ", ".join(missing)
            + " (ARCH.md, Integração externa)",
        )

    def test_allowlist_is_exactly_empty(self):
        self.assertEqual(set(HERDR_ALLOWED), EXPECTED_HERDR_ALLOWED)

    def test_every_exception_has_a_reason(self):
        for name, reason in HERDR_ALLOWED.items():
            with self.subTest(function=name):
                self.assertTrue(reason.strip(), f"{name} needs a reason")


if __name__ == "__main__":
    unittest.main()
