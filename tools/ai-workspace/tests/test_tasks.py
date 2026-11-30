"""Tasks reader, `workspace tasks` fallback and the Herdr popup plugin.

Every a lista de pendencias is a temporary fixture; the real repository backlog is never read.
"""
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

import tasks  # noqa: E402

CLI = SRC / "cli.py"
PLUGIN = ROOT / "herdr-plugin" / "tasks.py"

LONG = ("descrição longa da tarefa P1, com palavras suficientes para passar da largura de um "
        "terminal de oitenta colunas sem cortar o final FIM")
FIXTURE = """Próximo id: 200

## Refinadas

### 197. Tarefa P1
- Descrição: %s
- Categoria: Arquitetura
- Prioridade: P1

### 198. Tarefa P0
- Descrição: primeira tarefa a fazer
- Categoria: Arquitetura
- Prioridade: P0

### 199. Bloqueada
- Descrição: depende da 197
- Categoria: HARNESS.md
- Depende de: 197
""" % LONG

FAKE = r'''#!/usr/bin/env python3
import json
import os
import sys

args = sys.argv[1:]
log = os.environ.get("FAKE_HERDR_LOG")
if log:
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(args) + "\n")
print(json.dumps({"result": {"ok": True}}))
'''


class TasksTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        (self.repo / "a lista de pendencias").write_text(FIXTURE, encoding="utf-8")
        self.env = {key: value for key, value in os.environ.items()
                    if key not in ("HERDR_BIN_PATH", "HERDR_WORKSPACE_ID",
                                   "HERDR_PLUGIN_CONTEXT_JSON", "HERDR_PLUGIN_ROOT",
                                   "FAKE_HERDR_LOG", "AT_WS_CONFIG", "WS_STATE")}
        self.env.update(HOME=str(self.root / "home"), NO_COLOR="1")
        (self.root / "home").mkdir()

    def run_cli(self, *args, env=None, cwd=None):
        return subprocess.run([sys.executable, str(CLI), *args], cwd=str(cwd or self.repo),
                              env=env or self.env, capture_output=True, text=True,
                              check=False, timeout=60)

    # reader ----------------------------------------------------------------------------------
    def test_items_reuses_the_backlog_parser_and_orders_the_summary(self):
        items = tasks.items(self.repo)
        self.assertEqual({item["id"] for item in items}, {197, 198, 199})
        self.assertEqual(tasks.summary(items), {"count": 3, "next": 198})

    def test_render_text_uses_the_dependency_priority_order(self):
        text = tasks.render_text(tasks.items(self.repo))
        self.assertLess(text.index("#198"), text.index("#197"))
        self.assertIn("Tarefa P0", text)
        self.assertIn("primeira tarefa a fazer", text)

    def test_render_text_groups_by_category_with_title_and_description(self):
        text = tasks.render_text(tasks.items(self.repo))
        self.assertIn("Arquitetura\n#198 P0 pronta — Tarefa P0", text)
        self.assertIn("HARNESS.md\n#199", text)
        self.assertIn("depende da 197", text)

    def test_render_text_labels_items_by_area_when_present(self):
        repo = self.root / "area"
        repo.mkdir()
        (repo / "a lista de pendencias").write_text("""Próximo id: 10

## Refinadas

### Tema Linux

#### 1. Na área
- Descrição: item agrupado pela área
- Categoria: Arquitetura
""", encoding="utf-8")
        text = tasks.render_text(tasks.items(repo))
        self.assertIn("Tema Linux\n#1", text)
        self.assertNotIn("Arquitetura", text)
        self.assertIn("item agrupado pela área", text)

    def test_render_text_wraps_the_long_description_without_cutting_it(self):
        text = tasks.render_text(tasks.items(self.repo), width=60)
        self.assertIn("FIM", text)
        self.assertTrue(all(len(line) <= 60 for line in text.splitlines()), text)

    def test_render_json_is_a_json_array_with_category_and_description(self):
        data = json.loads(tasks.render_json(tasks.items(self.repo)))
        self.assertEqual([item["id"] for item in data], [198, 197, 199])
        self.assertEqual(data[0]["category"], "Arquitetura")
        self.assertEqual(data[0]["description"], "primeira tarefa a fazer")

    def test_missing_backlog_raises_a_task_error(self):
        empty = self.root / "empty"
        empty.mkdir()
        with self.assertRaises(tasks.TaskError):
            tasks.items(empty)

    # CLI fallback ----------------------------------------------------------------------------
    def test_tasks_without_herdr_prints_the_list(self):
        result = self.run_cli("tasks")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Tarefa P0", result.stdout)
        self.assertIn("Tarefa P1", result.stdout)

    def test_tasks_in_80_columns_shows_the_whole_description(self):
        result = self.run_cli("tasks", env=dict(self.env, COLUMNS="80"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("FIM", result.stdout)
        self.assertIn("#198 P0 pronta — Tarefa P0", result.stdout)

    def test_tasks_json_and_next_are_machine_readable(self):
        result = self.run_cli("tasks", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual([item["id"] for item in data], [198, 197, 199])
        nxt = self.run_cli("tasks", "--next", "--json")
        self.assertEqual(nxt.returncode, 0, nxt.stderr)
        self.assertEqual(json.loads(nxt.stdout)["id"], 198)

    def test_tasks_missing_backlog_exits_one(self):
        empty = self.root / "empty"
        empty.mkdir()
        result = self.run_cli("tasks", cwd=empty)
        self.assertEqual(result.returncode, 1)
        self.assertIn("a lista de pendencias", result.stderr)

    def test_tasks_reports_the_tokens_when_running_inside_a_workspace(self):
        fake = self.root / "herdr"
        fake.write_text(FAKE, encoding="utf-8")
        fake.chmod(0o755)
        log = self.root / "herdr.log"
        env = dict(self.env, HERDR_BIN_PATH=str(fake), HERDR_WORKSPACE_ID="w1",
                   FAKE_HERDR_LOG=str(log))
        result = self.run_cli("tasks", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        report = next(entry for entry in calls if entry[:2] == ["workspace", "report-metadata"])
        self.assertEqual(report[2], "w1")
        self.assertEqual(report[5:], ["--token", "tasks=3", "--token", "next=198",
                                      "--token", "task=Tarefa P0",
                                      "--token", "desc=primeira tarefa a fazer"])

    def test_backlog_check_rejects_missing_category_and_description(self):
        bad = self.root / "bad"
        bad.mkdir()
        (bad / "a lista de pendencias").write_text("""Próximo id: 3

## Refinadas

### 1. Sem campos

### 2. Completa
- Descrição: ok
- Categoria: Arquitetura
""", encoding="utf-8")
        script = ("import sys; sys.path.insert(0, %r); import cli; "
                  "cli.backlog_path = lambda root=None: %r; "
                  "sys.exit(cli.backlog_command(['check']))" % (str(SRC), str(bad / "a lista de pendencias")))
        result = subprocess.run([sys.executable, "-c", script], cwd=str(self.repo), env=self.env,
                                capture_output=True, text=True, check=False, timeout=60)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("sem categoria", result.stdout)
        self.assertIn("sem descrição", result.stdout)
        self.assertNotIn("Traceback", result.stderr)

    # plugin ----------------------------------------------------------------------------------
    def test_plugin_reads_the_repo_from_the_context_and_runs(self):
        env = dict(self.env, HERDR_PLUGIN_ROOT=str(PLUGIN.parent),
                   HERDR_PLUGIN_CONTEXT_JSON=json.dumps({"workspace_cwd": str(self.repo)}))
        result = subprocess.run([sys.executable, str(PLUGIN)], cwd=str(PLUGIN.parent),
                                env=env, capture_output=True, text=True, check=False,
                                stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Tarefa P0", result.stdout)
        self.assertIn("primeira tarefa a fazer", result.stdout)
        self.assertIn("Arquitetura", result.stdout)
        self.assertNotIn("Traceback", result.stderr)

    def test_plugin_accepts_the_repo_as_the_first_argument(self):
        env = {key: value for key, value in self.env.items()
               if key != "HERDR_PLUGIN_CONTEXT_JSON"}
        result = subprocess.run([sys.executable, str(PLUGIN), str(self.repo)],
                                cwd=str(PLUGIN.parent), env=env, capture_output=True, text=True,
                                check=False, stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Tarefa P1", result.stdout)


if __name__ == "__main__":
    unittest.main()
