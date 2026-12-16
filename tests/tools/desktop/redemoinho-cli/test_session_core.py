"""The session engine (redemoinho_cli/features/backlog/runner.py): the file format, locks, the log and running a task.

Everything runs in a temporary folder that stands in for `backlog/`. The engine is the only owner of
the log and answers formats, so the rules the screen relies on are pinned here.
"""
import copy
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
sys.path.insert(0, str(ROOT))
from redemoinho_cli.features.backlog import runner as core  # noqa: E402

HAVE_SCRIPT = bool(shutil.which("script"))


def spec_of(**over):
    base = {"schema": 2, "title": "Titulo", "session": "sess-1", "tasks": []}
    base.update(over)
    return base


def task(name, argv=("true",), **extra):
    return {"name": name, "argv": list(argv), **extra}


class ParseTest(unittest.TestCase):
    def bad(self, data, fragment):
        with self.assertRaises(core.SpecError) as cm:
            core.parse(data)
        self.assertIn(fragment, str(cm.exception))

    def test_minimal_file_is_valid_and_normalized(self):
        spec = core.parse(spec_of(summary=["Um.", "Dois."], tasks=[task("eco")]))
        self.assertEqual(spec["summary"], "Um.\n\nDois.")
        self.assertEqual(spec["tasks"][0], {
            "kind": "command", "why": "", "name": "eco", "label": "", "description": "", "argv": ["true"], "cwd": None, "admin": False,
            "tolerate_failure": False, "needs": None, "danger": False, "verify": None, "requires": [],
            "done": "", "see": "", "consequence": ""})
        self.assertEqual(spec["decisions"], [])

    def test_a_full_file_is_valid(self):
        spec = core.parse(spec_of(
            summary="Texto.", done=[{"text": "fiz", "ref": "abc"}],
            decisions=[{"key": "scan", "question": "Limpo?", "options": ["sim", "nao"], "recommended": "sim",
                        "risk": "seguranca", "consequence": "Risco.", "after": ["gitleaks"]},
                       {"key": "nome", "question": "Que nome?"}],
            tasks=[task("gitleaks"), task("commit", needs="scan=sim"), task("livre", needs="nome=qualquer")]))
        self.assertEqual(spec["decisions"][0]["after"], ["gitleaks"])
        self.assertEqual(spec["decisions"][1]["options"], [])     # free text: any value satisfies needs

    def test_refusals(self):
        self.bad([], "expected an object")
        self.bad(spec_of(decisoes=[]), "unknown field 'decisoes'")
        self.bad(spec_of(schema=1), "schema must be 3 (or 2")
        self.bad(spec_of(session="a b"), "no spaces")
        self.bad(spec_of(session=""), "session")
        self.bad(spec_of(title=""), "title")
        self.bad(spec_of(summary=3), "summary")
        self.bad(spec_of(done=[{"ref": "x"}]), "done[0].text")
        self.bad(spec_of(done=[{"text": "x", "extra": 1}]), "unknown field 'extra'")
        self.bad(spec_of(tasks=[task("Eco")]), "tasks[0].name")
        self.bad(spec_of(tasks=[task("a"), task("a")]), "tasks[1].name")
        self.bad(spec_of(tasks=[{"name": "a", "argv": "ls -l"}]), "no shell string")
        self.bad(spec_of(tasks=[{"name": "a", "argv": []}]), "argv")
        self.bad(spec_of(tasks=[{"name": "a", "argv": [1]}]), "argv")
        self.bad(spec_of(tasks=[task("a", cwd=3)]), "cwd")
        self.bad(spec_of(tasks=[task("a", admin="yes")]), "admin")
        self.bad(spec_of(tasks=[task("a", needs="semigual")]), "needs")
        self.bad(spec_of(tasks=[task("a", needs="nada=sim")]), "existing decision or review")
        self.bad(spec_of(tasks=[task("a", nome="x")]), "unknown field 'nome'")

    def test_decision_refusals(self):
        ok = {"key": "d", "question": "?", "options": ["a", "b"]}
        self.bad(spec_of(decisions=[dict(ok, risk="alto")]), "risk")
        self.bad(spec_of(decisions=[dict(ok, recommended="c")]), "recommended")
        self.bad(spec_of(decisions=[dict(ok, options="ab")]), "options")
        self.bad(spec_of(decisions=[ok, ok]), "decisions[1].key")
        self.bad(spec_of(decisions=[dict(ok, key="D")]), "decisions[0].key")
        self.bad(spec_of(decisions=[dict(ok, after="gitleaks")]), "after")
        self.bad(spec_of(decisions=[dict(ok, after=["nada"])], tasks=[task("t")]), "unknown task 'nada'")
        self.bad(spec_of(decisions=[dict(ok, after=["t", "t"])], tasks=[task("t")]), "repeated")
        self.bad(spec_of(decisions=[ok], tasks=[task("t", needs="d=c")]), "not an option of d")

    def test_admin_task_gets_the_elevation_unless_root_or_already_there(self):
        with unittest.mock.patch("os.geteuid", return_value=1000):
            self.assertEqual(core.elevated_argv({"argv": ["pacman", "-S", "x"], "admin": True})[1:], ["pacman", "-S", "x"])
            self.assertEqual(len(core.elevated_argv({"argv": ["pacman"], "admin": True})), 2)
            self.assertEqual(core.elevated_argv({"argv": ["pacman"], "admin": False}), ["pacman"])
            already = {"argv": ["sh", "-c", "x && su" + "do y"], "admin": True}
            self.assertEqual(core.elevated_argv(already), already["argv"])
        with unittest.mock.patch("os.geteuid", return_value=0):
            self.assertEqual(core.elevated_argv({"argv": ["pacman"], "admin": True}), ["pacman"])

    def test_redemoinho_never_runs_as_root(self):
        sudo = "su" + "do"
        for argv, admin in ((["redemoinho", "deploy", "desktop"], True),
                            ([sudo, "redemoinho", "session"], False),
                            (["sh", "-c", "cd x && redemoinho deploy nas"], True)):
            with self.subTest(argv=argv), self.assertRaises(core.SpecError) as cm:
                core.parse(spec_of(tasks=[task("a", argv=argv, admin=admin)]))
            self.assertIn("never runs as root", str(cm.exception))
        self.assertFalse(core.runs_redemoinho(["git", "-C", "/home/u/Repos/redemoinho", "status"]))
        core.parse(spec_of(tasks=[task("a", argv=["redemoinho", "deploy", "desktop"])]))
        core.parse(spec_of(tasks=[task("a", argv=["pacman", "-Syu"], admin=True)]))

    def test_admin_is_detected_without_the_mark(self):
        self.assertTrue(core.is_admin({"argv": ["sudo", "true"], "admin": False}))
        self.assertTrue(core.is_admin({"argv": ["sh", "-c", "x && doas y"], "admin": False}))
        self.assertTrue(core.is_admin({"argv": ["true"], "admin": True}))
        self.assertFalse(core.is_admin({"argv": ["echo", "sudoku"], "admin": False}))


