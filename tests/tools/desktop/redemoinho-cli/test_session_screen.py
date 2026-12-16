"""The session-first screen: the relations (`libera`, `espera`, `descarta`, `espera a decisão`), the
session summary and its success banner (pure), and the screen flow (one session opens directly, several
open the list, answering moves the focus to the released command). Headless: Textual pilot, no terminal."""
import asyncio
import copy
import unittest

from session_fixtures import (DEMO, SessionFixture, entry_of, open_session, plain, screen_lines,  # noqa: E402
                              session_app, write_spec)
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
         "blocked": True, "result": None},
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
        return plain(text.summary_sections(state))

    def detail(self, state, which):
        return plain(text.detail_sections(entry_of(state, which), state))

    def test_the_head_counts_what_is_left_for_the_person(self):
        self.assertEqual(text.state_line(_state()), ("Falta você: 1 resposta e 1 comando.", "warn"))

    def test_summary_says_what_needs_the_person_first_then_what_was_done(self):
        out = self.joined(_state())
        self.assertIn("Precisa de você: 2 itens, nesta ordem\nComece pelo primeiro", out)
        self.assertIn("1 Scan limpo?\ndestrava 1 item", out)         # why it comes first, in a few words
        self.assertIn("Depois destes, mais 1 item na aba Fila.", out)     # the command that waits for the answer
        self.assertLess(out.index("Precisa de você"), out.index("O que já foi feito"))
        self.assertIn("A lista completa (5) está na aba Feito.", out)

    def test_summary_stays_short_with_a_long_queue(self):
        many = [dict(ALTERNATE["decisions"][0], key=f"d{i}", question=f"Pergunta {i}?") for i in range(12)]
        out = self.joined(_state(decisions=many, tasks=[]))
        self.assertIn("Pergunta 4?", out)
        self.assertNotIn("Pergunta 5?", out)
        self.assertIn("Mais 7 itens na aba Fila.", out)

    def test_security_is_said_in_words(self):
        state = _state(decisions=[dict(ALTERNATE["decisions"][0], risk="seguranca"), ALTERNATE["decisions"][1]])
        self.assertIn("⚠ Segurança: Scan limpo?", self.joined(state))
        self.assertIn("RISCO DE SEGURANÇA", self.detail(state, "scan"))

    def test_failure_is_named(self):
        state = _state()
        state["tasks"][0]["result"] = {"ok": False, "exit": 2}
        self.assertIn("Admin\nfalhou: abra e faça de novo", self.joined(state))
        self.assertIn("Falhou: Admin.", text.state_line(state)[0])

    def test_success_only_when_everything_closed(self):
        closed = _state(decisions=[dict(ALTERNATE["decisions"][1], answer="github")],
                        tasks=[ALTERNATE["tasks"][2], ALTERNATE["tasks"][3]])
        self.assertIn("Nada depende de você agora.", self.joined(closed))
        self.assertEqual(text.state_line(closed), ("Tudo concluído com sucesso: a sessão foi avisada", "ok"))
        self.assertNotIn("Tudo concluído", text.state_line(_state())[0])

    def test_an_answered_decision_says_what_it_discards(self):
        out = self.detail(_state(), "destino")
        self.assertIn("✔ Respondida: github", out)
        self.assertIn("não roda mais Envia ao NAS", out)
        self.assertIn("vem depois de Eco", out)
        self.assertNotIn("Opções", out)

    def test_a_command_explains_the_wait_next_to_its_name(self):
        out = self.detail(_state(), "adm")
        self.assertIn("espera a decisão “Scan limpo?”", out.split("O que foi feito")[0])
        self.assertIn("destrava Onde fica?", self.detail(_state(), "eco"))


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
                self.assertIn("Tudo concluído com sucesso: a sessão foi avisada", "\n".join(screen_lines(app)))

        asyncio.run(drive())

    def ok_log(self):
        with self.log.open("a", encoding="utf-8") as fh:
            fh.write("2000-01-01T00:00:00Z info demo-1 eco ok exit=0\n")


if __name__ == "__main__":
    unittest.main()
