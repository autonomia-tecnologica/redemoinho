"""The sessions list of `redemoinho backlog`: finished sessions in their own section, Del deletes only a finished
session (through the same discard as `x`: the typed word, what goes, the log and the answers stay), a failed
decision shows as failed in red, and `--plain` lists the finished ones.

Three sessions are planted in a temporary `backlog/`: one finished, one open, one with a failed decision (its
answer is a `bad` option). The screen is headless (Textual pilot); nothing real is touched.
"""
import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_fixtures import SessionFixture, sessions, write_spec, session_app  # noqa: E402
from redemoinho_cli.features.backlog import view  # noqa: E402
from redemoinho_cli.features.backlog import spaces  # noqa: E402
from redemoinho_cli.base.i18n import t  # noqa: E402

FINISHED = {
    "schema": 2, "title": "Feita", "session": "feita-1", "summary": "Tudo certo.",
    "decisions": [{"key": "modo", "question": "Agora?", "options": ["agora", "depois"], "recommended": "agora"}],
    "tasks": [{"name": "eco", "description": "diz oi", "argv": ["true"]}],
}
OPEN = {
    "schema": 2, "title": "Aberta", "session": "aberta-1", "summary": "Falta decidir.",
    "decisions": [{"key": "modo", "question": "Agora?", "options": ["agora", "depois"], "recommended": "agora"}],
    "tasks": [],
}
FAILED = {
    "schema": 2, "title": "Com falha", "session": "falha-1", "summary": "Conferir o hub.",
    "decisions": [{"key": "hub", "question": "O hub aparece?", "options": ["aparecem", "não aparecem"],
                   "recommended": "aparecem", "bad": ["não aparecem"]}],
    "tasks": [],
}
FAILED_ANSWER = "não aparecem"


