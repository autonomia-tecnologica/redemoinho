"""`redemoinho backlog`: estado, rótulos, pager da saída e a tela de teclado."""

import asyncio
import copy
import io
import json
import shutil
import subprocess
import unittest
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_fixtures import (  # noqa: E402
    sessions,
    session_app,
    open_session,
    core,
    DEMO,
    write_spec,
    quiet_call,
    SessionFixture,
)
from redemoinho_cli.features.backlog import command as backlog_cmd  # noqa: E402


class StateTest(SessionFixture):
    def test_log_and_answers_live_next_to_the_file_with_mode_0600(self):
        self.assertTrue(sessions.record_answer(self.path, "modo", "agora"))
        self.assertEqual(sessions.run_task(self.path, "eco", caller=quiet_call, pager=[], rows=0), 0)
        for path in (self.log, self.answers):
            self.assertEqual(oct(path.stat().st_mode & 0o777), "0o600", path)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir() if not p.name.startswith("saida-")),
                         ["decisoes", "sessao-demo-1.json", "sessoes.log"])
        state = sessions.read_state(self.path).state
        self.assertEqual((state["log"], state["decisions_file"]), (str(self.log), str(self.answers)))

    def test_reads_the_real_file_state(self):
        entries = sessions.discover(self.dir)
        self.assertEqual(len(entries), 1)
        entry = entries[0]
        self.assertTrue(entry.readable, entry.problem)
        self.assertEqual((entry.title, entry.session), ("Demo", "demo-1"))
        self.assertEqual(entry.state["summary"], "Resumo curto.")
        self.assertFalse(self.log.exists())        # reading runs nothing and writes nothing

    def test_security_first_and_counters(self):
        state = sessions.read_state(self.path).state
        self.assertEqual([d["key"] for d in sessions.decisions(state)], ["scan", "modo"])
        self.assertEqual(sessions.summary(state),
                         {"missing": 2, "missing_security": 1, "tasks": 2, "ok": 0, "failed": 0})
        self.assertFalse(sessions.ready_to_close(state))

    def test_answer_goes_through_the_engine_and_unblocks(self):
        self.assertTrue(sessions.record_answer(self.path, "scan", "talvez"))       # open, marked in the file
        self.assertTrue(sessions.record_answer(self.path, "scan", "revisei"))
        self.assertTrue(sessions.record_answer(self.path, "modo", "agora"))
        lines = self.answers.read_text().splitlines()
        self.assertEqual([line.split("\t")[0] for line in lines],
                         ["demo-1 scan=talvez", "demo-1 scan=revisei", "demo-1 modo=agora"])
        self.assertTrue(lines[0].endswith("\taberta"))
        self.assertFalse(lines[1].endswith("\taberta"))
        state = sessions.read_state(self.path).state
        adm = next(t for t in state["tasks"] if t["name"] == "adm")
        self.assertTrue(sessions.runnable(adm))
        self.assertEqual(sessions.summary(state)["missing"], 0)

    def test_run_task_runs_the_engine_and_the_log_closes_it(self):
        sessions.record_answer(self.path, "scan", "revisei")
        sessions.record_answer(self.path, "modo", "agora")
        self.assertEqual(sessions.run_task(self.path, "eco", caller=quiet_call, pager=[]), 0)
        self.assertEqual(sessions.run_task(self.path, "adm", caller=quiet_call, pager=[]), 0)
        state = sessions.read_state(self.path).state
        self.assertEqual(sessions.summary(state)["ok"], 2)
        self.assertTrue(sessions.ready_to_close(state))   # the danger task does not hold it open

    def test_a_blocked_task_does_not_run_through_run_task(self):
        self.assertEqual(sessions.run_task(self.path, "adm", caller=self.fail_runner, pager=[]), 3)
        self.assertIn("adm bloqueada exit=3", self.log.read_text())

    def test_an_unknown_task_runs_nothing(self):
        self.assertEqual(sessions.run_task(self.path, "nada", caller=self.fail_runner), 2)

    def test_danger_task_runs_only_after_the_confirmation(self):
        state = sessions.read_state(self.path).state
        task = next(t for t in state["tasks"] if t["name"] == "apagar")
        self.assertTrue(sessions.is_danger(task) and sessions.runnable(task))
        self.assertEqual(sessions.run_task(self.path, "apagar", caller=self.fail_runner, pager=[], rows=0), 4)
        self.assertFalse(self.log.exists())                       # nothing ran, nothing logged
        code = sessions.run_task(self.path, "apagar", caller=quiet_call, pager=[], rows=0, danger=True)
        self.assertEqual(code, 1)                                 # `false` ran
        self.assertIn("apagar falhou saida=saida-demo-1-apagar.txt exit=1", self.log.read_text(encoding="utf-8"))

    def test_plain_text_lists_open_decisions(self):
        text = sessions.plain_text(sessions.discover(self.dir))
        self.assertIn("Demo", text)
        self.assertLess(text.index("[SEGURANÇA] Scan limpo?"), text.index("Agora?"))
        self.assertNotIn("\x1b", text)
        self.assertEqual(sessions.plain_text([]), sessions.t("sessions.none"))

    def test_main_plain_prints_and_runs_nothing(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(backlog_cmd.main(["--plain"]), 0)
        self.assertIn("Demo", buf.getvalue())
        self.assertFalse(self.log.exists())

    def test_check_validates_a_file_and_says_what_is_wrong(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(backlog_cmd.main(["--check", str(self.path)]), 0)
        self.assertIn("2 decisão(ões), 0 revisão(ões), 3 comando(s)", out.getvalue())
        self.assertIn("Ordem da fila: 1. Scan limpo? · 2. Agora? · 3. eco", out.getvalue())
        bad = self.dir / "x.json"
        bad.write_text('{"schema": 2, "title": "x", "session": "a", "tasks": [{"name": "t", "argv": "ls -l"}]}')
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(backlog_cmd.main(["--check", str(bad)]), 1)
            self.assertEqual(backlog_cmd.main(["--check"]), 2)
        self.assertIn("no shell string", err.getvalue())
        self.assertFalse(self.log.exists())




class LabelScreenTest(SessionFixture):
    """The screen shows the label (verb first) and never the session id or the task id alone."""

    def setUp(self):
        super().setUp()
        spec = copy.deepcopy(DEMO)
        spec["tasks"][0]["label"] = "Diz oi ao mundo"
        write_spec(self.path, spec)

    def test_list_hides_the_session_id_and_commands_show_the_label(self):
        from redemoinho_cli.features.backlog.tui import screens as session_tui
        app = session_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await open_session(pilot, app)
                self.assertEqual(type(app.screen).__name__, "DetailScreen")   # one session: opens directly
                head = str(app.screen.query_one("#head").render())
                self.assertIn("Demo", head)
                self.assertNotIn("demo-1", head)                     # the session id is internal
                items = [str(c.query_one("Static").render()) for c in app.screen.query_one("#queue-list").children]
                eco = next(i for i in items if "Diz oi ao mundo" in i)
                self.assertTrue(eco.split("\n")[1].startswith("Diz oi ao mundo"), eco)   # under the queue head

        asyncio.run(drive())

    def test_state_carries_label_and_waiting_labels(self):
        state = sessions.read_state(self.path).state
        eco = next(t for t in state["tasks"] if t["name"] == "eco")
        adm = next(t for t in state["tasks"] if t["name"] == "adm")
        self.assertEqual((eco["label"], adm["label"]), ("Diz oi ao mundo", "adm"))   # no label: the id
        labels = sessions.label_map(sessions.discover(self.dir))
        self.assertEqual(labels[("demo-1", "eco")], "Diz oi ao mundo")




class PagerTest(SessionFixture):
    """Live output and pager choice, without a terminal (the pty test is LiveTerminalTest)."""

    def test_pager_is_pager_env_or_less_when_installed(self):
        which = lambda name: f"/usr/bin/{name}"  # noqa: E731
        self.assertEqual(sessions.pager_argv({}, which), ["less", "-R", "+G"])      # a task output: at its end
        self.assertEqual(sessions.pager_argv({}, which, at_end=False), ["less", "-R"])   # a diff: at the top
        self.assertEqual(sessions.pager_argv({"PAGER": "more -d"}, which), ["more", "-d"])
        self.assertIsNone(sessions.pager_argv({}, lambda name: None))
        self.assertIsNone(sessions.pager_argv({"PAGER": "missing"}, lambda name: None))
        self.assertIsNone(sessions.pager_argv({"PAGER": "'broken"}, which))

    def run_with_output(self, lines, rows, code=3):
        seen = {"page": []}

        def caller(argv, **kwargs):
            seen["caller"] = (argv, kwargs)
            body = "".join(f"linha {i}\r\n" for i in range(lines))
            Path(argv[-1]).write_text(f"Script started on x [COMMAND=\"y\"]\n{body}\n"
                                      f"Script done on x [COMMAND_EXIT_CODE=\"{code}\"]\n",
                                      encoding="utf-8")
            return code

        def page(argv):
            seen["page"].append(argv)
            return 1  # the pager quits with its own code

        result = sessions.run_task(self.path, "eco", caller=caller, page=page, pager=["less", "-R"],
                                  rows=rows)
        return result, seen

    def test_long_output_opens_the_pager_and_keeps_the_tasks_code(self):
        code, seen = self.run_with_output(lines=200, rows=24)
        self.assertEqual(code, 3)
        shown = seen["page"][0][-1]
        self.assertEqual(seen["page"], [["less", "-R", shown]])
        self.assertEqual(seen["caller"][1], {"cwd": None})   # stdin and stdout stay on the terminal
        self.assertFalse(Path(shown).exists())           # the cleaned copy is removed
        self.assertEqual(list(self.dir.glob(".saida-*")), [])   # and so is the typescript

    def test_output_that_fits_opens_no_pager(self):
        code, seen = self.run_with_output(lines=24, rows=24, code=0)
        self.assertEqual((code, seen["page"]), (0, []))

    def test_output_lines_skip_the_script_header_and_footer(self):
        typescript = self.dir / "ts"
        typescript.write_text("Script started on a\noi\r\n\nScript done on b\n", encoding="utf-8")
        self.assertEqual(sessions.output_lines(typescript), 1)
        self.assertEqual(sessions.output_lines(self.dir / "missing"), 0)

    def test_pager_text_keeps_only_the_last_version_of_a_progress_line(self):
        raw = ("Script started on x\n"
               "Counting objects:   1% (4/321)\rCounting objects:  50% (161/321)\r"
               "Counting objects: 100% (321/321), done.\r\nWriting objects: done\r\n"
               "Script done on y\n")
        self.assertEqual(sessions.pager_text(raw),
                         "Counting objects: 100% (321/321), done.\nWriting objects: done")
        self.assertNotIn("\r", sessions.pager_text(raw))

    def test_pager_text_drops_escapes_that_are_not_colors_and_keeps_colors(self):
        raw = "\x1b[31mvermelho\x1b[0m\r\n\x1b[Kremote: pronto\x1b[K\r\n\x1b]0;titulo\x07fim\r\n"
        self.assertEqual(sessions.pager_text(raw), "\x1b[31mvermelho\x1b[0m\nremote: pronto\nfim")

    def test_progress_updates_do_not_count_as_lines_nor_open_the_pager(self):
        typescript = self.dir / "ts"
        body = "".join(f"Counting objects: {i}% ({i}/100)\r" for i in range(100))
        typescript.write_bytes(f"Script started on a\n{body}done\r\n\nScript done on b\n".encode())
        self.assertEqual(sessions.output_lines(typescript), 1)          # one line, not 100
        self.assertEqual(core.read_typescript(self.dir / "missing"), "")

    def test_a_push_like_output_that_fits_after_cleaning_opens_no_pager(self):
        seen = {"page": []}

        def caller(argv, **kwargs):
            progress = "".join(f"Counting objects: {i}% ({i}/321)\r" for i in range(321))
            Path(argv[-1]).write_bytes(f"Script started on x\n{progress}done\r\n\nScript done on y\n".encode())
            return 0

        sessions.run_task(self.path, "eco", caller=caller, page=lambda a: seen["page"].append(a) or 0,
                         pager=["less", "-R"], rows=24)
        self.assertEqual(seen["page"], [])               # 321 updates are one line: it fits

    def test_task_label_falls_back_to_the_id(self):
        self.assertEqual(sessions.task_label({"name": "eco", "label": "Diz oi"}), "Diz oi")
        self.assertEqual(sessions.task_label({"name": "eco"}), "eco")
        state = {"tasks": [{"name": "a", "label": "Roda a", "result": {"ok": False}},
                           {"name": "b", "result": {"ok": False}},
                           {"name": "c", "label": "Roda c", "tolerate_failure": True, "result": {"ok": False}}]}
        self.assertEqual(sessions.failed_labels(state), ["Roda a", "b"])    # tolerated failure does not count

    def test_admin_runs_live_without_pager(self):
        calls = []
        caller = lambda argv, **kw: calls.append((argv, kw)) or 0  # noqa: E731
        page = lambda argv: calls.append(("page", argv)) or 0  # noqa: E731
        sessions.record_answer(self.path, "scan", "revisei")
        sessions.run_task(self.path, "adm", caller=caller, page=page, pager=["less"], admin=True,
                         rows=0)
        self.assertEqual([c[0][:3] for c in calls], [["script", "-qfe", "-c"]])   # live, never paged

    def test_no_pager_still_runs_live_under_script(self):
        calls = []
        caller = lambda argv, **kw: calls.append(argv) or 0  # noqa: E731
        sessions.run_task(self.path, "eco", caller=caller, page=None, pager=[], rows=0)
        self.assertEqual(calls[0][:3], ["script", "-qfe", "-c"])

    @unittest.skipUnless(shutil.which("script"), "util-linux script is not installed")
    def test_real_task_output_reaches_the_pager_with_its_exit_code(self):
        # A demo file with one failing task; log and answers live next to it.
        spec = json.loads(self.path.read_text(encoding="utf-8"))
        spec["tasks"][0] = {"name": "falha", "description": "sai com 3", "argv": ["sh", "-c", "echo oi; exit 3"]}
        write_spec(self.path, spec)
        shown = []
        quiet = lambda argv, **kw: subprocess.call(argv, stdin=subprocess.DEVNULL,  # noqa: E731
                                                   stdout=subprocess.DEVNULL, **kw)
        code = sessions.run_task(self.path, "falha", caller=quiet, page=lambda argv: shown.append(
            Path(argv[-1]).read_text(encoding="utf-8", errors="replace")) or 0, pager=["cat"], rows=0)
        self.assertEqual(code, 3)
        self.assertIn("oi", shown[0])
        self.assertNotIn("COMMAND_EXIT_CODE", shown[0])      # the script footer stays out of the pager
        self.assertNotIn("Script started", shown[0])
        self.assertIn("exit=3", self.log.read_text(encoding="utf-8"))


@unittest.skipUnless(sessions.textual_available(), "Textual not installed (deps/arch/core.txt)")


class ScreenTest(SessionFixture):
    def test_keyboard_flow(self):
        from redemoinho_cli.features.backlog.tui import screens as session_tui
        write_spec(self.path, {"schema": 3, "title": "Demo", "session": "demo-1", "queue": [
            {"kind": "decision", "key": "scan", "question": "Scan limpo?",
             "options": ["revisei", "parar"], "recommended": "revisei", "risk": "seguranca",
             "consequence": "Sem revisar, segredo entra."},
            {"kind": "command", "name": "adm", "label": "Adm", "argv": ["true"], "admin": True,
             "needs": "scan=revisei"},
            {"kind": "command", "name": "apagar", "label": "Apagar", "argv": ["false"], "danger": True}]})
        app = session_app()
        ran = []

        def execute(path, name, admin=False, danger=False):
            ran.append((name, danger))
            with self.log.open("a", encoding="utf-8") as fh:
                fh.write(f"2000-01-01T00:00:00Z info demo-1 {name} ok exit=0\n")
            return 0

        app.execute = execute

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await open_session(pilot, app)
                tabs = app.screen.query_one("TabbedContent")
                self.assertEqual(tabs.active, "summary")          # the session opens on its summary
                await pilot.press("tab")                          # to the queue
                await pilot.pause(0.2)
                self.assertEqual(tabs.active, "queue")            # the security decision comes first
                await pilot.press("enter")                         # security decision
                await pilot.pause(0.2)
                await pilot.press("enter")                         # recommended option
                await pilot.pause(0.5)
                self.assertEqual(tabs.active, "queue")
                self.assertEqual(app.screen.queue[app.screen.query_one("#queue-list").index]["id"], "adm")
                await pilot.press("enter")                         # the admin task, already selected by the focus
                await pilot.pause(0.2)
                self.assertEqual(type(app.screen).__name__, "ConfirmScreen")
                await pilot.press("escape")                        # cancel: nothing runs
                await pilot.pause(0.2)
                self.assertEqual(ran, [])
                await pilot.press("enter", "enter")                # open again and confirm
                await pilot.pause(0.3)
                await pilot.press("down", "enter")                 # danger task: red popup
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "DangerScreen")
                popup = app.screen
                text = " ".join(str(w.render()) for w in popup.query("Label, Static"))
                self.assertIn("$ false", text)                     # the whole command
                self.assertIn("Irreversível", text)
                self.assertEqual(str(popup.query_one("#danger").styles.background.hex).lower(),
                                 session_tui.brand_palette()["bad"].lower())
                self.assertEqual(str(popup.query_one("#danger").styles.color.hex).lower(), "#061b31")
                await pilot.press("enter")                         # a single Enter never runs
                await pilot.pause(0.2)
                await pilot.press(*"sim", "enter")                 # any other word: nothing runs
                await pilot.pause(0.2)
                self.assertEqual(type(app.screen).__name__, "DangerScreen")
                self.assertEqual(ran, [("adm", False)])
                await pilot.press("escape")                        # cancel
                await pilot.pause(0.2)
                self.assertEqual(type(app.screen).__name__, "DetailScreen")
                await pilot.press("enter")
                await pilot.pause(0.3)
                await pilot.press(*"confirmar", "enter")           # deliberate confirmation
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "DetailScreen")

        asyncio.run(drive())
        self.assertEqual([line.split("\t")[0] for line in self.answers.read_text().splitlines()],
                         ["demo-1 scan=revisei"])
        self.assertEqual(ran, [("adm", False), ("apagar", True)])

    def test_theme_comes_from_the_tokens(self):
        from redemoinho_cli.features.backlog.tui import screens as session_tui
        colors = session_tui.palette()
        self.assertEqual((colors["bad"], colors["warn"], colors["ok"]), ("#d98080", "#d9b26a", "#7fbf7f"))
        theme = session_tui.brand_theme(colors)
        self.assertEqual((theme.background, theme.accent), (colors["bg"], colors["accent"]))
        self.assertIsNone(session_tui.brand_theme({}))

    def test_backlog_and_session_screens_use_the_brand_colors(self):
        from redemoinho_cli.features.backlog.tui import app as backlog_tui
        from redemoinho_cli.features.backlog.tui import screens as session_tui
        from redemoinho_cli.base import colors as cli_colors
        app = backlog_tui.BacklogApp([])
        scheme = cli_colors.PALETTES["dark"]
        self.assertEqual(app.st.c, session_tui.brand_palette())
        for name in ("brand", "text", "muted", "ok", "warn", "error"):
            self.assertEqual(app.st.c[name], scheme[name])
        self.assertEqual(app.st.c["bad"], scheme["error"])
        self.assertEqual(app.st.c["bg"], session_tui.palette()["bg"])


if __name__ == "__main__":
    unittest.main()
