"""The `verify` field of a task (redemoinho_cli/features/backlog/runner.py): a read-only check after the task exits 0.

A failing check is a failure of the task: the log says so, the output is saved next to the log (0600), and
the decisions that wait for the task stay locked. Everything runs in a temporary folder.
"""
import io
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"))
from test_session_core import Folder, spec_of, task  # noqa: E402
from session_fixtures import SessionFixture, told, write_spec  # noqa: E402
from redemoinho_cli.features.backlog import model as sessions  # noqa: E402
from redemoinho_cli.features.backlog import runner as core  # noqa: E402


class VerifyParseTest(unittest.TestCase):
    def parse(self, verify):
        return core.parse(spec_of(tasks=[task("eco", verify=verify)]))

    def test_a_read_only_check_is_kept_as_argv(self):
        spec = self.parse(["test", "-f", "/tmp/x"])
        self.assertEqual(spec["tasks"][0]["verify"], ["test", "-f", "/tmp/x"])

    def test_no_verify_is_none(self):
        self.assertIsNone(core.parse(spec_of(tasks=[task("eco")]))["tasks"][0]["verify"])

    def test_refusals(self):
        bad = [
            "test -f x",                                  # a shell string, not a list
            [],                                           # empty
            [""],                                         # no program
            [1],                                          # not text
        ]
        for verify in bad:
            with self.assertRaises(core.SpecError, msg=repr(verify)):
                self.parse(verify)

    def test_elevation_and_the_cli_are_refused_in_verify(self):
        elevation = "su" + "do"
        for verify in ([elevation, "test", "-f", "x"], ["redemoinho", "session", "--check", "x"],
                       ["sh", "-c", f"{elevation} test -f x"]):
            with self.assertRaises(core.SpecError, msg=repr(verify)):
                self.parse(verify)


class VerifyRunTest(Folder):
    def setUp(self):
        super().setUp()
        self.marker = self.dir / "marca.txt"
        self.spec = core.parse(spec_of(session="sess-5", tasks=[
            task("passa", ("true",), verify=["sh", "-c", "pwd > marca.txt"], cwd=str(self.dir)),
            task("reprova", ("true",), verify=["sh", "-c", "echo falta-o-arquivo; exit 3"]),
            task("nao_roda", ("false",), verify=["touch", str(self.dir / "sentinela")]),
        ]))

    def run_task(self, name):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            result = core.run(self.spec, self.dir, name)
        if result.typescript:
            os.unlink(result.typescript)
        return result

    def test_passing_verify_runs_in_the_task_folder_and_logs_verify_ok(self):
        core.append(self.dir / "saida-sess-5-passa-verify.txt", "falha antiga\n")   # old failed check
        result = self.run_task("passa")
        self.assertEqual(result.code, 0)
        self.assertTrue(self.marker.is_file())                    # ran in the same cwd as the task
        self.assertEqual(Path(self.marker.read_text().strip()).resolve(), self.dir.resolve())
        self.assertEqual(self.log.read_text().splitlines()[-1].split(" ")[1:],
                         ["info", "sess-5", "passa", "verify", "ok", "exit=0"])
        self.assertFalse((self.dir / "saida-sess-5-passa-verify.txt").exists())   # old check gone
        self.assertTrue(core.results(self.dir, "sess-5")["passa"]["ok"])

    def test_failing_verify_is_a_failure_with_its_output_saved_private(self):
        result = self.run_task("reprova")
        self.assertEqual(result.code, 3)
        last = self.log.read_text().splitlines()[-1]
        self.assertTrue(last.endswith(
            "sess-5 reprova verify falhou saida=saida-sess-5-reprova-verify.txt exit=3"), last)
        saved = self.dir / "saida-sess-5-reprova-verify.txt"
        self.assertEqual(saved.read_text().strip(), "falta-o-arquivo")
        self.assertEqual(oct(saved.stat().st_mode & 0o777), "0o600")
        command = self.dir / "saida-sess-5-reprova.txt"
        if command.exists():                                  # without script(1) there is no capture at all
            self.assertEqual(command.read_text(), "(the task wrote nothing)\n")   # untouched by the check
        found = core.results(self.dir, "sess-5")["reprova"]
        self.assertFalse(found["ok"])
        self.assertEqual(found["exit"], 3)

    def test_verify_is_not_run_when_the_task_fails(self):
        result = self.run_task("nao_roda")
        self.assertNotEqual(result.code, 0)
        self.assertFalse((self.dir / "sentinela").exists())
        self.assertFalse(core.results(self.dir, "sess-5")["nao_roda"]["ok"])

    def test_a_failing_verify_keeps_the_decision_locked_through_state(self):
        self.run_task("reprova")
        state = core.state(self.spec, self.dir)
        self.assertEqual(state["tasks"][1]["result"]["ok"], False)


class VerifyScreenTest(SessionFixture):
    """--plain and --check show the verify: what passed, what failed and what did not run."""

    def spec(self):
        return core.parse(spec_of(session="demo-1", tasks=[
            task("passa", ("true",), label="Passa", verify=["true"]),
            task("reprova", ("true",), label="Reprova", verify=["false"]),
            task("sem", ("true",), label="Sem checagem")]))

    def test_plain_text_lists_each_task_with_its_verify_result(self):
        spec = self.spec()
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            for name in ("passa", "reprova"):
                core.run(spec, self.dir, name)
        entry = sessions.Entry(self.path, state=core.state(spec, self.dir))
        text = sessions.plain_text([entry])
        self.assertIn("[Comando] Passa: ✔ ok · verify: ok", text)
        self.assertIn("[Comando] Reprova: ✘ falhou (código 1) · verify: falhou", text)
        self.assertIn("[Comando] Sem checagem: · não rodou", text)

    def test_check_names_the_verify_of_each_task(self):
        write_spec(self.path, dict(self.spec_raw(), tasks=[
            told({"name": "passa", "argv": ["true"], "verify": ["test", "-f", "/etc/hostname"]})]))
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = sessions.check(self.path)
        self.assertEqual(code, 0)
        self.assertIn("verify de passa: test -f /etc/hostname", out.getvalue())

    def spec_raw(self):
        return {"schema": 2, "title": "Verify", "session": "demo-1", "tasks": []}


if __name__ == "__main__":
    unittest.main()
