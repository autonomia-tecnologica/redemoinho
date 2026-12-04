"""`redemoinho pending` (src/pending.py, src/pending_tui.py): state, trust and the screen, no terminal.

The pending scripts here use the repo template and the real wrapper (PENDING_DIR = the script's
folder), inside a temporary folder that stands in for `pending/` (mode 0700, files 0600), so
nothing touches the real one. The screen test runs only when Textual is installed.
"""
import asyncio
import io
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent.parent
sys.path.insert(0, str(ROOT / "src"))
import pending  # noqa: E402

TEMPLATE_DIR = REPO / "docs" / "harness"

SCRIPT = """#!/usr/bin/env bash
export PENDING_DIR=$(cd "$(dirname "$0")" && pwd)
exec python3 - "$@" <<'PY'
import sys
sys.path.insert(0, {template!r})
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
        self.dir = Path(self._tmp.name).resolve() / "pending"
        self.dir.mkdir(mode=0o700)
        old = pending.BASE
        pending.BASE = self.dir
        self.addCleanup(setattr, pending, "BASE", old)
        self.log, self.answers = self.dir / "pendencia.log", self.dir / "pendencia.decisoes"
        self.path = self.dir / "pendencia-demo-1.sh"
        self.path.write_text(SCRIPT.format(template=str(TEMPLATE_DIR)), encoding="utf-8")
        self.path.chmod(0o600)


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


class FolderTest(PendingFixture):
    """`pending/` itself: mode 0700, the person's, no symlink; only files directly inside it."""

    def main_plain(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = pending.main(["--plain"])
        return code, out.getvalue(), err.getvalue()

    def test_good_folder_has_no_problem(self):
        self.assertIsNone(pending.folder_problem())
        self.assertIsNone(pending.folder_problem(self.dir.parent / "missing"))   # created on demand
        self.assertEqual(pending.discover(self.dir.parent / "missing"), [])

    def test_wrong_mode_is_refused_and_says_how_to_fix(self):
        for mode in (0o755, 0o770, 0o750, 0o711):
            self.dir.chmod(mode)
            self.assertIn(f"chmod 700 {self.dir}", pending.folder_problem())
            self.assertFalse(pending.trusted(self.path))
            self.assertEqual(pending.discover(), [])
            self.assertEqual(pending.run_task(self.path, "eco", caller=self.fail_runner), 126)
            self.assertFalse(pending.record_answer(self.path, "modo", "agora",
                                                   runner=self.fail_runner))
        code, out, err = self.main_plain()
        self.assertEqual((code, out), (1, ""))
        self.assertIn("0711", err)
        self.assertFalse(self.log.exists())
        self.dir.chmod(0o700)
        self.assertTrue(pending.trusted(self.path))

    def test_symlinked_folder_is_refused(self):
        link = self.dir.parent / "link"
        link.symlink_to(self.dir, target_is_directory=True)
        self.assertIn("symlink", pending.folder_problem(link))
        self.assertEqual(pending.discover(link), [])
        self.assertFalse(pending.trusted(link / self.path.name, base=link))
        pending.BASE = link
        self.assertEqual(self.main_plain()[0], 1)

    def test_symlink_higher_in_the_path_is_refused(self):
        real = self.dir.parent / "real"
        real.mkdir()
        (real / "pending").mkdir(mode=0o700)
        target = real / "pending" / self.path.name
        target.write_text(self.path.read_text(encoding="utf-8"), encoding="utf-8")
        target.chmod(0o600)
        hop = self.dir.parent / "hop"
        hop.symlink_to(real, target_is_directory=True)
        self.assertIsNotNone(pending.folder_problem(hop / "pending"))
        self.assertFalse(pending.trusted(hop / "pending" / self.path.name, base=hop / "pending"))

    def test_folder_of_another_owner_is_refused(self):
        problem = pending.folder_problem(uid=os.getuid() + 1)
        self.assertIn("não é sua", problem)
        self.assertFalse(pending.trusted(self.path, uid=os.getuid() + 1))

    def test_file_writable_by_group_or_others_is_refused(self):
        for mode in (0o620, 0o602, 0o666):
            self.path.chmod(mode)
            self.assertFalse(pending.trusted(self.path))
            self.assertEqual(pending.read_state(self.path, runner=self.fail_runner).problem,
                             "pending.problem.untrusted")

    def test_file_outside_pending_is_never_read_nor_run(self):
        outside = self.dir.parent / self.path.name
        outside.write_text(self.path.read_text(encoding="utf-8"), encoding="utf-8")
        outside.chmod(0o600)
        self.assertFalse(pending.trusted(outside))
        self.assertEqual(pending.read_state(outside, runner=self.fail_runner).problem,
                         "pending.problem.outside")
        self.assertEqual(pending.run_task(outside, "eco", caller=self.fail_runner), 126)
        self.assertFalse(pending.record_answer(outside, "modo", "agora", runner=self.fail_runner))
        nested = self.dir / "sub"
        nested.mkdir(mode=0o700)
        (nested / self.path.name).write_text("x", encoding="utf-8")
        self.assertFalse(pending.trusted(nested / self.path.name))
        self.assertEqual([e.path.name for e in pending.discover()], [self.path.name])

    def test_directory_named_like_a_pending_file_is_refused(self):
        fake = self.dir / "pendencia-fake.sh"
        fake.mkdir(mode=0o700)
        self.assertFalse(pending.trusted(fake))

    def fail_runner(self, *_a, **_k):
        raise AssertionError("must not run the script")


class StateTest(PendingFixture):
    def test_log_and_answers_live_next_to_the_script_with_mode_0600(self):
        self.assertTrue(pending.record_answer(self.path, "modo", "agora"))
        quiet = lambda argv, **kw: subprocess.call(argv, stdin=subprocess.DEVNULL,  # noqa: E731
                                                   stdout=subprocess.DEVNULL)
        self.assertEqual(pending.run_task(self.path, "eco", caller=quiet, pager=[], rows=0), 0)
        for path in (self.log, self.answers):
            self.assertEqual(oct(path.stat().st_mode & 0o777), "0o600", path)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()),
                         ["pendencia-demo-1.sh", "pendencia.decisoes", "pendencia.log"])
        state = pending.read_state(self.path).state
        self.assertEqual((state["log"], state["decisions_file"]), (str(self.log), str(self.answers)))

    def test_script_without_pending_dir_refuses(self):
        env = {k: v for k, v in os.environ.items() if k != "PENDING_DIR"}
        script = self.path.read_text(encoding="utf-8").replace(
            'export PENDING_DIR=$(cd "$(dirname "$0")" && pwd)\n', "")
        result = subprocess.run(["bash", "-c", script, "x", "--json"], capture_output=True,
                                text=True, env=env, timeout=30)
        self.assertEqual(result.returncode, 2)
        self.assertIn("PENDING_DIR", result.stderr)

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
        quiet = lambda argv, **kw: subprocess.call(argv, stdout=subprocess.DEVNULL)  # noqa: E731
        self.assertEqual(pending.run_task(self.path, "eco", caller=quiet, pager=[]), 0)
        self.assertEqual(pending.run_task(self.path, "adm", caller=quiet, pager=[]), 0)
        state = pending.read_state(self.path).state
        self.assertEqual(pending.summary(state)["ok"], 2)
        self.assertTrue(pending.ready_to_close(state))   # the manual task does not hold it open

    def test_manual_is_the_danger_alias_and_runs_after_the_popup(self):
        state = pending.read_state(self.path).state
        task = next(t for t in state["tasks"] if t["name"] == "apagar")
        self.assertTrue(task["danger"] and pending.is_danger(task) and pending.runnable(task))

    def test_manual_from_an_older_template_is_never_run(self):
        self.assertFalse(pending.runnable({"name": "x", "manual": True, "blocked": False}))

    def test_danger_run_tells_the_script_it_was_confirmed(self):
        seen = []
        caller = lambda argv, **kw: seen.append(kw) or 0  # noqa: E731
        pending.run_task(self.path, "apagar", caller=caller, pager=[], rows=0, danger=True)
        self.assertEqual(seen[0]["env"][pending.CONFIRMED_ENV], "apagar")
        pending.run_task(self.path, "eco", caller=caller, pager=[], rows=0)
        self.assertNotIn("env", seen[1])

    def test_danger_task_without_confirmation_does_not_run(self):
        # No terminal (new session): the script cannot ask, so it cancels and logs nothing.
        result = subprocess.run(["bash", str(self.path), "apagar"], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, start_new_session=True, timeout=30,
                                env={k: v for k, v in os.environ.items() if k != pending.CONFIRMED_ENV})
        self.assertEqual(result.returncode, 4, result.stdout + result.stderr)
        self.assertIn("PERIGO", result.stdout)
        self.assertFalse(self.log.exists())
        env = {**os.environ, pending.CONFIRMED_ENV: "apagar"}
        result = subprocess.run(["bash", str(self.path), "apagar"], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, start_new_session=True, timeout=30,
                                env=env)
        self.assertEqual(result.returncode, 1)                    # `false` ran
        self.assertIn("apagar falhou saida=saida-demo-1-apagar.txt exit=1", self.log.read_text(encoding="utf-8"))

    def test_plain_text_lists_open_decisions(self):
        text = pending.plain_text(pending.discover(self.dir))
        self.assertIn("Demo", text)
        self.assertLess(text.index("[SEGURANÇA] Scan limpo?"), text.index("Agora?"))
        self.assertNotIn("\x1b", text)
        self.assertEqual(pending.plain_text([]), pending.t("pending.none"))

    def test_main_plain_prints_and_runs_nothing(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(pending.main(["--plain"]), 0)
        self.assertIn("Demo", buf.getvalue())
        self.assertFalse(self.log.exists())


GATED = """#!/usr/bin/env bash
export PENDING_DIR=$(cd "$(dirname "$0")" && pwd)
exec python3 - "$@" <<'PY'
import sys
sys.path.insert(0, {template!r})
from pendencia import Pending
p = Pending("Demo", "demo-1")
p.task("eco", "diz oi", ["true"])
p.decision("revisao", "Revisou o scan?", ["revisei, pode seguir", "parar"],
           recommended="revisei, pode seguir", risk="seguranca", after=["eco"])
p.main()
PY
"""


ALTERNATIVES = """#!/usr/bin/env bash
export PENDING_DIR=$(cd "$(dirname "$0")" && pwd)
exec python3 - "$@" <<'PY'
import sys
sys.path.insert(0, {template!r})
from pendencia import Pending
p = Pending("Alternativas", "alt-1")
p.decision("destino", "Onde fica?", ["nas", "github"], recommended="nas")
p.task("para_nas", "vai para o NAS", ["true"], needs="destino=nas", label="Envia ao NAS")
p.task("para_github", "vai para o GitHub", ["true"], needs="destino=github", label="Envia ao GitHub")
p.main()
PY
"""


class DiscardedTest(PendingFixture):
    """A task that waits for an option the person did not pick is hidden and does not block closing."""

    def setUp(self):
        super().setUp()
        self.path.write_text(ALTERNATIVES.format(template=str(TEMPLATE_DIR)), encoding="utf-8")

    def names(self, tasks):
        return [task["name"] for task in tasks]

    def test_both_alternatives_stay_until_the_decision_is_answered(self):
        state = pending.read_state(self.path).state
        self.assertEqual(self.names(pending.live_tasks(state)), ["para_nas", "para_github"])
        self.assertEqual(pending.summary(state)["tasks"], 2)
        self.assertFalse(pending.ready_to_close(state))

    def test_the_other_alternative_is_discarded_and_the_pending_can_close(self):
        self.assertTrue(pending.record_answer(self.path, "destino", "nas"))
        state = pending.read_state(self.path).state
        github = next(t for t in state["tasks"] if t["name"] == "para_github")
        self.assertTrue(pending.discarded(state, github))
        self.assertEqual(self.names(pending.live_tasks(state)), ["para_nas"])
        self.assertEqual(pending.summary(state)["tasks"], 1)          # the discarded one is not a task left
        self.assertFalse(pending.ready_to_close(state))               # the picked one still has to run
        subprocess.run(["bash", str(self.path), "para_nas"], capture_output=True, check=True)
        self.assertTrue(pending.ready_to_close(pending.read_state(self.path).state))

    @unittest.skipUnless(pending.textual_available(), "Textual not installed (deps/python.txt)")
    def test_screen_lists_only_the_picked_alternative(self):
        import pending_tui
        self.assertTrue(pending.record_answer(self.path, "destino", "nas"))
        app = pending_tui.PendingApp(pending.discover(self.dir), colors=pending_tui.palette())

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.press("enter")
                await pilot.pause(0.3)
                await pilot.press("tab", "tab")                       # decisions -> commands
                await pilot.pause(0.3)
                items = [str(c.query_one("Static").render()) for c in app.screen.query_one("#task-list").children]
                self.assertEqual(len(items), 1)
                self.assertTrue(items[0].startswith("Envia ao NAS"), items)

        asyncio.run(drive())


class PagerTest(PendingFixture):
    """Live output and pager choice, without a terminal (the pty test is LiveTerminalTest)."""

    def test_pager_is_pager_env_or_less_when_installed(self):
        which = lambda name: f"/usr/bin/{name}"  # noqa: E731
        self.assertEqual(pending.pager_argv({}, which), ["less", "-R"])
        self.assertEqual(pending.pager_argv({"PAGER": "more -d"}, which), ["more", "-d"])
        self.assertIsNone(pending.pager_argv({}, lambda name: None))
        self.assertIsNone(pending.pager_argv({"PAGER": "missing"}, lambda name: None))
        self.assertIsNone(pending.pager_argv({"PAGER": "'broken"}, which))

    def test_script_command_keeps_the_task_argv_and_exit_code(self):
        cmd = ["bash", "pending/pendencia-demo.sh", "lista"]
        argv = pending.script_command(cmd, "/tmp/out")
        self.assertEqual(argv[:3], ["script", "-qfe", "-c"])
        self.assertEqual(argv[3], shlex.join(cmd))
        self.assertEqual(argv[4], "/tmp/out")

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

        result = pending.run_task(self.path, "eco", caller=caller, page=page, pager=["less", "-R"],
                                  rows=rows)
        return result, seen

    def test_long_output_opens_the_pager_and_keeps_the_tasks_code(self):
        code, seen = self.run_with_output(lines=200, rows=24)
        self.assertEqual(code, 3)
        shown = seen["page"][0][-1]
        self.assertEqual(seen["page"], [["less", "-R", shown]])
        self.assertEqual(seen["caller"][1], {})          # stdin and stdout stay on the terminal
        self.assertFalse(Path(shown).exists())           # the cleaned copy is removed
        self.assertEqual(list(self.dir.glob(".saida-*")), [])   # and so is the typescript

    def test_output_that_fits_opens_no_pager(self):
        code, seen = self.run_with_output(lines=24, rows=24, code=0)
        self.assertEqual((code, seen["page"]), (0, []))

    def test_output_lines_skip_the_script_header_and_footer(self):
        typescript = self.dir / "ts"
        typescript.write_text("Script started on a\noi\r\n\nScript done on b\n", encoding="utf-8")
        self.assertEqual(pending.output_lines(typescript), 1)
        self.assertEqual(pending.output_lines(self.dir / "missing"), 0)

    def test_pager_text_keeps_only_the_last_version_of_a_progress_line(self):
        raw = ("Script started on x\n"
               "Counting objects:   1% (4/321)\rCounting objects:  50% (161/321)\r"
               "Counting objects: 100% (321/321), done.\r\nWriting objects: done\r\n"
               "Script done on y\n")
        self.assertEqual(pending.pager_text(raw),
                         "Counting objects: 100% (321/321), done.\nWriting objects: done")
        self.assertNotIn("\r", pending.pager_text(raw))

    def test_pager_text_drops_escapes_that_are_not_colors_and_keeps_colors(self):
        raw = "\x1b[31mvermelho\x1b[0m\r\n\x1b[Kremote: pronto\x1b[K\r\n\x1b]0;titulo\x07fim\r\n"
        self.assertEqual(pending.pager_text(raw), "\x1b[31mvermelho\x1b[0m\nremote: pronto\nfim")

    def test_progress_updates_do_not_count_as_lines_nor_open_the_pager(self):
        typescript = self.dir / "ts"
        body = "".join(f"Counting objects: {i}% ({i}/100)\r" for i in range(100))
        typescript.write_bytes(f"Script started on a\n{body}done\r\n\nScript done on b\n".encode())
        self.assertEqual(pending.output_lines(typescript), 1)          # one line, not 100
        self.assertEqual(pending.read_typescript(self.dir / "missing"), "")

    def test_a_push_like_output_that_fits_after_cleaning_opens_no_pager(self):
        seen = {"page": []}

        def caller(argv, **kwargs):
            progress = "".join(f"Counting objects: {i}% ({i}/321)\r" for i in range(321))
            Path(argv[-1]).write_bytes(f"Script started on x\n{progress}done\r\n\nScript done on y\n".encode())
            return 0

        pending.run_task(self.path, "eco", caller=caller, page=lambda a: seen["page"].append(a) or 0,
                         pager=["less", "-R"], rows=24)
        self.assertEqual(seen["page"], [])               # 321 updates are one line: it fits

    def test_task_label_falls_back_to_the_id(self):
        self.assertEqual(pending.task_label({"name": "eco", "label": "Diz oi"}), "Diz oi")
        self.assertEqual(pending.task_label({"name": "eco"}), "eco")
        state = {"tasks": [{"name": "a", "label": "Roda a", "result": {"ok": False}},
                           {"name": "b", "result": {"ok": False}},
                           {"name": "c", "label": "Roda c", "tolerate_failure": True, "result": {"ok": False}}]}
        self.assertEqual(pending.failed_labels(state), ["Roda a", "b"])    # tolerated failure does not count

    def test_admin_runs_live_without_pager(self):
        calls = []
        caller = lambda argv, **kw: calls.append((argv, kw)) or 0  # noqa: E731
        page = lambda argv: calls.append(("page", argv)) or 0  # noqa: E731
        pending.run_task(self.path, "adm", caller=caller, page=page, pager=["less"], admin=True,
                         rows=0)
        self.assertEqual(calls, [(pending._script(self.path, "adm"), {})])

    def test_no_pager_still_runs_live_under_script(self):
        calls = []
        caller = lambda argv, **kw: calls.append(argv) or 0  # noqa: E731
        pending.run_task(self.path, "eco", caller=caller, page=None, pager=[], rows=0)
        self.assertEqual(calls[0][:3], ["script", "-qfe", "-c"])

    @unittest.skipUnless(shutil.which("script"), "util-linux script is not installed")
    def test_real_task_output_reaches_the_pager_with_its_exit_code(self):
        # A demo script with one failing task; log and answers live next to it (PENDING_DIR).
        fail = SCRIPT.replace('p.task("eco", "diz oi", ["true"])',
                              'p.task("falha", "sai com 3", ["sh", "-c", "echo oi; exit 3"])')
        self.path.write_text(fail.format(template=str(TEMPLATE_DIR)), encoding="utf-8")
        shown = []
        quiet = lambda argv, **kw: subprocess.call(argv, stdin=subprocess.DEVNULL,  # noqa: E731
                                                   stdout=subprocess.DEVNULL)
        code = pending.run_task(self.path, "falha", caller=quiet, page=lambda argv: shown.append(
            Path(argv[-1]).read_text(encoding="utf-8", errors="replace")) or 0, pager=["cat"], rows=0)
        self.assertEqual(code, 3)
        self.assertIn("oi", shown[0])
        self.assertNotIn("COMMAND_EXIT_CODE", shown[0])      # the script footer stays out of the pager
        self.assertNotIn("Script started", shown[0])
        self.assertIn("exit=3", self.log.read_text(encoding="utf-8"))


class GatedFixture(PendingFixture):
    def setUp(self):
        super().setUp()
        self.path.write_text(GATED.format(template=str(TEMPLATE_DIR)), encoding="utf-8")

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


class FollowTest(GatedFixture):
    def test_fingerprint_changes_with_the_log_and_skips_the_running_typescript(self):
        before = pending.fingerprint(self.dir)
        self.assertEqual(pending.fingerprint(self.dir), before)
        (self.dir / ".saida-x.out").write_text("tmp")
        self.assertEqual(pending.fingerprint(self.dir), before)
        self.ok_log()
        self.assertNotEqual(pending.fingerprint(self.dir), before)
        self.assertEqual(pending.fingerprint(self.dir / "nao-existe"), ())

    def test_failures_name_the_failed_task_with_its_time(self):
        self.assertEqual(pending.failures(pending.discover(self.dir)), set())
        self.ok_log(ts="2000-01-01T00:00:00Z", code=1)
        entries = pending.discover(self.dir)
        self.assertEqual(pending.failures(entries), {("demo-1", "eco", "2000-01-01T00:00:00Z")})
        self.assertEqual(pending.failed_tasks(entries[0].state), ["eco"])
        self.ok_log(ts="2000-01-01T00:00:05Z", code=0)                 # ran again and passed
        self.assertEqual(pending.failures(pending.discover(self.dir)), set())


@unittest.skipUnless(pending.textual_available(), "Textual not installed (deps/python.txt)")
class FollowScreenTest(GatedFixture):
    def setUp(self):
        super().setUp()
        import pending_tui
        self.tui = pending_tui
        self.addCleanup(setattr, pending_tui, "POLL_SECONDS", pending_tui.POLL_SECONDS)
        pending_tui.POLL_SECONDS = 0.1
        self.notes = []

    def make_app(self):
        app = self.tui.PendingApp(pending.discover(self.dir), colors=self.tui.palette())
        app.notify = lambda message, **kw: self.notes.append((str(message), kw.get("severity")))
        return app

    def test_a_failure_goes_back_to_the_list_and_keeps_the_decision_locked(self):
        app = self.make_app()

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.press("enter")
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "DetailScreen")
                self.ok_log(code=1)                                # a task failed in another terminal
                await pilot.pause(0.8)
                self.assertEqual(type(app.screen).__name__, "ListScreen")
                self.assertTrue(any("eco" in m and sev == "error" for m, sev in self.notes))
                row = str(app.screen.query_one("#entries").children[0].query_one("Static").render())
                self.assertIn("Falhou: eco", row)
                await pilot.press("enter")                         # open again: still locked
                await pilot.pause(0.3)
                text = str(app.screen.query_one("#decision-list").children[0].query_one("Static").render())
                self.assertIn("travada: eco falhou", text)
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


