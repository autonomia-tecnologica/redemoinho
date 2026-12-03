"""Template padrão de pendência (docs/harness/pendencia.py): saída, log puro e NO_COLOR."""

import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SRC = Path(__file__).resolve().parents[3] / "docs" / "harness" / "pendencia.py"


def load():
    spec = importlib.util.spec_from_file_location("pendencia", SRC)
    mod = importlib.util.module_from_spec(spec)
    import sys
    sys.modules["pendencia"] = mod
    spec.loader.exec_module(mod)
    return mod


class PendingTemplate(unittest.TestCase):
    def setUp(self):
        self.mod = load()
        self.tmp = tempfile.TemporaryDirectory()
        self.mod.LOG = Path(self.tmp.name) / "p.log"
        self.mod.DECISOES = Path(self.tmp.name) / "p.dec"
        self.p = self.mod.Pending("Titulo", "sess-1")
        self.p.task("boa", "ok", ["true"])
        self.p.task("ruim", "falha", ["false"], admin=True)
        self.p.task("depois", "nao roda", ["true"])

    def tearDown(self):
        self.tmp.cleanup()

    def run_all_output(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = self.p.run_all()
        return code, buf.getvalue()

    def test_list_shows_command_and_admin(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.p.show_list()
        out = buf.getvalue()
        self.assertIn("PENDÊNCIA", out)
        self.assertIn("[admin]", out)
        self.assertIn("$ false", out)

    def test_run_all_stops_on_failure_and_logs_plain(self):
        code, out = self.run_all_output()
        self.assertEqual(code, 1)
        self.assertIn("✔", out)
        self.assertIn("✘", out)
        self.assertIn("(não rodou)", out)
        log = self.mod.LOG.read_text().splitlines()
        self.assertEqual(len(log), 2)
        self.assertTrue(log[0].endswith("sess-1 boa ok exit=0"))
        self.assertTrue(log[1].endswith("sess-1 ruim falhou exit=1"))
        self.assertNotIn("\033", self.mod.LOG.read_text())

    def test_no_color_outside_tty(self):
        _, out = self.run_all_output()
        self.assertNotIn("\033", out)

    def test_old_scripts_still_work(self):
        # The pre-extension API: positional options, no summary, no risk.
        self.p.decision("modo", "Aplicar agora?", ["agora", "depois"])
        state = self.p.state()
        self.assertEqual(state["decisions"][0]["risk"], "normal")
        self.assertIsNone(state["decisions"][0]["recommended"])
        self.assertEqual(state["summary"], "")

    def test_unknown_target(self):
        with self.assertRaises(SystemExit) as cm:
            self.p.main(["nada"])
        self.assertEqual(cm.exception.code, 2)


class ExtendedApi(unittest.TestCase):
    def setUp(self):
        self.mod = load()
        self.tmp = tempfile.TemporaryDirectory()
        self.mod.LOG = Path(self.tmp.name) / "p.log"
        self.mod.DECISOES = Path(self.tmp.name) / "p.dec"
        p = self.mod.Pending("Titulo", "sess-2")
        p.summary("Primeiro.")
        p.summary("Segundo.")
        p.done("fiz o arquivo", ref="abc123")
        p.decision("modo", "Agora?", ["agora", "depois"], recommended="agora")
        p.decision("scan", "Scan limpo?", ["revisei", "parar"], recomendada="revisei",
                   risco="seguranca", consequencia="Sem revisar, segredo entra.")
        p.decision("nome", "Que nome?")
        p.task("eco", "diz oi", ["true"])
        p.task("raiz", "precisa admin", ["sudo", "true"], needs="scan=revisei")
        p.task("apagar", "irreversivel", ["false"], manual=True)
        self.p = p

    def tearDown(self):
        self.tmp.cleanup()

    def json_state(self):
        buf = io.StringIO()
        with redirect_stdout(buf), self.assertRaises(SystemExit) as cm:
            self.p.main(["--json"])
        self.assertEqual(cm.exception.code, 0)
        return json.loads(buf.getvalue())

    def quiet(self, fn, *args):
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            return fn(*args), buf.getvalue()

    def test_json_has_every_part_and_runs_nothing(self):
        state = self.json_state()
        self.assertEqual(state["schema"], 1)
        self.assertEqual(state["summary"], "Primeiro.\n\nSegundo.")
        self.assertEqual(state["done"], [{"text": "fiz o arquivo", "ref": "abc123"}])
        scan = next(d for d in state["decisions"] if d["key"] == "scan")
        self.assertEqual((scan["risk"], scan["recommended"]), ("seguranca", "revisei"))
        self.assertEqual(scan["consequence"], "Sem revisar, segredo entra.")
        tasks = {t["name"]: t for t in state["tasks"]}
        self.assertEqual(tasks["raiz"]["command"], "sudo true")
        self.assertTrue(tasks["raiz"]["admin"])          # detected even without admin=True
        self.assertTrue(tasks["raiz"]["blocked"])
        self.assertTrue(tasks["apagar"]["manual"])
        self.assertFalse(self.mod.LOG.exists())          # --json logs and runs nothing
        self.assertFalse(self.mod.DECISOES.exists())

    def test_security_decision_comes_first(self):
        self.assertEqual([d.key for d in self.p.ordered_decisions()], ["scan", "modo", "nome"])
        _, out = self.quiet(self.p.show_list)
        self.assertLess(out.index("[SEGURANÇA]"), out.index("Agora?"))

    def test_record_validates_and_unblocks(self):
        self.assertEqual(self.quiet(self.p.record, "scan", "talvez")[0], 2)
        self.assertEqual(self.quiet(self.p.record, "nada", "x")[0], 2)
        self.assertEqual(self.quiet(self.p.record, "nome", "  livre   texto ")[0], 0)
        with self.assertRaises(SystemExit) as cm:
            self.p.main(["responder", "scan", "revisei"])
        self.assertEqual(cm.exception.code, 0)
        self.assertEqual(self.mod.DECISOES.read_text().splitlines(),
                         ["sess-2 nome=livre texto", "sess-2 scan=revisei"])
        state = self.json_state()
        self.assertEqual({d["key"]: d["answer"] for d in state["decisions"]},
                         {"modo": None, "scan": "revisei", "nome": "livre texto"})
        self.assertFalse(next(t for t in state["tasks"] if t["name"] == "raiz")["blocked"])

    def test_blocked_task_does_not_run(self):
        code, out = self.quiet(self.p.run_task, self.p.tasks[1])
        self.assertEqual(code, 3)
        self.assertIn("espera a decisão", out)
        self.assertIn("bloqueada exit=3", self.mod.LOG.read_text())

    def test_manual_task_is_shown_never_run(self):
        code, out = self.quiet(self.p.run_task, self.p.tasks[2])
        self.assertEqual(code, 0)
        self.assertIn("só mostra", out)
        self.assertFalse(self.mod.LOG.exists())

    def test_result_comes_from_the_log(self):
        self.quiet(self.p.run_task, self.p.tasks[0])
        result = next(t for t in self.json_state()["tasks"] if t["name"] == "eco")["result"]
        self.assertEqual((result["ok"], result["exit"]), (True, 0))

    def test_bad_declarations_are_refused(self):
        with self.assertRaises(ValueError):
            self.p.decision("x", "?", ["a"], risk="alto")
        with self.assertRaises(ValueError):
            self.p.decision("x", "?", ["a"], recommended="b")
        with self.assertRaises(ValueError):
            self.p.task("x", "?", ["true"], needs="sem-igual")


if __name__ == "__main__":
    unittest.main()
