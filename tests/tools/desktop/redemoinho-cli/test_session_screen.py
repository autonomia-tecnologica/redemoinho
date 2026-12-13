"""The session-first screen: the relations (`libera`, `espera`, `descarta`, `espera a decisão`), the
session summary and its success banner (pure), and the screen flow (one session opens directly, several
open the list, answering moves the focus to the released command). Headless: Textual pilot, no terminal."""
import asyncio
import copy
import unittest

from session_fixtures import DEMO, SessionFixture, write_spec, session_app, open_session  # noqa: E402
from redemoinho_cli.features.backlog import model as sessions  # noqa: E402
from redemoinho_cli.features.backlog import relations as rel  # noqa: E402
from redemoinho_cli.features.backlog.tui import text  # noqa: E402

ALTERNATE = {
    "decisions": [
        {"key": "scan", "question": "Scan limpo?", "options": ["revisei", "parar"], "answer": None, "after": []},
        {"key": "destino", "question": "Onde fica?", "options": ["nas", "github"], "answer": "github",
         "after": ["eco"]},
    ],
    "tasks": [
        {"name": "adm", "label": "Admin", "description": "d", "command": "c", "needs": "scan=revisei",
         "result": None},
        {"name": "para_nas", "label": "Envia ao NAS", "description": "d", "command": "c", "needs": "destino=nas",
         "result": None},
        {"name": "para_github", "label": "Envia ao GitHub", "description": "d", "command": "c",
         "needs": "destino=github", "result": {"ok": True, "exit": 0}},
        {"name": "eco", "label": "Eco", "description": "d", "command": "c", "needs": None,
         "result": {"ok": True, "exit": 0}},
        {"name": "apagar", "label": "Apagar", "description": "d", "command": "c", "danger": True,
         "needs": None, "result": None},
    ],
    "done": [{"text": "x"}, {"text": "y"}],
    "summary": "",
}


def _state(**changes):
    state = copy.deepcopy(ALTERNATE)
    state.update(changes)
    return state


class RelationsTest(unittest.TestCase):
    def test_releases_with_an_option_and_for_all_options(self):
        state = _state()
        self.assertEqual(rel.releases(state, "destino", "nas"), ["para_nas"])
        self.assertEqual(rel.releases(state, "destino", "github"), ["para_github"])
        self.assertEqual(rel.releases(state, "destino"), ["para_nas", "para_github"])   # all options
        self.assertEqual(rel.releases(state, "destino", "outro"), [])

    def test_decision_links_say_what_it_releases_and_what_it_waits_for(self):
        state = _state()
        decision = state["decisions"][1]
        self.assertEqual(rel.decision_links(state, decision, "nas"),
                         {"releases": ["para_nas"], "waits": ["eco"]})
        self.assertEqual(rel.decision_links(state, state["decisions"][0]),
                         {"releases": ["adm"], "waits": []})

    def test_command_needs_satisfied_is_released(self):
        state = _state(decisions=[dict(ALTERNATE["decisions"][0], answer="revisei")] + ALTERNATE["decisions"][1:])
        links = rel.task_links(state, state["tasks"][0])
        self.assertEqual((links["status"], links["key"], links["value"]), ("released", "scan", "revisei"))

    def test_command_waiting_for_an_unanswered_decision(self):
        links = rel.task_links(_state(), _state()["tasks"][0])
        self.assertEqual((links["status"], links["key"], links["value"]), ("waiting", "scan", "revisei"))

    def test_command_discarded_by_another_answer(self):
        state = _state()
        links = rel.task_links(state, state["tasks"][1])        # para_nas, answered github
        self.assertEqual((links["status"], links["chosen"]), ("discarded", "github"))
        self.assertEqual(rel.discards(state, "destino", "github"), ["para_nas"])

    def test_command_without_needs_has_no_status(self):
        state = _state()
        self.assertIsNone(rel.task_links(state, state["tasks"][3])["status"])

    def test_after_pending_and_unlocked_decision(self):
        state = _state()
        self.assertEqual(rel.unlocks(state, "eco"), ["destino"])
        self.assertEqual(rel.unlocks(state, "adm"), [])

    def test_open_commands_leave_out_results_and_danger(self):
        self.assertEqual(rel.open_commands(_state()), ["adm"])   # para_nas is discarded, eco and github ran


