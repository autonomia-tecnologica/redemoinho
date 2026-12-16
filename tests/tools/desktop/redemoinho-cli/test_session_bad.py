"""A decision with `bad` (the options that mean failure): the spec, the state, the wait, `--plain` and the screen.

The planted case is `beszel_hub`: "não aparecem" is its bad option. Answering it is a failed check, not a done
one, so the session stays open, the screen and `--plain` say so in red, `--wait` exits 20, and answering again
with "aparecem" clears it. Everything runs in the temporary `backlog/`; the screen is headless (Textual pilot).
"""
import asyncio
import copy
import io
import os
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_fixtures import (SessionFixture, core, entry_of, open_session, plain, screen_lines,  # noqa: E402
                              session_app, sessions, write_spec)
from redemoinho_cli.features.backlog import command as backlog_cmd  # noqa: E402
from redemoinho_cli.features.backlog import queue  # noqa: E402
from redemoinho_cli.features.backlog import state as ps  # noqa: E402
from redemoinho_cli.features.backlog.tui import text  # noqa: E402
from redemoinho_cli.features.backlog import wait as session_wait  # noqa: E402

BEZEL = {
    "schema": 2, "title": "Beszel", "session": "beszel-1", "summary": "Conferir o hub.",
    "decisions": [{"key": "beszel_hub", "question": "O hub aparece no painel?",
                   "options": ["aparecem", "não aparecem"], "recommended": "aparecem",
                   "bad": ["não aparecem"]}],
    "tasks": [],
}
FAILED = "não aparecem"
CLEAN = "aparecem"


class SpecBadTest(unittest.TestCase):
    def parse(self, **decision):
        data = copy.deepcopy(BEZEL)
        data["decisions"][0].update(decision)
        return core.parse(data)

    def test_bad_is_optional_and_empty_by_default(self):
        data = copy.deepcopy(BEZEL)
        del data["decisions"][0]["bad"]
        self.assertEqual(core.parse(data)["decisions"][0]["bad"], [])

    def test_bad_is_kept_as_written(self):
        self.assertEqual(self.parse()["decisions"][0]["bad"], [FAILED])

    def test_bad_must_be_a_subset_of_options(self):
        with self.assertRaisesRegex(core.SpecError, r"bad"):
            self.parse(bad=["talvez"])

    def test_bad_must_be_a_list(self):
        with self.assertRaisesRegex(core.SpecError, r"bad"):
            self.parse(bad=FAILED)

    def test_a_free_text_decision_has_no_bad_option(self):
        with self.assertRaisesRegex(core.SpecError, r"bad"):
            self.parse(options=[], bad=[FAILED])


class BadStateTest(SessionFixture):
    """The planted case on disk: the state the screens and `--wait` read."""

    def setUp(self):
        super().setUp()
        self.path = self.dir / "sessao-beszel-1.json"
        write_spec(self.path, BEZEL)

    def answer(self, value):
        return sessions.record_answer(self.path, "beszel_hub", value)

    def state(self):
        return sessions.read_state(self.path).state

    def test_a_bad_answer_is_failed_and_not_done(self):
        self.assertTrue(self.answer(FAILED))
        state = self.state()
        self.assertTrue(ps.decision_failed(state["decisions"][0]))
        self.assertEqual(queue.entries(state)[0]["status"], "failed")
        self.assertFalse(sessions.ready_to_close(state))

    def test_a_failed_decision_stays_left_in_the_counters(self):
        self.answer(FAILED)
        self.assertEqual(sessions.summary(self.state())["missing"], 1)

    def test_the_session_does_not_close_while_it_is_failed(self):
        self.answer(FAILED)
        self.assertEqual(ps.session_event(self.state(), {}), ("decision_failed", ("beszel_hub", FAILED)))

    def test_a_clean_answer_after_a_failed_one_clears_it(self):
        self.answer(FAILED)
        self.answer(CLEAN)
        state = self.state()
        self.assertFalse(ps.decision_failed(state["decisions"][0]))
        self.assertEqual(queue.entries(state)[0]["status"], "done")
        self.assertTrue(sessions.ready_to_close(state))

    def test_a_decision_without_bad_is_never_failed(self):
        data = copy.deepcopy(BEZEL)
        data["decisions"][0]["bad"] = []
        write_spec(self.path, data)
        self.answer(FAILED)
        self.assertEqual(queue.entries(self.state())[0]["status"], "done")


class BadWaitTest(SessionFixture):
    def setUp(self):
        super().setUp()
        self.path = self.dir / "sessao-beszel-1.json"
        write_spec(self.path, BEZEL)

    def test_wait_exits_20_while_the_decision_is_failed_and_names_it(self):
        sessions.record_answer(self.path, "beszel_hub", FAILED)
        out = []
        code = session_wait.wait(self.path, timeout=None, out=out.append)
        self.assertEqual(code, session_wait.EXIT_FAILED)
        self.assertEqual(code, 20)
        self.assertIn("beszel-1: decisão beszel_hub falhou (respondeu não aparecem)", out[0])

    def test_answering_again_with_a_clean_option_lets_the_wait_close(self):
        sessions.record_answer(self.path, "beszel_hub", FAILED)
        self.assertEqual(session_wait.wait(self.path, timeout=None, out=lambda _: None), 20)
        sessions.record_answer(self.path, "beszel_hub", CLEAN)
        out = []
        self.assertEqual(session_wait.wait(self.path, timeout=None, out=out.append), 0)
        self.assertIn("tudo certo", out[0])


