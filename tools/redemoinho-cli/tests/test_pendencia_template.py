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
        self.assertTrue(log[1].endswith("sess-1 ruim falhou saida=saida-sess-1-ruim.txt exit=1"))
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


class PendingDir(unittest.TestCase):
    """Log e decisões ao lado do script (PENDING_DIR), nunca em /tmp, com modo 0600."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(os.environ.pop, "PENDING_DIR", None)

    def test_paths_come_from_pending_dir(self):
        os.environ["PENDING_DIR"] = self.tmp.name
        mod = load()
        self.assertEqual(mod.LOG, Path(self.tmp.name) / "pendencia.log")
        self.assertEqual(mod.DECISOES, Path(self.tmp.name) / "pendencia.decisoes")
        p = mod.Pending("T", "s")
        p.task("eco", "ok", ["true"])
        p.decision("d", "?")
        with redirect_stdout(io.StringIO()):
            p.run_task(p.tasks[0])
        p.record("d", "x")
        for path in (mod.LOG, mod.DECISOES):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_without_pending_dir_main_refuses(self):
        for value in (None, "relativo/pasta"):
            os.environ.pop("PENDING_DIR", None)
            if value:
                os.environ["PENDING_DIR"] = value
            mod = load()
            self.assertNotIn("/tmp", str(mod.LOG))
            with self.assertRaises(SystemExit) as cm, redirect_stderr(io.StringIO()):
                mod.Pending("T", "s").main(["--json"])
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
        self.assertTrue(tasks["apagar"]["danger"])       # manual=True é apelido de danger=True
        self.assertTrue(tasks["apagar"]["manual"])       # e o estado mantém a chave antiga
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
        lines = self.mod.DECISOES.read_text().splitlines()
        self.assertEqual([line.split("\t")[0] for line in lines],
                         ["sess-2 nome=livre texto", "sess-2 scan=revisei"])
        self.assertTrue(all(line.split("\t")[1].endswith("Z") for line in lines))  # timestamp
        state = self.json_state()
        self.assertEqual({d["key"]: d["answer"] for d in state["decisions"]},
                         {"modo": None, "scan": "revisei", "nome": "livre texto"})
        self.assertFalse(next(t for t in state["tasks"] if t["name"] == "raiz")["blocked"])

    def test_blocked_task_does_not_run(self):
        code, out = self.quiet(self.p.run_task, self.p.tasks[1])
        self.assertEqual(code, 3)
        self.assertIn("espera a decisão", out)
        self.assertIn("bloqueada exit=3", self.mod.LOG.read_text())

    def test_danger_task_needs_the_typed_word(self):
        os.environ.pop(self.mod.CONFIRMED_ENV, None)
        for typed in ("", "sim", "Confirmar!"):
            self.mod._read_line = lambda prompt, typed=typed: typed + "\n"
            code, out = self.quiet(self.p.run_task, self.p.tasks[2])
            self.assertEqual(code, 4)
            self.assertIn("PERIGO", out)
            self.assertIn("$ false", out)
            self.assertFalse(self.mod.LOG.exists())          # nada rodou
        self.mod._read_line = lambda prompt: "confirmar\n"
        code, _ = self.quiet(self.p.run_task, self.p.tasks[2])
        self.assertEqual(code, 1)                             # `false` rodou
        self.assertIn("apagar falhou saida=saida-sess-2-apagar.txt exit=1", self.mod.LOG.read_text())

    def test_danger_task_confirmed_by_the_screen_does_not_ask(self):
        self.mod._read_line = lambda prompt: self.fail("não deve perguntar")
        os.environ[self.mod.CONFIRMED_ENV] = "apagar"
        self.addCleanup(os.environ.pop, self.mod.CONFIRMED_ENV, None)
        self.assertEqual(self.quiet(self.p.run_task, self.p.tasks[2])[0], 1)
        os.environ[self.mod.CONFIRMED_ENV] = "outra"         # confirmação de outra tarefa não vale
        self.mod._read_line = lambda prompt: ""
        self.assertEqual(self.quiet(self.p.run_task, self.p.tasks[2])[0], 4)

    def test_danger_task_still_waits_for_needs_and_is_out_of_run_all(self):
        self.p.task("zera", "apaga tudo", ["true"], danger=True, needs="scan=revisei")
        self.mod._read_line = lambda prompt: self.fail("bloqueada não pergunta")
        self.assertEqual(self.quiet(self.p.run_task, self.p.tasks[3])[0], 3)
        self.assertIn("[PERIGO]", self.quiet(self.p.show_list)[1])
        p = self.mod.Pending("T", "sess-2")                  # só tarefas inofensivas
        p.task("eco", "diz oi", ["true"])
        p.task("apagar", "irreversivel", ["true"], danger=True)
        self.quiet(p.run_all)
        self.assertNotIn("apagar", self.mod.LOG.read_text())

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


class FailureOutput(unittest.TestCase):
    """Sucesso grava só `ok`; falha guarda a saída inteira num arquivo 0600 e aponta para ele no log."""

    def setUp(self):
        self.mod = load()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.mod.LOG = self.dir / "p.log"
        self.mod.DECISOES = self.dir / "p.dec"
        self.p = self.mod.Pending("Titulo", "sess-3")
        script = ("printf '\\033[31mvermelho\\033[0m\\n'; echo linha-2; "
                  "printf 'barra 10%%\\rbarra 100%%\\n'; echo erro-final >&2; exit 2")
        self.p.task("quebra", "falha com saída", ["sh", "-c", script])
        self.p.task("passa", "tudo certo", ["sh", "-c", "echo barulho-de-sucesso"])
        self.p.task("sem-pasta", "pasta inexistente", ["true"], cwd=str(self.dir / "nao-existe"))
        self.out = self.dir / "saida-sess-3-quebra.txt"

    def run_quiet(self, name):
        task = next(t for t in self.p.tasks if t.name == name)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return self.p.run_task(task)

    @unittest.skipUnless(__import__("shutil").which("script"), "needs script(1)")
    def test_failure_keeps_the_whole_output_in_a_private_file(self):
        self.assertEqual(self.run_quiet("quebra"), 2)
        line = self.mod.LOG.read_text().splitlines()[0]
        self.assertTrue(line.endswith("sess-3 quebra falhou saida=saida-sess-3-quebra.txt exit=2"))
        text = self.out.read_text()
        self.assertEqual(text.splitlines(), ["vermelho", "linha-2", "barra 100%", "erro-final"])
        self.assertEqual(oct(self.out.stat().st_mode & 0o777), "0o600")
        self.assertNotIn("Script started", text)
        self.assertNotIn("\x1b", text)
        self.assertEqual(list(self.dir.glob(".saida-*")), [])      # nenhum temporário sobra

    @unittest.skipUnless(__import__("shutil").which("script"), "needs script(1)")
    def test_success_logs_only_ok_and_drops_an_old_output(self):
        self.assertEqual(self.run_quiet("passa"), 0)
        self.assertTrue(self.mod.LOG.read_text().splitlines()[0].endswith("sess-3 passa ok exit=0"))
        self.assertEqual(list(self.dir.glob("saida-*")), [])       # sucesso não guarda saída
        self.out.write_text("falha antiga\n")
        self.p.tasks.append(self.mod.Task("quebra", "agora passa", ["true"]))
        self.assertEqual(self.p.run_task(self.p.tasks[-1]), 0)
        self.assertFalse(self.out.exists())                        # a saída velha não engana a sessão

    def test_missing_directory_is_saved_as_the_failure(self):
        self.assertEqual(self.run_quiet("sem-pasta"), 127)
        self.assertIn("saida=saida-sess-3-sem-pasta.txt exit=127", self.mod.LOG.read_text())
        self.assertIn("nao-existe", (self.dir / "saida-sess-3-sem-pasta.txt").read_text())

    def test_results_still_read_the_failed_line(self):
        self.run_quiet("sem-pasta")
        self.assertEqual(self.p.results()["sem-pasta"]["exit"], 127)


class Labels(unittest.TestCase):
    """`label` é o nome da tela; o `name` segue como id do log e do comando."""

    def setUp(self):
        self.mod = load()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.mod.LOG = Path(self.tmp.name) / "p.log"
        self.mod.DECISOES = Path(self.tmp.name) / "p.dec"
        self.p = self.mod.Pending("Titulo", "sess-4")
        self.p.task("cria_nas", "cria o repo", ["true"], label="Cria repositório de extras no NAS")
        self.p.task("sem_nome", "sem label", ["true"])
        self.p.decision("ok", "Pode?", ["sim", "não"], after=["cria_nas"])

    def quiet(self, fn, *args):
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            return fn(*args), buf.getvalue()

    def state(self):
        buf = io.StringIO()
        with redirect_stdout(buf), self.assertRaises(SystemExit):
            self.p.main(["--json"])
        return json.loads(buf.getvalue())

    def test_state_has_label_and_the_id_when_there_is_none(self):
        tasks = {t["name"]: t for t in self.state()["tasks"]}
        self.assertEqual(tasks["cria_nas"]["label"], "Cria repositório de extras no NAS")
        self.assertEqual(tasks["sem_nome"]["label"], "sem_nome")
        self.assertEqual(self.state()["decisions"][0]["waiting_labels"], ["Cria repositório de extras no NAS"])

    def test_screen_text_uses_the_label_and_the_log_keeps_the_id(self):
        _, listing = self.quiet(self.p.show_list)
        self.assertIn("Cria repositório de extras no NAS", listing)
        self.assertIn("[cria_nas]", listing)                      # no terminal o id é o que se digita
        self.assertIn("espera: Cria repositório de extras no NAS", listing)
        _, out = self.quiet(self.p.run_task, self.p.tasks[0])
        self.assertIn("▶ Cria repositório de extras no NAS", out)
        self.assertIn("✔ Cria repositório de extras no NAS ok", out)
        line = self.mod.LOG.read_text().splitlines()[0]
        self.assertTrue(line.endswith("sess-4 cria_nas ok exit=0"))   # id sem espaço: o parser do log
        self.assertEqual(self.p.results()["cria_nas"]["ok"], True)

    def test_run_by_id_still_works(self):
        with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as cm:
            self.p.main(["cria_nas"])
        self.assertEqual(cm.exception.code, 0)


class AfterGate(unittest.TestCase):
    """decision(after=...): trava até as tarefas terem resultado ok; resposta velha não vale."""

    def setUp(self):
        self.mod = load()
        self.tmp = tempfile.TemporaryDirectory()
        self.mod.LOG = Path(self.tmp.name) / "p.log"
        self.mod.DECISOES = Path(self.tmp.name) / "p.dec"
        p = self.mod.Pending("Titulo", "sess-3")
        p.task("gitleaks", "scan", ["true"], tolerate_failure=True)
        p.task("pii", "scan", ["true"], tolerate_failure=True)
        p.task("commit", "grava", ["true"], needs="revisao=revisei, está limpo")
        p.decision("revisao", "Revisou?", ["revisei, está limpo", "parar"],
                   recommended="revisei, está limpo", risk="seguranca", after=["gitleaks", "pii"])
        p.decision("nome", "Que nome?")
        self.p = p

    def tearDown(self):
        self.tmp.cleanup()

    def log(self, ts, task, ok=True):
        with self.mod.LOG.open("a", encoding="utf-8") as fh:
            fh.write(f"{ts} {'info' if ok else 'error'} sess-3 {task} "
                     f"{'ok' if ok else 'falhou'} exit={0 if ok else 1}\n")

    def write_answer(self, key, value, ts=None):
        with self.mod.DECISOES.open("a", encoding="utf-8") as fh:
            fh.write(f"sess-3 {key}={value}" + (f"\t{ts}" if ts else "") + "\n")

    def dec(self, key):
        return next(d for d in self.p.state()["decisions"] if d["key"] == key)

    def task(self, name):
        return next(t for t in self.p.state()["tasks"] if t["name"] == name)

    def quiet(self, fn, *args):
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(io.StringIO()):
            return fn(*args), buf.getvalue()

    def test_locked_until_every_task_has_ok_result(self):
        d = self.dec("revisao")
        self.assertEqual((d["locked"], d["waiting"]), (True, ["gitleaks", "pii"]))
        self.log("2000-01-01T00:00:00Z", "gitleaks")
        self.assertEqual(self.dec("revisao")["waiting"], ["pii"])
        self.assertEqual(self.quiet(self.p.record, "revisao", "revisei, está limpo")[0], 2)
        self.assertFalse(self.mod.DECISOES.exists())     # responder recusa: nada gravado
        self.log("2000-01-01T00:00:01Z", "pii")
        self.assertFalse(self.dec("revisao")["locked"])

    def test_failed_rerun_locks_again(self):
        self.log("2000-01-01T00:00:00Z", "gitleaks")
        self.log("2000-01-01T00:00:01Z", "pii")
        self.log("2000-01-01T00:00:02Z", "gitleaks", ok=False)
        self.assertEqual(self.dec("revisao")["waiting"], ["gitleaks"])

    def test_answer_is_written_with_timestamp_and_unblocks(self):
        self.log("2000-01-01T00:00:00Z", "gitleaks")
        self.log("2000-01-01T00:00:01Z", "pii")
        self.assertEqual(self.quiet(self.p.record, "revisao", "revisei, está limpo")[0], 0)
        line = self.mod.DECISOES.read_text(encoding="utf-8").splitlines()[0]
        self.assertRegex(line, r"^sess-3 revisao=revisei, está limpo\t\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(self.dec("revisao")["answer"], "revisei, está limpo")
        self.assertEqual(self.task("commit")["blocked"], False)

    def test_answer_without_timestamp_does_not_count(self):
        self.log("2000-01-01T00:00:00Z", "gitleaks")
        self.log("2000-01-01T00:00:01Z", "pii")
        self.write_answer("revisao", "revisei, está limpo")              # linha antiga, sem tab
        self.assertIsNone(self.dec("revisao")["answer"])
        self.assertTrue(self.task("commit")["blocked"])                 # needs continua travado
        self.write_answer("revisao", "revisei, está limpo", "2000-01-01T00:00:02Z")
        self.assertEqual(self.dec("revisao")["answer"], "revisei, está limpo")
        self.assertFalse(self.task("commit")["blocked"])

    def test_answer_older_than_last_ok_does_not_count(self):
        self.log("2000-01-01T00:00:05Z", "gitleaks")
        self.log("2000-01-01T00:00:07Z", "pii")
        self.write_answer("revisao", "revisei, está limpo", "2000-01-01T00:00:06Z")
        self.assertIsNone(self.dec("revisao")["answer"])
        self.write_answer("revisao", "revisei, está limpo", "2000-01-01T00:00:08Z")
        self.assertEqual(self.dec("revisao")["answer"], "revisei, está limpo")

    def test_rerun_invalidates_previous_answer(self):
        self.log("2000-01-01T00:00:00Z", "gitleaks")
        self.log("2000-01-01T00:00:01Z", "pii")
        self.write_answer("revisao", "revisei, está limpo", "2000-01-01T00:00:10Z")
        self.assertEqual(self.dec("revisao")["answer"], "revisei, está limpo")
        self.log("2000-01-01T00:01:00Z", "gitleaks", ok=False)
        self.assertTrue(self.dec("revisao")["locked"])
        self.assertIsNone(self.dec("revisao")["answer"])
        self.log("2000-01-01T00:02:00Z", "gitleaks")                    # ok de novo, mas depois
        self.assertFalse(self.dec("revisao")["locked"])
        self.assertIsNone(self.dec("revisao")["answer"])                # da resposta antiga

    def test_screen_text_says_waiting(self):
        _, out = self.quiet(self.p.show_list)
        self.assertIn("espera: gitleaks, pii", out)

    def test_plain_decision_is_never_locked(self):
        self.assertFalse(self.dec("nome")["locked"])
        self.assertEqual(self.quiet(self.p.record, "nome", "livre")[0], 0)
        self.assertEqual(self.dec("nome")["answer"], "livre")

    def test_bad_after_is_refused(self):
        with self.assertRaises(ValueError):
            self.p.decision("x", "?", after="gitleaks")
        with self.assertRaises(ValueError):
            self.p.decision("x", "?", after=["pii", "pii"])

    def test_unknown_after_stops_the_script(self):
        for bad, code in ((["nada"], 2), (["gitleaks"], 0)):     # perigo roda e loga: vale
            p = self.mod.Pending("T", "sess-3")
            p.task("gitleaks", "scan", ["true"], danger=True)
            p.decision("x", "?", after=bad)
            with self.assertRaises(SystemExit) as cm, redirect_stderr(io.StringIO()), \
                    redirect_stdout(io.StringIO()):
                p.main(["--json"])
            self.assertEqual(cm.exception.code, code)


if __name__ == "__main__":
    unittest.main()
