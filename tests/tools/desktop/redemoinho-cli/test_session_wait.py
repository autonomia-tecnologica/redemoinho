"""`redemoinho backlog --wait` (redemoinho_cli/features/backlog/wait.py): one line and one exit code per first event.

The clock and the sleep are injected: a fake sleep writes the log, the answers or the file, so each
scenario is a fixed sequence and nothing waits for real seconds. Files live in the temporary `backlog/`.
"""
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_fixtures import SessionFixture, write_spec  # noqa: E402
from redemoinho_cli.features.backlog import wait as session_wait  # noqa: E402

ONE_TASK = {
    "schema": 2, "title": "Espera", "session": "demo-1",
    "tasks": [{"name": "eco", "description": "diz oi", "argv": ["true"]}],
}
ONE_DECISION = {
    "schema": 2, "title": "Espera", "session": "demo-1",
    "decisions": [{"key": "modo", "question": "Agora?", "options": ["agora", "depois"], "recommended": "agora"}],
    "tasks": [{"name": "eco", "description": "diz oi", "argv": ["true"]}],
}


class FakeTime:
    """A clock that moves only when the wait sleeps; `on_sleep` runs once per poll, before the time moves."""

    def __init__(self, on_sleep=None):
        self.now, self.on_sleep, self.polls = 0.0, on_sleep, 0

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.polls += 1
        if self.on_sleep:
            self.on_sleep(self.polls)
        self.now += seconds


class WaitTest(SessionFixture):
    def setUp(self):
        super().setUp()
        self.lines = []

    def run_wait(self, timer=None, timeout=None):
        timer = timer or FakeTime()
        code = session_wait.wait(self.path, timeout=timeout, out=self.lines.append,
                                 sleep=timer.sleep, clock=timer.clock)
        return code, timer

    def log_line(self, text):
        with self.log.open("a", encoding="utf-8") as fh:
            fh.write(text + "\n")

    def test_already_closed_reports_at_once_with_zero(self):
        write_spec(self.path, ONE_TASK)
        self.log_line("2000-01-01T00:00:00Z info demo-1 eco ok exit=0")
        code, timer = self.run_wait()
        self.assertEqual(code, 0)
        self.assertEqual(timer.polls, 0)
        self.assertEqual(self.lines, ["demo-1: tudo certo, decisões respondidas e tarefas ok."])

    def test_failure_already_there_is_known_and_not_reported(self):
        write_spec(self.path, ONE_TASK)
        self.log_line("2000-01-01T00:00:00Z error demo-1 eco falhou saida=saida-demo-1-eco.txt exit=3")
        code, timer = self.run_wait(timeout=3)
        self.assertEqual(code, 30)

    def test_same_task_failing_again_is_a_new_event(self):
        write_spec(self.path, ONE_TASK)
        self.log_line("2000-01-01T00:00:00Z error demo-1 eco falhou saida=saida-demo-1-eco.txt exit=3")

        def again(poll):
            if poll == 2:
                self.log_line("2000-01-01T00:00:09Z error demo-1 eco falhou saida=saida-demo-1-eco.txt exit=3")
        code, timer = self.run_wait(FakeTime(again))
        self.assertEqual(code, 20)
        self.assertIn("saida=saida-demo-1-eco.txt", self.lines[0])
        self.assertIn("exit=3", self.lines[0])

    def test_answer_during_the_wait_reports_key_and_value_with_ten(self):
        write_spec(self.path, ONE_DECISION)

        def answer(poll):
            if poll == 2:
                with self.answers.open("a", encoding="utf-8") as fh:
                    fh.write("demo-1 modo=agora\t2000-01-01T00:00:05Z\n")
        code, timer = self.run_wait(FakeTime(answer))
        self.assertEqual(code, 10)
        self.assertEqual(timer.polls, 2)
        self.assertEqual(self.lines, ["demo-1: decisão respondida: modo=agora"])

    def test_open_answer_during_the_wait_is_reported_as_open(self):
        write_spec(self.path, ONE_DECISION)

        def answer(poll):
            if poll == 2:
                with self.answers.open("a", encoding="utf-8") as fh:
                    fh.write("demo-1 modo=talvez\t2000-01-01T00:00:05Z\taberta\n")
        code, _ = self.run_wait(FakeTime(answer))
        self.assertEqual(code, 10)
        self.assertEqual(self.lines, ["demo-1: decisão respondida em aberto: modo=talvez"])

    def test_answer_already_there_does_not_count_as_new(self):
        write_spec(self.path, ONE_DECISION)
        with self.answers.open("a", encoding="utf-8") as fh:
            fh.write("demo-1 modo=agora\t2000-01-01T00:00:01Z\n")

        def finish(poll):
            if poll == 1:
                self.log_line("2000-01-01T00:00:09Z info demo-1 eco ok exit=0")
        code, _ = self.run_wait(FakeTime(finish))
        self.assertEqual(code, 0)

    def test_task_that_finishes_during_the_wait_reports_zero(self):
        write_spec(self.path, ONE_TASK)

        def finish(poll):
            if poll == 3:
                self.log_line("2000-01-01T00:00:03Z info demo-1 eco ok exit=0")
        code, timer = self.run_wait(FakeTime(finish))
        self.assertEqual(code, 0)
        self.assertEqual(timer.polls, 3)

    def test_failure_during_the_wait_reports_twenty(self):
        write_spec(self.path, ONE_TASK)

        def fail(poll):
            if poll == 2:
                self.log_line("2000-01-01T00:00:02Z error demo-1 eco falhou saida=saida-demo-1-eco.txt exit=7")
        code, _ = self.run_wait(FakeTime(fail))
        self.assertEqual(code, 20)
        self.assertIn("saida=saida-demo-1-eco.txt", self.lines[0])

    def test_nothing_happens_until_the_timeout_then_thirty(self):
        write_spec(self.path, ONE_TASK)
        code, timer = self.run_wait(timeout=2.5)
        self.assertEqual(code, 30)
        self.assertEqual(timer.polls, 3)
        self.assertEqual(self.lines, ["demo-1: nada aconteceu em 2 s (--timeout)."])

    def test_without_timeout_the_wait_only_ends_on_an_event(self):
        write_spec(self.path, ONE_TASK)

        def finish(poll):
            if poll == 50:
                self.log_line("2000-01-01T00:00:50Z info demo-1 eco ok exit=0")
        code, timer = self.run_wait(FakeTime(finish))
        self.assertEqual(code, 0)
        self.assertEqual(timer.polls, 50)

    def test_unreadable_file_during_the_wait_exits_one(self):
        write_spec(self.path, ONE_TASK)

        def break_file(poll):
            if poll == 1:     # a rewrite moves the mtime, which is what the folder fingerprint watches
                self.path.write_text("{}", encoding="utf-8")
                self.path.chmod(0o666)
        code, _ = self.run_wait(FakeTime(break_file))
        self.assertEqual(code, 1)
        self.assertEqual(len(self.lines), 1)