class SessionTextTest(unittest.TestCase):
    def joined(self, state):
        return "".join(part[0] for part in text.session_parts(state))

    def test_counts_phrase_for_what_happened_and_what_to_decide(self):
        state = _state()
        out = self.joined(state)
        self.assertIn("O que rolou: 2 feitos, 2 comandos já rodaram ok.", out)
        self.assertIn("O que você precisa decidir: 1 decisão.", out)
        self.assertIn("O que falta rodar: Admin.", out)
        self.assertNotIn("Tudo concluído", out)

    def test_security_decisions_are_counted_first(self):
        state = _state(decisions=[dict(ALTERNATE["decisions"][0], risk="seguranca"), ALTERNATE["decisions"][1]])
        self.assertIn("1 de segurança (estas primeiro)", self.joined(state))

    def test_failure_is_named(self):
        state = _state()
        state["tasks"][0]["result"] = {"ok": False, "exit": 2}
        self.assertIn("Falhou: Admin.", self.joined(state))

    def test_success_banner_only_when_everything_closed(self):
        closed = _state(decisions=[dict(ALTERNATE["decisions"][1], answer="github")],
                        tasks=[ALTERNATE["tasks"][2], ALTERNATE["tasks"][3]])
        self.assertIn("Tudo concluído com sucesso: a sessão foi avisada", self.joined(closed))
        self.assertEqual(text.state_line(closed)[1], "ok")
        self.assertNotIn("Tudo concluído", self.joined(_state()))

    def test_decision_line_says_what_it_discards_once_answered(self):
        state = _state()
        item = dict(state["decisions"][1], locked=False, waiting=[], waiting_labels=[])
        out = "".join(part[0] for part in text.decision_parts(item, state))
        self.assertIn("libera: Envia ao NAS", out)
        self.assertIn("espera: Eco", out)
        self.assertIn("descarta", out)

    def test_task_line_explains_the_wait_discard_and_the_unlock(self):
        state = _state()
        waiting = "".join(p[0] for p in text.task_parts(state["tasks"][0], state))
        self.assertIn("espera a decisão “Scan limpo?”", waiting)
        discarded = "".join(p[0] for p in text.task_parts(state["tasks"][1], state))
        self.assertIn("descartado: você escolheu outra opção (github)", discarded)
        unlock = "".join(p[0] for p in text.task_parts(state["tasks"][3], state))
        self.assertIn("decisão “Onde fica?” espera este comando", unlock)


class SessionScreenTest(SessionFixture):
    def make_app(self, entries=None):
        from redemoinho_cli.features.backlog.tui import screens as session_tui
        entries = sessions.discover(self.dir) if entries is None else entries
        return session_app()

    def add_second_session(self):
        other = dict(DEMO, session="demo-2", title="Segunda")
        write_spec(self.dir / "sessao-demo-2.json", other)

    def test_the_main_menu_comes_first_even_with_one_session_and_esc_walks_back_up(self):
        app = self.make_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                self.assertEqual(type(app.screen).__name__, "HomeScreen")    # always the main menu first
                await open_session(pilot, app)
                self.assertEqual(app.screen.query_one("TabbedContent").active, "summary")
                await pilot.press("escape")
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "HomeScreen")
                await pilot.press("escape")
                await pilot.pause(0.3)
                self.assertFalse(app.is_running)

        asyncio.run(drive())

    def test_q_leaves_the_session_screen_directly(self):
        app = self.make_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await open_session(pilot, app)
                await pilot.press("q")
                await pilot.pause(0.3)
                self.assertFalse(app.is_running)

        asyncio.run(drive())

    def test_a_single_item_is_highlighted_and_stays_so_after_a_refresh(self):
        app = self.make_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.pause(0.3)
                box = app.screen.query_one("#sessions")
                self.assertEqual(len(box), 2)                 # the section title, then the one session
                self.assertEqual(box.index, 1)                # the cursor skips the title
                self.assertTrue(box.children[1].has_class("-highlight"))
                app.screen.fill()
                await pilot.pause(0.3)
                self.assertTrue(box.children[1].has_class("-highlight"))   # the refresh keeps it selected

        asyncio.run(drive())

    def test_refresh_keeps_the_selected_row_of_a_longer_list(self):
        self.add_second_session()
        app = self.make_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.press("down")                      # rows: title, first session, second session
                app.screen.fill()
                await pilot.pause(0.3)
                box = app.screen.query_one("#sessions")
                self.assertEqual(box.index, 2)
                self.assertTrue(box.children[2].has_class("-highlight"))

        asyncio.run(drive())

    def test_several_sessions_are_listed_in_the_main_menu(self):
        self.add_second_session()
        app = self.make_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                self.assertEqual(type(app.screen).__name__, "HomeScreen")
                self.assertEqual(len(app.screen.sessions), 2)
                await pilot.press("down", "enter")
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "DetailScreen")
                self.assertEqual(app.screen.entry.session, "demo-2")

        asyncio.run(drive())

    def test_answering_moves_the_focus_to_the_first_command_it_released(self):
        app = self.make_app()
        app.execute = lambda *a, **k: 0

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await open_session(pilot, app)
                await pilot.press("tab")
                await pilot.pause(0.2)
                await pilot.press("enter", "enter")                # security decision, recommended option
                await pilot.pause(0.5)
                screen = app.screen
                self.assertEqual(screen.query_one("TabbedContent").active, "queue")
                self.assertEqual(screen.queue[screen.query_one("#queue-list").index]["id"], "adm")

        asyncio.run(drive())

    def test_success_is_said_on_the_screen(self):
        write_spec(self.path, dict(DEMO, decisions=[], tasks=[DEMO["tasks"][0]]))
        self.ok_log()
        app = self.make_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await open_session(pilot, app)
                await pilot.pause(0.2)
                summary = str(app.screen.query_one("#summary-text").render())
                self.assertIn("Tudo concluído com sucesso: a sessão foi avisada", summary)

        asyncio.run(drive())

    def ok_log(self):
        with self.log.open("a", encoding="utf-8") as fh:
            fh.write("2000-01-01T00:00:00Z info demo-1 eco ok exit=0\n")


if __name__ == "__main__":
    unittest.main()
