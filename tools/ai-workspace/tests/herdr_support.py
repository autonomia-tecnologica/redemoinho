"""Fixture compartilhada dos testes do Herdr: fake, repositório e base de caso.

O fake `herdr` grava argv e responde JSON; nenhum Herdr real é instalado ou
chamado. Aqui ficam o script falso, o backlog temporário, os helpers de AST e
`HerdrCase`, que monta um repositório descartável. Os testes vivem em
`test_herdr.py` (adaptador) e `test_herdr_cli.py` (CLI `open`/`restart`/
`worktree`).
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


class HerdrCase(unittest.TestCase):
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

    def wait_for_entry(self, expected, timeout=3):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if expected in self.entries():
                return True
            time.sleep(0.02)
        return expected in self.entries()
