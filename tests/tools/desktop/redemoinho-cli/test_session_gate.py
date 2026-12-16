"""`redemoinho backlog`: decisão com `needs`/`after`, a tela que trava e segue, e alternativas descartadas."""

import asyncio
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_fixtures import (  # noqa: E402
    sessions,
    screen_lines,
    session_app,
    open_session,
    ALTERNATIVES,
    write_spec,
    quiet_call,
    SessionFixture,
    GatedFixture,
)


class GateTest(GatedFixture):
    def test_locked_until_the_task_has_ok_result(self):
        item = sessions.read_state(self.path).state["decisions"][0]
        self.assertEqual((item["locked"], item["waiting"]), (True, ["eco"]))
        self.assertFalse(sessions.record_answer(self.path, "revisao", "revisei, pode seguir"))
        self.assertFalse(self.answers.exists())           # o script recusou: nada gravado
        self.ok_log()
        state = sessions.read_state(self.path).state
        self.assertFalse(state["decisions"][0]["locked"])
        self.assertTrue(sessions.record_answer(self.path, "revisao", "revisei, pode seguir"))
        self.assertIsNotNone(sessions.read_state(self.path).state["decisions"][0]["answer"])

    def test_failed_result_keeps_it_locked(self):
        self.ok_log(code=1)
        item = sessions.read_state(self.path).state["decisions"][0]
        self.assertEqual(item["waiting"], ["eco"])
        self.assertFalse(sessions.record_answer(self.path, "revisao", "revisei, pode seguir"))

    def test_locked_decision_counts_as_missing_and_blocks_close(self):
        state = sessions.read_state(self.path).state
        self.assertEqual(sessions.summary(state)["missing_security"], 1)
        self.assertFalse(sessions.ready_to_close(state))


@unittest.skipUnless(sessions.textual_available(), "Textual not installed (deps/arch/core.txt)")
class GatedScreenTest(GatedFixture):
    def test_locked_decision_does_not_open_for_answer(self):
        from redemoinho_cli.features.backlog.tui import screens as session_tui
        app = session_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.press("enter")                 # list -> detail
                await pilot.pause(0.2)
                await pilot.press("enter")                 # locked decision: refused
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "DetailScreen")

        asyncio.run(drive())
        self.assertFalse(self.answers.exists())


class FollowTest(GatedFixture):
    def test_fingerprint_changes_with_the_log_and_skips_the_running_typescript(self):
        before = sessions.fingerprint(self.dir)
        self.assertEqual(sessions.fingerprint(self.dir), before)
        (self.dir / ".saida-x.out").write_text("tmp")
        self.assertEqual(sessions.fingerprint(self.dir), before)
        self.ok_log()
        self.assertNotEqual(sessions.fingerprint(self.dir), before)
        self.assertEqual(sessions.fingerprint(self.dir / "nao-existe"), ())

    def test_failures_name_the_failed_task_with_its_time(self):
        self.assertEqual(sessions.failures(sessions.discover(self.dir)), set())
        self.ok_log(ts="2000-01-01T00:00:00Z", code=1)
        entries = sessions.discover(self.dir)
        self.assertEqual(sessions.failures(entries), {("demo-1", "eco", "2000-01-01T00:00:00Z")})
        self.assertEqual(sessions.failed_tasks(entries[0].state), ["eco"])
        self.ok_log(ts="2000-01-01T00:00:05Z", code=0)                 # ran again and passed
        self.assertEqual(sessions.failures(sessions.discover(self.dir)), set())


