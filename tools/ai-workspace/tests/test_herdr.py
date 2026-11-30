"""Herdr adapter and `workspace open`: a fake `herdr` records argv and answers JSON.

No real Herdr is installed or called. Every repository and a lista de pendencias is temporary.
"""
import ast
import json
import os
import subprocess
import sys
import tempfile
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
    for path in sorted(SRC.glob("*.py")) + sorted(PLUGIN.glob("*.py")):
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

def emit(value):
    print(json.dumps(value))

if args[:2] == ["workspace", "create"]:
    emit({"result": {"workspace": {"workspace_id": "w1"},
                     "tab": {"tab_id": "t1"},
                     "root_pane": {"pane_id": "w1:p1"}}})
elif args[:2] == ["pane", "split"]:
    emit({"result": {"pane": {"pane_id": "w1:p2"}}})
elif args[:2] == ["agent", "start"]:
    emit({"result": {"agent": {"name": args[2] if len(args) > 2 else "agent"}}})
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
- Categoria: Arquitetura
- Prioridade: P1

### 198. Tarefa bloqueada
- Categoria: Arquitetura
- Depende de: 197
"""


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
                                   "FAKE_HERDR_LOG")}
        self.env.update(HOME=str(self.home), NO_COLOR="1", HERDR_BIN_PATH=str(self.fake),
                        FAKE_HERDR_LOG=str(self.log), AT_WS_CONFIG=str(self.config),
                        WS_STATE=str(self.state), AT_HARNESS_DIR=str(self.root / "no-harness"))
        self._old_bin = os.environ.get("HERDR_BIN_PATH")
        self._old_log = os.environ.get("FAKE_HERDR_LOG")
        os.environ["HERDR_BIN_PATH"] = str(self.fake)
        os.environ["FAKE_HERDR_LOG"] = str(self.log)

        def restore():
            for name, value in (("HERDR_BIN_PATH", self._old_bin),
                                ("FAKE_HERDR_LOG", self._old_log)):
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

    def test_split_pane_passes_direction_cwd_and_env(self):
        pane = herdr.split_pane("w1:p1", "right", cwd=self.repo,
                                env={"OPENCODE_CONFIG": "/tmp/config.json"})
        self.assertEqual(pane, "w1:p2")
        self.assertEqual(self.entries()[-1],
                         ["pane", "split", "w1:p1", "--direction", "right",
                          "--cwd", str(self.repo), "--env", "OPENCODE_CONFIG=/tmp/config.json"])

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
        self.assertEqual(result, {"tasks": 1, "next": "197"})

    def test_report_tasks_writes_the_count_and_next_tokens(self):
        herdr.report_tasks("w1", [{"id": 197}, {"id": 198}], 197)
        entry = self.entries()[-1]
        self.assertEqual(entry[:5], ["workspace", "report-metadata", "w1", "--source",
                                     "redemoinho.tasks"])
        self.assertEqual(entry[5:], ["--token", "tasks=2", "--token", "next=197"])

    def test_report_tasks_publishes_only_the_two_backlog_tokens(self):
        herdr.report_tasks("w1", [{"id": 197}], None)
        entry = self.entries()[-1]
        tokens = [entry[index + 1] for index, item in enumerate(entry) if item == "--token"]
        self.assertEqual(tokens, ["tasks=1", "next="])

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

    def test_worktree_remove_uses_force_only_when_asked(self):
        self.assertEqual(herdr.worktree_remove("w9"), {"path": "/checkouts/feature",
                                                       "forced": False})
        self.assertEqual(self.entries()[-1], ["worktree", "remove", "--workspace", "w9"])
        self.assertEqual(herdr.worktree_remove("w9", force=True), {"path": "/checkouts/feature",
                                                                   "forced": True})
        self.assertEqual(self.entries()[-1],
                         ["worktree", "remove", "--workspace", "w9", "--force"])
        self.assertNotIn("--trust-repository", self.entries()[-1])

    # CLI -------------------------------------------------------------------------------------
    def test_open_without_herdr_exits_one_with_the_install_hint(self):
        env = {key: value for key, value in self.env.items()
               if key not in ("HERDR_BIN_PATH", "FAKE_HERDR_LOG")}
        env["PATH"] = str(self.root / "empty-bin")
        result = self.run_cli("open", str(self.repo), env=env)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("herdr.dev", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_open_runs_workspace_pane_agent_and_token_in_order(self):
        result = self.run_cli("open", str(self.repo), "--agent", "claude", "--label", "demo")
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        create = next(entry for entry in entries if entry[:2] == ["workspace", "create"])
        split = next(entry for entry in entries if entry[:2] == ["pane", "split"])
        agent = next(entry for entry in entries if entry[:2] == ["agent", "start"])
        report = next(entry for entry in entries
                      if entry[:2] == ["workspace", "report-metadata"])
        self.assertEqual(create, ["workspace", "create", "--cwd", str(self.repo),
                                  "--label", "demo", "--focus"])
        self.assertEqual(split[:5], ["pane", "split", "w1:p1", "--direction", "right"])
        self.assertIn("--cwd", split)
        self.assertEqual(agent[:7], ["agent", "start", "claude", "--kind", "claude",
                                     "--pane", "w1:p2"])
        self.assertEqual(agent[7], "--")
        self.assertIn("--settings", agent)
        self.assertEqual(report[5:], ["--token", "tasks=2", "--token", "next=197"])
        self.assertFalse([entry for entry in entries if entry[:2] == ["pane", "report-metadata"]],
                         "Herdr already renders agent/title/state; no pane tokens without a consumer")
        self.assertIn("demo", result.stdout)

    def test_tasks_without_herdr_still_lists_the_backlog(self):
        env = {key: value for key, value in self.env.items()
               if key not in ("HERDR_BIN_PATH", "FAKE_HERDR_LOG")}
        env.update(PATH=str(self.root / "empty-bin"), HERDR_WORKSPACE_ID="w1")
        result = self.run_cli("tasks", env=env, cwd=self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Primeira tarefa", result.stdout)
        self.assertFalse(self.log.exists())

    def test_open_opencode_sets_the_generated_config_on_the_pane(self):
        result = self.run_cli("open", str(self.repo), "--agent", "opencode")
        self.assertEqual(result.returncode, 0, result.stderr)
        split = next(entry for entry in self.entries() if entry[:2] == ["pane", "split"])
        text = " ".join(split)
        self.assertIn("OPENCODE_CONFIG=", text)
        agent = next(entry for entry in self.entries() if entry[:2] == ["agent", "start"])
        self.assertIn("--standalone", agent)

    def test_open_accepts_a_worktree_checkout(self):
        checkout = self.root / "worktrees" / "feature"
        checkout.mkdir(parents=True)
        result = self.run_cli("open", str(checkout), "--agent", "claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        create = next(entry for entry in self.entries() if entry[:2] == ["workspace", "create"])
        self.assertEqual(create[:4], ["workspace", "create", "--cwd", str(checkout)])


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
