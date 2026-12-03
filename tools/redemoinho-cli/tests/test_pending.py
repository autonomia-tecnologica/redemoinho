"""`redemoinho pending` (src/pending.py, src/pending_tui.py): state, trust and the screen, no terminal.

The pending scripts here use the repo template with LOG and DECISOES pointed at a temporary folder,
so nothing touches /tmp/pendencia.*. The screen test runs only when Textual is installed.
"""
import asyncio
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent.parent
sys.path.insert(0, str(ROOT / "src"))
import pending  # noqa: E402

TEMPLATE_DIR = REPO / "docs" / "harness"

SCRIPT = """#!/usr/bin/env bash
exec python3 - "$@" <<'PY'
import sys
sys.path.insert(0, {template!r})
import pendencia
pendencia.LOG = pendencia.Path({log!r})
pendencia.DECISOES = pendencia.Path({answers!r})
from pendencia import Pending
p = Pending("Demo", "demo-1")
p.summary("Resumo curto.")
p.done("criou o arquivo", ref="abc123")
p.decision("modo", "Agora?", ["agora", "depois"], recommended="agora")
p.decision("scan", "Scan limpo?", ["revisei", "parar"], recommended="revisei", risk="seguranca",
           consequence="Sem revisar, segredo entra.")
p.task("eco", "diz oi", ["true"])
p.task("adm", "precisa admin", ["true"], admin=True, needs="scan=revisei")
p.task("apagar", "irreversivel", ["false"], manual=True)
p.main()
PY
"""


class PendingFixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.log, self.answers = self.dir / "log", self.dir / "answers"
        self.path = self.dir / "pendencia-demo-1.sh"
        self.path.write_text(SCRIPT.format(template=str(TEMPLATE_DIR), log=str(self.log),
                                           answers=str(self.answers)), encoding="utf-8")
        self.path.chmod(0o644)


class TrustTest(PendingFixture):
    def test_own_file_is_trusted(self):
        self.assertTrue(pending.trusted(self.path))

    def test_writable_by_others_is_not_trusted(self):
        self.path.chmod(0o666)
        self.assertFalse(pending.trusted(self.path))
        entry = pending.read_state(self.path, runner=self.fail_runner)
        self.assertEqual(entry.problem, "pending.problem.untrusted")

    def test_other_owner_is_not_trusted(self):
        self.assertFalse(pending.trusted(self.path, uid=os.getuid() + 1))

    def test_symlink_is_not_trusted(self):
        link = self.dir / "pendencia-link.sh"
        link.symlink_to(self.path)
        self.assertFalse(pending.trusted(link))

    def test_legacy_script_is_never_run(self):
        legacy = self.dir / "pendencia-old.sh"
        legacy.write_text("#!/usr/bin/env bash\necho old\n")
        legacy.chmod(0o644)
        entry = pending.read_state(legacy, runner=self.fail_runner)
        self.assertEqual(entry.problem, "pending.problem.legacy")

    def test_bad_json_is_unreadable(self):
        def runner(*_a, **_k):
            return subprocess.CompletedProcess([], 0, stdout="not json", stderr="")
        self.assertEqual(pending.read_state(self.path, runner=runner).problem,
                         "pending.problem.unreadable")

    def fail_runner(self, *_a, **_k):
        raise AssertionError("must not run the script")

    def test_untrusted_file_is_not_run_nor_answered(self):
        self.path.chmod(0o666)
        self.assertEqual(pending.run_task(self.path, "eco", caller=self.fail_runner), 126)
        self.assertFalse(pending.record_answer(self.path, "modo", "agora", runner=self.fail_runner))