class MainTest(SessionFixture):
    def call(self, rest):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = session_wait.main(rest)
        return code, out.getvalue(), err.getvalue()

    def test_wrong_arguments_are_usage_errors(self):
        write_spec(self.path, {"schema": 2, "title": "x", "session": "demo-1",
                               "tasks": [{"name": "eco", "description": "d", "argv": ["true"]}]})
        for rest in (["--timeout", "0"], ["--timeout", "abc"], ["--timeout"], ["demo-1", "extra"],
                     ["--nope"], ["demo-1", "--timeout=-3"]):
            code, _, err = self.call(rest)
            self.assertEqual(code, 2, rest)
            self.assertTrue(err, rest)

    def test_no_open_session_is_a_usage_error(self):
        self.path.unlink()
        code, _, err = self.call([])
        self.assertEqual(code, 2)
        self.assertIn("Nenhuma sessão", err)

    def test_several_open_without_a_session_asks_for_it(self):
        other = self.dir / "sessao-outra-1.json"
        write_spec(other, dict(DEMO_LIKE, session="outra-1"))
        code, _, err = self.call([])
        self.assertEqual(code, 2)
        self.assertIn("demo-1", err)
        self.assertIn("outra-1", err)

    def test_named_session_is_picked_even_when_others_are_open(self):
        other = self.dir / "sessao-outra-1.json"
        write_spec(other, dict(DEMO_LIKE, session="outra-1"))
        write_spec(self.path, ONE_TASK)
        self.log.write_text("2000-01-01T00:00:00Z info demo-1 eco ok exit=0\n", encoding="utf-8")
        code, out, _ = self.call(["demo-1"])
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "demo-1: tudo certo, decisões respondidas e tarefas ok.")

    def test_unknown_session_is_a_usage_error(self):
        code, _, err = self.call(["nao-existe"])
        self.assertEqual(code, 2)
        self.assertIn("nao-existe", err)


DEMO_LIKE = {"schema": 2, "title": "Outra", "session": "outra-1",
             "tasks": [{"name": "eco", "description": "d", "argv": ["true"]}]}


if __name__ == "__main__":
    unittest.main()