class FinishedListTest(SessionFixture):
    def setUp(self):
        super().setUp()
        self.path.unlink()                                       # the fixture's demo is not part of these tests
        self.paths = {}
        for spec in (FINISHED, OPEN, FAILED):
            path = self.dir / f"sessao-{spec['session']}.json"
            write_spec(path, spec)
            self.paths[spec["session"]] = path
        sessions.record_answer(self.paths["feita-1"], "modo", "agora")
        sessions.record_answer(self.paths["falha-1"], "hub", FAILED_ANSWER)
        with self.log.open("a", encoding="utf-8") as fh:
            fh.write("2000-01-01T00:00:00Z info feita-1 eco ok exit=0\n")
        self.output_file = self.dir / "saida-feita-1-eco.txt"          # a saved output: Del takes it with the file
        self.output_file.write_text("saída antiga\n", encoding="utf-8")
        self.output_file.chmod(0o600)

    def sessions_of(self, screen):
        return [entry.session if entry is not None else None for entry in screen.session_rows]

    def test_finished_session_gets_its_own_section_after_the_open_ones(self):
        app = session_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.pause(0.3)
                screen = app.screen
                self.assertEqual(type(screen).__name__, "HomeScreen")
                self.assertEqual(self.sessions_of(screen), [None, "aberta-1", "falha-1", None, "feita-1"])
                self.assertEqual(screen.query_one("#sessions").index, 1)   # starts on an entry, not a title
                self.assertTrue(view.is_finished(screen.session_rows[4]))
                self.assertFalse(view.is_finished(screen.session_rows[2]))

        asyncio.run(drive())

    def test_failed_decision_is_failed_and_red_and_never_finished(self):
        failed = view.load(spaces.discover()[0]).entries
        entry = next(e for e in failed if e.session == "falha-1")
        self.assertTrue(view.failed_session(entry))
        self.assertFalse(view.is_finished(entry))
        self.assertIn(t("backlog.session.decision_failed", decision="O hub aparece?"), view.session_line(entry)[1])
        self.assertEqual(view.counts(view.load(spaces.discover()[0]))["failed"], 1)

    def test_failed_row_is_painted_in_the_bad_colour_and_the_finished_one_in_ok(self):
        from rich.color import Color
        from textual.widgets import Static
        app = session_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.pause(0.3)
                rows = app.screen.query_one("#sessions").children        # aberta, falha, (title), feita
                colour = {name: ",".join(map(str, Color.parse(app.st.c[name]).triplet)) for name in ("bad", "ok")}
                failed_style = str(rows[2].query_one(Static).render().spans[0].style)
                finished_style = str(rows[4].query_one(Static).render().spans[0].style)
                self.assertIn(f"rgb({colour['bad']})", failed_style)
                self.assertIn(f"rgb({colour['ok']})", finished_style)

        asyncio.run(drive())

    def test_del_on_a_finished_session_asks_the_typed_word_and_deletes_json_and_outputs_only(self):
        app = session_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.pause(0.3)
                await pilot.press("down", "down")                  # aberta -> falha -> feita (titles skipped)
                await pilot.pause(0.2)
                self.assertEqual(app.screen.session_rows[app.screen.query_one("#sessions").index].session, "feita-1")
                await pilot.press("delete")
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "DiscardScreen")
                await pilot.press(*t("sessions.danger.word"))
                await pilot.press("enter")
                await pilot.pause(0.5)
                self.assertEqual(type(app.screen).__name__, "HomeScreen")

        asyncio.run(drive())
        self.assertFalse(self.paths["feita-1"].exists())          # the JSON goes
        self.assertFalse(self.output_file.exists())                     # and its saved outputs
        self.assertTrue(self.paths["aberta-1"].exists())
        self.assertTrue(self.paths["falha-1"].exists())
        self.assertIn("descartada", self.log.read_text(encoding="utf-8"))    # the log stays, with the line
        self.assertIn("feita-1 modo=agora", self.answers.read_text(encoding="utf-8"))   # so do the answers

    def test_del_without_the_typed_word_deletes_nothing(self):
        app = session_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.pause(0.3)
                await pilot.press("down", "down", "delete")
                await pilot.pause(0.3)
                await pilot.press(*"sim", "enter")
                await pilot.pause(0.5)

        asyncio.run(drive())
        self.assertTrue(self.paths["feita-1"].exists())
        self.assertTrue(self.output_file.exists())

    def test_del_never_deletes_an_open_or_a_failed_session(self):
        app = session_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.pause(0.3)
                await pilot.press("delete")                        # aberta-1, selected by default
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "HomeScreen")
                await pilot.press("down", "delete")                # falha-1
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "HomeScreen")

        asyncio.run(drive())
        self.assertTrue(self.paths["aberta-1"].exists())
        self.assertTrue(self.paths["falha-1"].exists())

    def test_x_still_discards_an_open_session(self):
        app = session_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.pause(0.3)
                await pilot.press("x")
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "DiscardScreen")
                await pilot.press("escape")
                await pilot.pause(0.3)

        asyncio.run(drive())
        self.assertTrue(self.paths["aberta-1"].exists())

    def test_plain_lists_the_finished_sessions_after_the_open_ones(self):
        text = view.plain(view.load(spaces.discover()[0]))
        opened_at = text.index(t("backlog.plain.open", count=2))
        finished_at = text.index(t("backlog.plain.finished", count=1))
        self.assertLess(opened_at, finished_at)
        self.assertIn("falha-1", text[opened_at:finished_at])     # the failed one is open, not finished
        self.assertIn(f"  Feita  ({self.paths['feita-1']})", text[finished_at:])
        self.assertNotIn("Aberta  (", text[finished_at:])


if __name__ == "__main__":
    unittest.main()


class DangerKeepsSessionOpenTest(unittest.TestCase):
    """Del would throw away a danger command nobody ran, so such a session is never finished."""

    @staticmethod
    def state(danger_result):
        task = {"name": "apagar", "danger": True, "result": danger_result, "needs": None, "requires": []}
        return {"decisions": [], "tasks": [task]}

    def test_unrun_danger_command_keeps_the_session_open(self):
        from redemoinho_cli.features.backlog import state as session_state
        self.assertFalse(session_state.finished(self.state(None)))

    def test_danger_command_that_ran_ok_lets_the_session_finish(self):
        from redemoinho_cli.features.backlog import state as session_state
        self.assertTrue(session_state.finished(self.state({"ok": True, "exit": 0, "at": "2000-01-01T00:00:00Z"})))