class StateTest(PendingFixture):
    def test_reads_the_real_script_state(self):
        entries = pending.discover(self.dir)
        self.assertEqual(len(entries), 1)
        entry = entries[0]
        self.assertTrue(entry.readable, entry.problem)
        self.assertEqual((entry.title, entry.session), ("Demo", "demo-1"))
        self.assertEqual(entry.state["summary"], "Resumo curto.")
        self.assertFalse(self.log.exists())        # reading runs nothing

    def test_security_first_and_counters(self):
        state = pending.read_state(self.path).state
        self.assertEqual([d["key"] for d in pending.decisions(state)], ["scan", "modo"])
        self.assertEqual(pending.summary(state),
                         {"missing": 2, "missing_security": 1, "tasks": 2, "ok": 0, "failed": 0})
        self.assertFalse(pending.ready_to_close(state))

    def test_answer_goes_through_the_script_and_unblocks(self):
        self.assertFalse(pending.record_answer(self.path, "scan", "talvez"))
        self.assertTrue(pending.record_answer(self.path, "scan", "revisei"))
        self.assertTrue(pending.record_answer(self.path, "modo", "agora"))
        lines = self.answers.read_text().splitlines()
        self.assertEqual([line.split("\t")[0] for line in lines],
                         ["demo-1 scan=revisei", "demo-1 modo=agora"])
        state = pending.read_state(self.path).state
        adm = next(t for t in state["tasks"] if t["name"] == "adm")
        self.assertTrue(pending.runnable(adm))
        self.assertEqual(pending.summary(state)["missing"], 0)

    def test_run_task_uses_the_script_and_the_log_closes_it(self):
        pending.record_answer(self.path, "scan", "revisei")
        pending.record_answer(self.path, "modo", "agora")
        quiet = lambda argv: subprocess.call(argv, stdout=subprocess.DEVNULL)  # noqa: E731
        self.assertEqual(pending.run_task(self.path, "eco", caller=quiet), 0)
        self.assertEqual(pending.run_task(self.path, "adm", caller=quiet), 0)
        state = pending.read_state(self.path).state
        self.assertEqual(pending.summary(state)["ok"], 2)
        self.assertTrue(pending.ready_to_close(state))   # the manual task does not hold it open

    def test_manual_task_is_not_runnable(self):
        state = pending.read_state(self.path).state
        self.assertFalse(pending.runnable(next(t for t in state["tasks"] if t["manual"])))

    def test_plain_text_lists_open_decisions(self):
        text = pending.plain_text(pending.discover(self.dir))
        self.assertIn("Demo", text)
        self.assertLess(text.index("[SECURITY] Scan limpo?"), text.index("Agora?"))
        self.assertNotIn("\x1b", text)
        self.assertEqual(pending.plain_text([]), pending.t("pending.none"))

    def test_main_plain_prints_and_runs_nothing(self):
        old = pending.BASE
        pending.BASE = self.dir
        self.addCleanup(setattr, pending, "BASE", old)
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(pending.main(["--plain"]), 0)
        self.assertIn("Demo", buf.getvalue())
        self.assertFalse(self.log.exists())


GATED = """#!/usr/bin/env bash
exec python3 - "$@" <<'PY'
import sys
sys.path.insert(0, {template!r})
import pendencia
pendencia.LOG = pendencia.Path({log!r})
pendencia.DECISOES = pendencia.Path({answers!r})
from pendencia import Pending
p = Pending("Demo", "demo-1")
p.task("eco", "diz oi", ["true"])
p.decision("revisao", "Revisou o scan?", ["revisei, pode seguir", "parar"],
           recommended="revisei, pode seguir", risk="seguranca", after=["eco"])
p.main()
PY
"""


class GatedFixture(PendingFixture):
    def setUp(self):
        super().setUp()
        self.path.write_text(GATED.format(template=str(TEMPLATE_DIR), log=str(self.log),
                                          answers=str(self.answers)), encoding="utf-8")

    def ok_log(self, ts="2000-01-01T00:00:00Z", code=0):
        with self.log.open("a", encoding="utf-8") as fh:
            fh.write(f"{ts} {'info' if code == 0 else 'error'} demo-1 eco "
                     f"{'ok' if code == 0 else 'falhou'} exit={code}\n")