class Folder(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.log, self.answers = self.dir / "sessoes.log", self.dir / "decisoes"

    def quiet(self, fn, *args, **kw):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return fn(*args, **kw)

    def line(self, ts, name, ok=True, session="sess-3"):
        with self.log.open("a", encoding="utf-8") as fh:
            fh.write(f"{ts} {'info' if ok else 'error'} {session} {name} {'ok' if ok else 'falhou'} "
                     f"exit={0 if ok else 1}\n")

    def answer(self, key, value, ts=None, session="sess-3"):
        with self.answers.open("a", encoding="utf-8") as fh:
            fh.write(f"{session} {key}={value}" + (f"\t{ts}" if ts else "") + "\n")


class AfterGate(Folder):
    """decision after=...: locked until the tasks have an ok result; a stale answer does not count."""

    def setUp(self):
        super().setUp()
        self.spec = core.parse(spec_of(
            session="sess-3",
            decisions=[{"key": "revisao", "question": "Revisou?", "options": ["revisei, está limpo", "parar"],
                        "recommended": "revisei, está limpo", "risk": "seguranca", "after": ["gitleaks", "pii"]},
                       {"key": "nome", "question": "Que nome?"}],
            tasks=[task("gitleaks", tolerate_failure=True), task("pii", tolerate_failure=True),
                   task("commit", needs="revisao=revisei, está limpo")]))

    def st(self):
        return core.state(self.spec, self.dir)

    def dec(self, key):
        return next(d for d in self.st()["decisions"] if d["key"] == key)

    def tk(self, name):
        return next(t for t in self.st()["tasks"] if t["name"] == name)

    def test_locked_until_every_task_has_ok_result(self):
        d = self.dec("revisao")
        self.assertEqual((d["locked"], d["waiting"]), (True, ["gitleaks", "pii"]))
        self.line("2000-01-01T00:00:00Z", "gitleaks")
        self.assertEqual(self.dec("revisao")["waiting"], ["pii"])
        self.assertFalse(core.record(self.spec, self.dir, "revisao", "revisei, está limpo"))
        self.assertFalse(self.answers.exists())             # refused: nothing written
        self.line("2000-01-01T00:00:01Z", "pii")
        self.assertFalse(self.dec("revisao")["locked"])

    def test_failed_rerun_locks_again(self):
        self.line("2000-01-01T00:00:00Z", "gitleaks")
        self.line("2000-01-01T00:00:01Z", "pii")
        self.line("2000-01-01T00:00:02Z", "gitleaks", ok=False)
        self.assertEqual(self.dec("revisao")["waiting"], ["gitleaks"])

    def test_answer_is_written_with_timestamp_and_unblocks(self):
        self.line("2000-01-01T00:00:00Z", "gitleaks")
        self.line("2000-01-01T00:00:01Z", "pii")
        self.assertTrue(core.record(self.spec, self.dir, "revisao", "revisei, está limpo"))
        text = self.answers.read_text(encoding="utf-8").splitlines()[0]
        self.assertRegex(text, r"^sess-3 revisao=revisei, está limpo\t\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(self.dec("revisao")["answer"], "revisei, está limpo")
        self.assertFalse(self.tk("commit")["blocked"])

    def test_answer_without_timestamp_does_not_count(self):
        self.line("2000-01-01T00:00:00Z", "gitleaks")
        self.line("2000-01-01T00:00:01Z", "pii")
        self.answer("revisao", "revisei, está limpo")                 # old line, no tab
        self.assertIsNone(self.dec("revisao")["answer"])
        self.assertTrue(self.tk("commit")["blocked"])
        self.answer("revisao", "revisei, está limpo", "2000-01-01T00:00:02Z")
        self.assertEqual(self.dec("revisao")["answer"], "revisei, está limpo")
        self.assertFalse(self.tk("commit")["blocked"])

    def test_answer_older_than_last_ok_does_not_count(self):
        self.line("2000-01-01T00:00:05Z", "gitleaks")
        self.line("2000-01-01T00:00:07Z", "pii")
        self.answer("revisao", "revisei, está limpo", "2000-01-01T00:00:06Z")
        self.assertIsNone(self.dec("revisao")["answer"])
        self.answer("revisao", "revisei, está limpo", "2000-01-01T00:00:08Z")
        self.assertEqual(self.dec("revisao")["answer"], "revisei, está limpo")

    def test_rerun_invalidates_previous_answer(self):
        self.line("2000-01-01T00:00:00Z", "gitleaks")
        self.line("2000-01-01T00:00:01Z", "pii")
        self.answer("revisao", "revisei, está limpo", "2000-01-01T00:00:10Z")
        self.assertEqual(self.dec("revisao")["answer"], "revisei, está limpo")
        self.line("2000-01-01T00:01:00Z", "gitleaks", ok=False)
        self.assertTrue(self.dec("revisao")["locked"])
        self.assertIsNone(self.dec("revisao")["answer"])
        self.line("2000-01-01T00:02:00Z", "gitleaks")                 # ok again, but after the old answer
        self.assertFalse(self.dec("revisao")["locked"])
        self.assertIsNone(self.dec("revisao")["answer"])

    def test_only_this_session_counts(self):
        self.line("2000-01-01T00:00:00Z", "gitleaks", session="other")
        self.answer("nome", "intruso", "2000-01-01T00:00:00Z", session="other")
        self.assertEqual(self.dec("revisao")["waiting"], ["gitleaks", "pii"])
        self.assertIsNone(self.dec("nome")["answer"])

    def test_plain_decision_is_never_locked_and_normalizes_the_answer(self):
        self.assertFalse(self.dec("nome")["locked"])
        self.assertTrue(core.record(self.spec, self.dir, "nome", "  livre   texto "))
        self.assertEqual(self.dec("nome")["answer"], "livre texto")

    def test_record_validates(self):
        self.assertFalse(core.record(self.spec, self.dir, "nada", "x"))
        self.assertFalse(core.record(self.spec, self.dir, "nome", "   "))
        self.line("2000-01-01T00:00:00Z", "gitleaks")
        self.line("2000-01-01T00:00:01Z", "pii")
        self.assertFalse(core.record(self.spec, self.dir, "revisao", "x" * (core.OPEN_ANSWER_MAX + 1)))
        self.assertFalse(self.answers.exists())
        self.assertTrue(core.record(self.spec, self.dir, "revisao", "talvez"))      # an open answer, see OpenAnswer
        self.assertTrue(self.answers.read_text(encoding="utf-8").endswith("\taberta\n"))

    def test_open_answer_is_marked_and_listed_by_its_own_flag(self):
        spec = {"session": "sess-3", "tasks": [], "decisions": [
            {"key": "cor", "options": ["azul", "verde"], "after": [], "bad": []}]}
        self.assertTrue(core.record(spec, self.dir, "cor", "amarelo queimado"))
        self.assertTrue(core.record(spec, self.dir, "cor", "verde"))
        lines = self.answers.read_text(encoding="utf-8").splitlines()
        self.assertRegex(lines[0], r"^sess-3 cor=amarelo queimado\t\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\taberta$")
        self.assertRegex(lines[1], r"^sess-3 cor=verde\t\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        given, opened = core._settle(spec, self.dir)
        self.assertEqual((given, opened), ({"cor": "verde"}, set()))       # the last line wins, an option
        self.assertTrue(core.record(spec, self.dir, "cor", "amarelo queimado"))
        self.assertEqual(core._settle(spec, self.dir), ({"cor": "amarelo queimado"}, {"cor"}))
        self.assertFalse(core.record(spec, self.dir, "cor", "   "))
        self.assertFalse(core.record(spec, self.dir, "cor", "x" * (core.OPEN_ANSWER_MAX + 1)))
        self.assertGreater(core.last_activity(self.dir, "sess-3", self.dir / "none.json"), 0)   # stamp read

    def test_files_are_born_private(self):
        core.record(self.spec, self.dir, "nome", "x")
        core.log(self.dir, "sess-3", "info", "eco", "ok", 0)
        for path in (self.log, self.answers):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_state_shape(self):
        state = self.st()
        self.assertEqual((state["log"], state["decisions_file"]), (str(self.log), str(self.answers)))
        dec = self.dec("revisao")
        self.assertEqual(dec["waiting_labels"], ["gitleaks", "pii"])     # no label: the id
        commit = self.tk("commit")
        self.assertEqual((commit["command"], commit["label"], commit["result"]), ("true", "commit", None))
        self.assertTrue(commit["blocked"])


class RunTest(Folder):
    def setUp(self):
        super().setUp()
        broken = ("printf '\\033[31mvermelho\\033[0m\\n'; echo linha-2; "
                  "printf 'barra 10%%\\rbarra 100%%\\n'; echo erro-final >&2; exit 2")
        self.spec = core.parse(spec_of(
            session="sess-4",
            decisions=[{"key": "ok", "question": "Pode?", "options": ["sim", "nao"]}],
            tasks=[task("quebra", ("sh", "-c", broken)),
                   task("passa", ("sh", "-c", "echo barulho-de-sucesso"), label="Passa direto"),
                   task("sem_pasta", ("true",), cwd=str(self.dir / "nao-existe")),
                   task("trava", ("true",), needs="ok=sim"),
                   task("apaga", ("false",), danger=True),
                   task("sem_programa", ("programa-que-nao-existe-xyz",))]))
        self.out = self.dir / "saida-sess-4-quebra.txt"

    def run_task(self, name, **kw):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
            result = core.run(self.spec, self.dir, name, **kw)
        if result.typescript:
            os.unlink(result.typescript)
        return result, out.getvalue()

    @unittest.skipUnless(HAVE_SCRIPT, "needs script(1)")
    def test_failure_keeps_the_whole_output_in_a_private_file(self):
        result, _ = self.run_task("quebra")
        self.assertEqual(result.code, 2)
        line = self.log.read_text().splitlines()[0]
        self.assertTrue(line.endswith("sess-4 quebra falhou saida=saida-sess-4-quebra.txt exit=2"))
        text = self.out.read_text()
        self.assertEqual(text.splitlines(), ["vermelho", "linha-2", "barra 100%", "erro-final"])
        self.assertEqual(oct(self.out.stat().st_mode & 0o777), "0o600")
        self.assertNotIn("Script started", text)
        self.assertNotIn("\x1b", text)
        self.assertEqual(list(self.dir.glob(".saida-*")), [])      # no temporary file is left

    @unittest.skipUnless(HAVE_SCRIPT, "needs script(1)")
    def test_success_saves_the_whole_output_in_a_private_file(self):
        self.assertEqual(self.run_task("passa")[0].code, 0)
        saved = self.dir / "saida-sess-4-passa.txt"
        self.assertEqual(saved.read_text(), "barulho-de-sucesso\n")
        self.assertEqual(oct(saved.stat().st_mode & 0o777), "0o600")
        self.assertTrue(self.log.read_text().splitlines()[-1].endswith(
            "sess-4 passa ok saida=saida-sess-4-passa.txt exit=0"))

    @unittest.skipUnless(HAVE_SCRIPT, "needs script(1)")
    def test_a_second_run_replaces_the_saved_output(self):
        self.spec["tasks"][0]["argv"] = ["sh", "-c", "echo primeira"]
        self.assertEqual(self.run_task("quebra")[0].code, 0)
        self.assertEqual(self.out.read_text(), "primeira\n")
        self.spec["tasks"][0]["argv"] = ["sh", "-c", "echo segunda"]
        self.assertEqual(self.run_task("quebra")[0].code, 0)
        self.assertEqual(self.out.read_text(), "segunda\n")        # the old run does not stay behind

    @unittest.skipUnless(HAVE_SCRIPT, "needs script(1)")
    def test_a_missing_program_is_a_saved_failure_with_its_exit_code(self):
        result, _ = self.run_task("sem_programa")
        self.assertEqual(result.code, 127)
        self.assertIn("saida=saida-sess-4-sem_programa.txt exit=127", self.log.read_text())

    def test_missing_folder_is_saved_as_the_failure(self):
        result, _ = self.run_task("sem_pasta")
        self.assertEqual(result.code, 127)
        self.assertIn("saida=saida-sess-4-sem_pasta.txt exit=127", self.log.read_text())
        self.assertIn("nao-existe", (self.dir / "saida-sess-4-sem_pasta.txt").read_text())

    def test_without_script_the_task_runs_plain_and_a_failure_has_no_saved_output(self):
        seen = []
        with mock.patch.object(shutil, "which", return_value=None):
            result, _ = self.run_task("quebra", caller=lambda argv, **kw: seen.append((argv, kw)) or 5)
        self.assertEqual((result.code, result.typescript), (5, ""))
        self.assertEqual(seen[0][0][:2], ["sh", "-c"])            # the task's own argv, no script(1)
        self.assertTrue(self.log.read_text().splitlines()[0].endswith("sess-4 quebra falhou exit=5"))
        self.assertFalse(self.out.exists())

    def test_oserror_from_the_caller_is_exit_127_and_saved(self):
        def broken(argv, **kw):
            raise FileNotFoundError("sem esse programa")
        with mock.patch.object(shutil, "which", return_value=None):
            result, _ = self.run_task("quebra", caller=broken)
        self.assertEqual(result.code, 127)
        self.assertIn("sem esse programa", self.out.read_text())

    def test_blocked_task_does_not_run(self):
        calls = []
        result, out = self.run_task("trava", caller=lambda *a, **k: calls.append(a) or 0)
        self.assertEqual((result.code, calls), (3, []))
        self.assertIn("waits for ok=sim", out)
        self.assertIn("trava bloqueada exit=3", self.log.read_text())
        core.record(self.spec, self.dir, "ok", "sim")
        self.assertEqual(self.run_task("trava")[0].code, 0)

    def test_danger_task_needs_the_confirmation_and_logs_nothing_without_it(self):
        calls = []
        result, out = self.run_task("apaga", caller=lambda *a, **k: calls.append(a) or 0)
        self.assertEqual((result.code, calls), (4, []))
        self.assertFalse(self.log.exists())                        # nothing ran, nothing logged
        self.assertIn("nothing ran", out)
        result, _ = self.run_task("apaga", confirmed=True)
        self.assertEqual(result.code, 1)                           # `false` ran
        self.assertIn("apaga falhou", self.log.read_text())

    def test_a_blocked_danger_task_does_not_get_to_ask(self):
        self.spec["tasks"][4]["needs"] = "ok=sim"
        result, _ = self.run_task("apaga", confirmed=True)
        self.assertEqual(result.code, 3)

    @unittest.skipUnless(HAVE_SCRIPT, "needs script(1)")
    def test_the_screen_text_uses_the_label_and_the_log_keeps_the_id(self):
        result, out = self.run_task("passa")
        self.assertIn("▶ Passa direto", out)
        self.assertIn("✔ Passa direto ok", out)
        self.assertNotIn("\033", out)                              # no color outside a terminal
        self.assertTrue(self.log.read_text().splitlines()[0].endswith(
            "sess-4 passa ok saida=saida-sess-4-passa.txt exit=0"))
        self.assertTrue(core.results(self.dir, "sess-4")["passa"]["ok"])

    @unittest.skipUnless(HAVE_SCRIPT, "needs script(1)")
    def test_the_typescript_is_handed_back_for_the_pager(self):
        with redirect_stdout(io.StringIO()):
            result = core.run(self.spec, self.dir, "passa")
        self.assertTrue(Path(result.typescript).is_file())
        self.assertEqual(oct(Path(result.typescript).stat().st_mode & 0o777), "0o600")
        self.assertIn("barulho-de-sucesso", core.read_typescript(result.typescript))
        os.unlink(result.typescript)


class DiscardTest(Folder):
    def test_discard_removes_every_saved_output_of_the_session(self):
        paths = [core.output_path(self.dir, "sess-3", "eco"),
                 core.output_path(self.dir, "sess-3", "eco", verify=True)]
        for path in paths:
            core.append(path, "saida\n")
        removed = core.discard(self.dir, "sess-3", core.outputs(self.dir, "sess-3"))
        self.assertEqual(set(removed), set(paths))
        self.assertEqual(core.outputs(self.dir, "sess-3"), [])
        self.assertIn("sess-3 - descartada exit=0", self.log.read_text())


class TerminalTextTest(unittest.TestCase):
    def test_header_footer_and_progress_lines(self):
        raw = ("Script started on x\nCounting:   1%\rCounting:  50%\rCounting: 100%, done.\r\n"
               "Writing: done\r\n\nScript done on y\n")
        self.assertEqual(core.terminal_text(raw), "Counting: 100%, done.\nWriting: done")

    def test_colors_are_kept_only_for_the_pager(self):
        raw = "\x1b[31mvermelho\x1b[0m\r\n\x1b[Kremote: pronto\x1b[K\r\n\x1b]0;titulo\x07fim\r\n"
        self.assertEqual(core.terminal_text(raw, color=True), "\x1b[31mvermelho\x1b[0m\nremote: pronto\nfim")
        self.assertEqual(core.terminal_text(raw), "vermelho\nremote: pronto\nfim")

    def test_read_typescript_keeps_a_lone_carriage_return(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ts"
            path.write_bytes(b"a\rb\n")
            self.assertEqual(core.read_typescript(path), "a\rb\n")
            self.assertEqual(core.read_typescript(Path(tmp) / "missing"), "")


if __name__ == "__main__":
    unittest.main()