class BadPlainTest(SessionFixture):
    def setUp(self):
        super().setUp()
        self.path = self.dir / "sessao-beszel-1.json"
        write_spec(self.path, BEZEL)

    def plain(self):
        return sessions.plain_text([sessions.read_state(self.path)])

    def test_plain_marks_the_failed_decision_and_says_what_to_do(self):
        sessions.record_answer(self.path, "beszel_hub", FAILED)
        out = self.plain()
        self.assertIn("1. [Decisão] O hub aparece no painel?: ✘ falhou", out)
        self.assertIn("refine o item, ou responda de novo com outra opção", out)
        self.assertNotIn("feito", out)

    def test_the_failure_is_red_on_a_terminal(self):
        sessions.record_answer(self.path, "beszel_hub", FAILED)
        env = {k: v for k, v in os.environ.items() if k != "NO_COLOR"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(core.os, "isatty", return_value=True):
            out = self.plain()
        self.assertIn("\x1b[31m✘ falhou\x1b[0m", out)

    def test_no_escape_codes_on_a_pipe(self):
        sessions.record_answer(self.path, "beszel_hub", FAILED)
        with mock.patch.object(core.os, "isatty", return_value=False):
            self.assertNotIn("\x1b", self.plain())

    def test_a_clean_answer_is_not_marked_failed_in_plain(self):
        sessions.record_answer(self.path, "beszel_hub", FAILED)
        sessions.record_answer(self.path, "beszel_hub", CLEAN)
        out = self.plain()
        self.assertNotIn("✘ falhou", out)
        self.assertIn("feito", out)

    def test_main_plain_prints_the_failure(self):
        sessions.record_answer(self.path, "beszel_hub", FAILED)
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(backlog_cmd.main(["--plain"]), 0)
        self.assertIn("✘ falhou", buf.getvalue())


class BadTuiTextTest(SessionFixture):
    def setUp(self):
        super().setUp()
        self.path = self.dir / "sessao-beszel-1.json"
        write_spec(self.path, BEZEL)

    def test_state_line_and_summary_say_the_decision_failed(self):
        sessions.record_answer(self.path, "beszel_hub", FAILED)
        state = sessions.read_state(self.path).state
        line, color = text.state_line(state)
        self.assertEqual((color, line), ("bad", "Decisão com falha: “O hub aparece no painel?”. "
                                              "Abra o item para refinar, ou responda de novo com outra opção."))
        summary = plain(text.summary_sections(state))
        self.assertIn("Precisa de você: 1 item", summary)
        self.assertIn("O hub aparece no painel?\nfalhou: abra e faça de novo", summary)
        self.assertNotIn("Tudo concluído", summary)

    def test_decision_line_is_red_and_says_what_to_do(self):
        sessions.record_answer(self.path, "beszel_hub", FAILED)
        state = sessions.read_state(self.path).state
        out = plain(text.detail_sections(entry_of(state, "beszel_hub"), state))
        self.assertIn("✘ falhou: respondeu “não aparecem”, que é a opção de falha", out)
        self.assertIn("Abra o item para refinar, ou responda de novo com outra opção", out)
        question = text.detail_sections(entry_of(state, "beszel_hub"), state)[0]
        colors = [part[1] for _, parts in question.rows for part in parts if "falhou" in part[0]]
        self.assertEqual(colors, ["bad"])

    def test_clean_answer_shows_the_usual_line(self):
        sessions.record_answer(self.path, "beszel_hub", FAILED)
        sessions.record_answer(self.path, "beszel_hub", CLEAN)
        state = sessions.read_state(self.path).state
        out = plain(text.detail_sections(entry_of(state, "beszel_hub"), state))
        self.assertIn("✔ Respondida: aparecem", out)
        self.assertNotIn("falhou", out)


class BadOptionLabelTest(SessionFixture):
    def test_the_bad_option_is_red_and_marked_in_the_decide_screen(self):
        from redemoinho_cli.features.backlog.tui import screens as session_tui
        write_spec(self.dir / "sessao-beszel-1.json", BEZEL)
        state = sessions.read_state(self.dir / "sessao-beszel-1.json").state
        screen = session_tui.DecideScreen(state["decisions"][0], session_tui.Styles({"bad": "red", "text": "white"}),
                                          state)
        failed = screen._label(FAILED)
        clean = screen._label("aparecem")
        self.assertIn("✘ falha", failed.plain)
        self.assertEqual(failed.spans[0].style, "bold red")
        self.assertNotIn("falha", clean.plain)


class BadScreenTest(SessionFixture):
    def setUp(self):
        super().setUp()
        self.path = self.dir / "sessao-beszel-1.json"
        write_spec(self.path, BEZEL)

    def test_the_session_screen_keeps_the_failed_decision_out_of_done(self):
        sessions.record_answer(self.path, "beszel_hub", FAILED)
        app = session_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await open_session(pilot, app)
                await pilot.pause(0.2)
                screen = app.screen
                shown = "\n".join(screen_lines(app))
                self.assertIn("Decisão com falha: “O hub aparece no painel?”.", shown)
                self.assertNotIn("Tudo concluído com sucesso", shown)
                self.assertEqual([e["status"] for e in screen.queue], ["failed"])

        asyncio.run(drive())


if __name__ == "__main__":
    unittest.main()