class GateTest(GatedFixture):
    def test_locked_until_the_task_has_ok_result(self):
        item = pending.read_state(self.path).state["decisions"][0]
        self.assertEqual((item["locked"], item["waiting"]), (True, ["eco"]))
        self.assertFalse(pending.record_answer(self.path, "revisao", "revisei, pode seguir"))
        self.assertFalse(self.answers.exists())           # o script recusou: nada gravado
        self.ok_log()
        state = pending.read_state(self.path).state
        self.assertFalse(state["decisions"][0]["locked"])
        self.assertTrue(pending.record_answer(self.path, "revisao", "revisei, pode seguir"))
        self.assertIsNotNone(pending.read_state(self.path).state["decisions"][0]["answer"])

    def test_failed_result_keeps_it_locked(self):
        self.ok_log(code=1)
        item = pending.read_state(self.path).state["decisions"][0]
        self.assertEqual(item["waiting"], ["eco"])
        self.assertFalse(pending.record_answer(self.path, "revisao", "revisei, pode seguir"))

    def test_locked_decision_counts_as_missing_and_blocks_close(self):
        state = pending.read_state(self.path).state
        self.assertEqual(pending.summary(state)["missing_security"], 1)
        self.assertFalse(pending.ready_to_close(state))


@unittest.skipUnless(pending.textual_available(), "Textual not installed (deps/python.txt)")
class GatedScreenTest(GatedFixture):
    def test_locked_decision_does_not_open_for_answer(self):
        import pending_tui
        app = pending_tui.PendingApp(pending.discover(self.dir), colors=pending_tui.palette())

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.press("enter")                 # list -> detail
                await pilot.pause(0.2)
                await pilot.press("enter")                 # locked decision: refused
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "DetailScreen")

        asyncio.run(drive())
        self.assertFalse(self.answers.exists())


@unittest.skipUnless(pending.textual_available(), "Textual not installed (deps/python.txt)")
class ScreenTest(PendingFixture):
    def test_keyboard_flow(self):
        import pending_tui
        app = pending_tui.PendingApp(pending.discover(self.dir), colors=pending_tui.palette())
        ran = []
        app.execute = lambda path, name: ran.append(name) or 0

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.press("enter")
                await pilot.pause(0.2)
                tabs = app.screen.query_one("TabbedContent")
                self.assertEqual(tabs.active, "decisions")        # open security decision first
                await pilot.press("enter")                         # security decision
                await pilot.pause(0.2)
                await pilot.press("enter")                         # recommended option
                await pilot.pause(0.5)
                await pilot.press("tab")
                await pilot.pause(0.2)
                self.assertEqual(tabs.active, "commands")
                await pilot.press("down", "enter")                 # the admin task
                await pilot.pause(0.2)
                self.assertEqual(type(app.screen).__name__, "ConfirmScreen")
                await pilot.press("escape")                        # cancel: nothing runs
                await pilot.pause(0.2)
                self.assertEqual(ran, [])
                await pilot.press("enter", "enter")                # open again and confirm
                await pilot.pause(0.3)
                await pilot.press("down", "enter")                 # manual task: never runs
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "DetailScreen")

        asyncio.run(drive())
        self.assertEqual([line.split("\t")[0] for line in self.answers.read_text().splitlines()],
                         ["demo-1 scan=revisei"])
        self.assertEqual(ran, ["adm"])

    def test_theme_comes_from_the_tokens(self):
        import pending_tui
        colors = pending_tui.palette()
        self.assertEqual((colors["bad"], colors["warn"], colors["ok"]), ("#d98080", "#d9b26a", "#7fbf7f"))
        theme = pending_tui.brand_theme(colors)
        self.assertEqual((theme.background, theme.accent), (colors["bg"], colors["accent"]))
        self.assertIsNone(pending_tui.brand_theme({}))


if __name__ == "__main__":
    unittest.main()