@unittest.skipUnless(pending.textual_available(), "Textual not installed (deps/python.txt)")
class LabelScreenTest(PendingFixture):
    """The screen shows the label (verb first) and never the session id or the task id alone."""

    def setUp(self):
        super().setUp()
        text = SCRIPT.replace('p.task("eco", "diz oi", ["true"])',
                              'p.task("eco", "diz oi", ["true"], label="Diz oi ao mundo")')
        self.path.write_text(text.format(template=str(TEMPLATE_DIR)), encoding="utf-8")

    def test_list_hides_the_session_id_and_commands_show_the_label(self):
        import pending_tui
        app = pending_tui.PendingApp(pending.discover(self.dir), colors=pending_tui.palette())

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                row = str(app.screen.query_one("#entries").children[0].query_one("Static").render())
                self.assertIn("Demo", row)
                self.assertNotIn("demo-1", row)                      # the session id is internal
                await pilot.press("enter")
                await pilot.pause(0.3)
                await pilot.press("tab")
                await pilot.pause(0.3)
                item = str(app.screen.query_one("#task-list").children[0].query_one("Static").render())
                self.assertTrue(item.startswith("Diz oi ao mundo"), item)

        asyncio.run(drive())

    def test_state_carries_label_and_waiting_labels(self):
        state = pending.read_state(self.path).state
        eco = next(t for t in state["tasks"] if t["name"] == "eco")
        adm = next(t for t in state["tasks"] if t["name"] == "adm")
        self.assertEqual((eco["label"], adm["label"]), ("Diz oi ao mundo", "adm"))   # no label: the id
        labels = pending.label_map(pending.discover(self.dir))
        self.assertEqual(labels[("demo-1", "eco")], "Diz oi ao mundo")


@unittest.skipUnless(pending.textual_available(), "Textual not installed (deps/python.txt)")
class ScreenTest(PendingFixture):
    def test_keyboard_flow(self):
        import pending_tui
        app = pending_tui.PendingApp(pending.discover(self.dir), colors=pending_tui.palette())
        ran = []
        app.execute = lambda path, name, admin=False, danger=False: ran.append((name, danger)) or 0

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
                await pilot.press("down", "enter")                 # danger task: red popup
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "DangerScreen")
                popup = app.screen
                text = " ".join(str(w.render()) for w in popup.query("Label, Static"))
                self.assertIn("$ false", text)                     # the whole command
                self.assertIn("Irreversível", text)
                self.assertEqual(str(popup.query_one("#danger").styles.background.hex).lower(),
                                 "#d98080")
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
        import pending_tui
        colors = pending_tui.palette()
        self.assertEqual((colors["bad"], colors["warn"], colors["ok"]), ("#d98080", "#d9b26a", "#7fbf7f"))
        theme = pending_tui.brand_theme(colors)
        self.assertEqual((theme.background, theme.accent), (colors["bg"], colors["accent"]))
        self.assertIsNone(pending_tui.brand_theme({}))


if __name__ == "__main__":
    unittest.main()