@unittest.skipUnless(sessions.textual_available(), "Textual not installed (deps/arch/core.txt)")
class FollowScreenTest(GatedFixture):
    def setUp(self):
        super().setUp()
        from redemoinho_cli.features.backlog.tui import screens as session_tui
        self.tui = session_tui
        self.addCleanup(setattr, session_tui, "POLL_SECONDS", session_tui.POLL_SECONDS)
        session_tui.POLL_SECONDS = 0.1
        self.notes = []

    def make_app(self):
        app = session_app()
        app.notify = lambda message, **kw: self.notes.append((str(message), kw.get("severity")))
        return app

    def test_a_failure_goes_back_to_the_list_and_keeps_the_decision_locked(self):
        app = self.make_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await open_session(pilot, app)
                self.assertEqual(type(app.screen).__name__, "DetailScreen")   # one session: opened directly
                self.ok_log(code=1)                                # a task failed in another terminal
                await pilot.pause(0.8)
                self.assertEqual(type(app.screen).__name__, "DetailScreen")   # stays on the session
                self.assertTrue(any("eco" in m and sev == "error" for m, sev in self.notes))
                head = str(app.screen.query_one("#head").render())
                self.assertIn("Falhou: eco", head)
                await pilot.press("tab")                           # open the queue: the decision is locked
                await pilot.pause(0.3)
                await pilot.press("down")                          # it comes after the command it waits for
                await pilot.pause(0.2)
                self.assertIn("travada: eco falhou", "\n".join(screen_lines(app)))
                await pilot.press("enter")
                await pilot.pause(0.2)
                self.assertEqual(type(app.screen).__name__, "DetailScreen")   # refused to open

        asyncio.run(drive())
        self.assertFalse(self.answers.exists())

    def test_a_success_refreshes_the_open_screen_without_leaving_it(self):
        app = self.make_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.press("enter")
                await pilot.pause(0.3)
                self.assertTrue(app.screen.state["decisions"][0]["locked"])
                self.ok_log(code=0)
                await pilot.pause(0.8)
                self.assertEqual(type(app.screen).__name__, "DetailScreen")
                self.assertFalse(app.screen.state["decisions"][0]["locked"])
                self.assertEqual(self.notes, [])

        asyncio.run(drive())

    def test_an_old_failure_does_not_bounce_the_screen_on_start(self):
        self.ok_log(code=1)
        app = self.make_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.press("enter")
                await pilot.pause(0.8)
                self.assertEqual(type(app.screen).__name__, "DetailScreen")
                self.assertEqual(self.notes, [])

        asyncio.run(drive())


@unittest.skipUnless(sessions.textual_available(), "Textual not installed (deps/arch/core.txt)")
@unittest.skipUnless(sessions.textual_available(), "Textual not installed (deps/arch/core.txt)")


class DiscardedTest(SessionFixture):
    """A task that waits for an option the person did not pick is hidden and does not block closing."""

    def setUp(self):
        super().setUp()
        write_spec(self.path, ALTERNATIVES)

    def names(self, tasks):
        return [task["name"] for task in tasks]

    def test_both_alternatives_stay_until_the_decision_is_answered(self):
        state = sessions.read_state(self.path).state
        self.assertEqual(self.names(sessions.live_tasks(state)), ["para_nas", "para_github"])
        self.assertEqual(sessions.summary(state)["tasks"], 2)
        self.assertFalse(sessions.ready_to_close(state))

    def test_the_other_alternative_is_discarded_and_the_pending_can_close(self):
        self.assertTrue(sessions.record_answer(self.path, "destino", "nas"))
        state = sessions.read_state(self.path).state
        github = next(t for t in state["tasks"] if t["name"] == "para_github")
        self.assertTrue(sessions.discarded(state, github))
        self.assertEqual(self.names(sessions.live_tasks(state)), ["para_nas"])
        self.assertEqual(sessions.summary(state)["tasks"], 1)          # the discarded one is not a task left
        self.assertFalse(sessions.ready_to_close(state))               # the picked one still has to run
        self.assertEqual(sessions.run_task(self.path, "para_nas", caller=quiet_call, pager=[], rows=0), 0)
        self.assertTrue(sessions.ready_to_close(sessions.read_state(self.path).state))

    @unittest.skipUnless(sessions.textual_available(), "Textual not installed (deps/arch/core.txt)")
    def test_screen_lists_only_the_picked_alternative(self):
        from redemoinho_cli.features.backlog.tui import screens as session_tui
        self.assertTrue(sessions.record_answer(self.path, "destino", "nas"))
        app = session_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.press("enter")
                await pilot.pause(0.3)
                await pilot.press("tab")                              # summary -> queue
                await pilot.pause(0.3)
                items = [line for line in screen_lines(app) if line.strip()]
                self.assertTrue(any("Envia ao NAS" in i and "▶ agora" in i for i in items), items)
                self.assertFalse(any("Comando  Envia ao GitHub" in i for i in items), items)
                self.assertEqual([e["id"] if e else None for e in app.screen.rows],
                                 [None, "para_nas", None, "destino"])           # answered: last, in its own group
                done = [str(c.query_one("Static").render()) for c in app.screen.query_one("#done-list").children]
                self.assertEqual(len(done), 1)

        asyncio.run(drive())
