"""Spaces (redemoinho_cli/features/backlog/spaces.py), the command line (redemoinho_cli/features/backlog/command.py) and the session discard.

A temporary checkout stands in for the real one: its `backlog/`, its `instance/repos/` with fake own
repos, and a third-party folder that must never be read.
"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_fixtures import DEMO, write_spec  # noqa: E402
from redemoinho_cli.features.backlog import command as backlog_cmd  # noqa: E402
from redemoinho_cli.features.backlog import view  # noqa: E402
from redemoinho_cli.features.backlog import model as sessions  # noqa: E402
from redemoinho_cli.features.backlog import runner as core  # noqa: E402
from redemoinho_cli.features.backlog import wait as session_wait  # noqa: E402
from redemoinho_cli.features.backlog import spaces  # noqa: E402


class Checkout(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "redemoinho"
        self.root.mkdir()
        old = sessions.BASE
        sessions.BASE = self.root / "backlog"
        self.addCleanup(setattr, sessions, "BASE", old)
        sessions.BASE.mkdir(mode=0o700)
        repos = self.root / "instance" / "repos"
        for name in ("site", "outro"):
            (repos / name / ".git").mkdir(parents=True)
        (repos / "solto").mkdir()                              # not a git checkout: not a space
        (self.root / "terceiro" / ".git").mkdir(parents=True)  # outside instance/repos: never read
        os.symlink(self.root / "terceiro", repos / "link")     # a link is not an own repo
        (repos / "site" / "backlog").mkdir()
        (repos / "site" / "backlog" / "backlog.jsonl").write_text(
            json.dumps({"record": "meta", "schema": 1, "next_id": 2}, ensure_ascii=False) + "\n"
            + json.dumps({"record": "task", "id": 1, "title": "Página", "section": "refinadas",
                          "fields": {"Descrição": "uma.", "Categoria": "Site"}},
                         ensure_ascii=False) + "\n", encoding="utf-8")

    def run_cmd(self, *args, cwd=None, reader=None, interactive=False):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = backlog_cmd.main(list(args), cwd=cwd or self.root, interactive=interactive,
                                    reader=reader or (lambda _p: ""))
        return code, out.getvalue(), err.getvalue()


class SpacesTest(Checkout):
    def test_only_own_repos_are_spaces(self):
        found = spaces.discover()
        self.assertEqual([s.name for s in found], ["redemoinho", "outro", "site"])
        site = found[2]
        self.assertEqual(site.sessions, sessions.BASE / "repos" / "site")   # inside the core checkout
        self.assertEqual(site.backlog, self.root / "instance" / "repos" / "site" / "backlog" / "backlog.jsonl")

    def test_select_by_name_by_folder_or_the_core(self):
        found = spaces.discover()
        self.assertEqual(spaces.select(found, "site")[0].name, "site")
        self.assertIsNone(spaces.select(found, "terceiro")[0])
        inside = self.root / "instance" / "repos" / "site" / "src"
        inside.mkdir()
        self.assertEqual(spaces.select(found, cwd=inside)[0].name, "site")
        self.assertEqual(spaces.select(found, cwd=self.root / "terceiro")[0].name, "redemoinho")
        self.assertEqual(spaces.select(found, cwd="/")[0].name, "redemoinho")

    def test_space_folder_is_created_0700_and_its_files_are_trusted(self):
        site = spaces.discover()[2]
        self.assertIsNone(spaces.ensure_sessions(site))
        for folder in (sessions.BASE / "repos", site.sessions):
            self.assertEqual(os.stat(folder).st_mode & 0o777, 0o700)
        path = site.sessions / "sessao-site-1.json"
        write_spec(path, dict(DEMO, session="site-1"))
        self.assertTrue(sessions.read_state(path).readable)
        (sessions.BASE / "repos").chmod(0o755)
        self.assertIsNotNone(sessions.folder_problem(site.sessions))
        self.assertFalse(sessions.trusted(path))

    def test_spaces_and_plain_show_each_repo(self):
        code, out, _ = self.run_cmd("spaces", "--all")      # without --all the empty core is hidden (its own test)
        self.assertEqual(code, 0)
        self.assertIn("site", out)
        self.assertIn("sem BACKLOG.md", out)        # the core has none in this checkout
        code, out, _ = self.run_cmd("--repo", "site", "--plain")
        self.assertEqual(code, 0)
        self.assertIn("#1 P2 · Página", out)
        code, out, _ = self.run_cmd("list", cwd=self.root / "instance" / "repos" / "site")
        self.assertIn("Página", out)
        self.assertEqual(self.run_cmd("--repo", "nada", "list")[0], 2)


class WithSession(Checkout):
    def setUp(self):
        super().setUp()
        self.path = sessions.BASE / "sessao-demo-1.json"
        write_spec(self.path, DEMO)
        self.out = sessions.BASE / "saida-demo-1-eco.txt"
        self.out.write_text("erro")
        self.out.chmod(0o600)


class DiscardTest(WithSession):
    def test_discard_needs_the_terminal_and_the_typed_word(self):
        self.assertEqual(self.run_cmd("discard", "demo-1")[0], 2)            # an agent's shell: refused
        self.assertEqual(self.run_cmd("discard", "demo-1", interactive=True, reader=lambda _p: "sim")[0], 1)
        self.assertTrue(self.path.exists())
        code, out, _ = self.run_cmd("discard", "demo-1", interactive=True,
                                    reader=lambda _p: sessions.t("sessions.danger.word"))
        self.assertEqual(code, 0)
        self.assertFalse(self.path.exists())
        self.assertFalse(self.out.exists())
        self.assertIn("demo-1 - descartada exit=0", (sessions.BASE / core.LOG_NAME).read_text(encoding="utf-8"))

    def test_wait_wakes_with_its_own_code_when_the_session_is_discarded(self):
        lines = []
        calls = {"n": 0}

        def sleep(_s):
            calls["n"] += 1
            if calls["n"] == 1:
                sessions.discard(sessions.read_state(self.path))

        code = session_wait.wait(self.path, out=lines.append, sleep=sleep, wall=lambda: 0.0)
        self.assertEqual(code, session_wait.EXIT_DISCARDED)
        self.assertIn("descartada pela pessoa", lines[0])

    def test_a_session_with_everything_done_says_so(self):
        entry = sessions.read_state(self.path)
        self.assertFalse(sessions.ready_to_close(entry.state))
        self.assertNotIn("tudo certo", view.session_line(entry)[1])
        with (sessions.BASE / core.LOG_NAME).open("a", encoding="utf-8") as fh:
            fh.write("2000-01-01T00:00:00Z info demo-1 eco ok exit=0\n")
            fh.write("2000-01-01T00:00:00Z info demo-1 adm ok exit=0\n")
        with (sessions.BASE / core.ANSWERS_NAME).open("a", encoding="utf-8") as fh:
            fh.write("demo-1 modo=agora\t2000-01-01T00:00:01Z\n")
            fh.write("demo-1 scan=revisei\t2000-01-01T00:00:01Z\n")
        done = sessions.read_state(self.path)
        self.assertTrue(sessions.ready_to_close(done.state))
        self.assertIn("✔ tudo certo", view.session_line(done)[1])

    def test_stale_sessions_are_listed_and_never_dropped_alone(self):
        old = 1_000_000.0
        os.utime(self.path, (old, old))
        entry = sessions.read_state(self.path)
        self.assertTrue(sessions.stale(entry, 72))
        self.assertIn("parada há", view.session_line(entry)[1])
        code, out, _ = self.run_cmd("discard", "--stale", interactive=True, reader=lambda _p: "")
        self.assertEqual(code, 1)
        self.assertIn("demo-1: apaga sessao-demo-1.json, saida-demo-1-eco.txt", out)
        self.assertTrue(self.path.exists())
        self.assertIn("2 dias", view.idle_text(2 * 86400 + 5))

    def test_handoff_prints_the_state_from_files_only(self):
        (self.root / "backlog" / "backlog.jsonl").write_text(
            json.dumps({"record": "meta", "schema": 1, "next_id": 3}, ensure_ascii=False) + "\n"
            + json.dumps({"record": "task", "id": 2, "title": "Tela", "section": "refinadas",
                          "fields": {"Descrição": "x.", "Categoria": "Arquitetura",
                                     "Sessão": "demo-1"}}, ensure_ascii=False) + "\n",
            encoding="utf-8")
        core.record(sessions.load(self.path), sessions.BASE, "modo", "agora")
        code, out, _ = self.run_cmd("handoff")
        self.assertEqual(code, 0)
        for expected in ("## demo-1 · Demo", "Resumo curto.", "respondida: modo=agora", "está com o item #2 Tela",
                         "próximo da fila:"):
            self.assertIn(expected, out)

    def test_wait_finds_a_named_session_in_another_space(self):
        site = spaces.discover()[2]
        spaces.ensure_sessions(site)
        write_spec(site.sessions / "sessao-site-1.json", dict(DEMO, session="site-1"))
        code = session_wait.main(["site-1", "--timeout", "0.01"], bases=[sessions.BASE], fallback=[site.sessions])
        self.assertEqual(code, session_wait.EXIT_TIMEOUT)
        self.assertEqual(session_wait.main(["site-1"], bases=[sessions.BASE]), session_wait.EXIT_USAGE)


@unittest.skipUnless(sessions.textual_available(), "Textual not installed (deps/arch/core.txt)")
class ScreenTest(WithSession):
    def test_the_same_keys_move_between_tabs_on_every_screen(self):
        import asyncio
        from redemoinho_cli.features.backlog.tui import app as backlog_tui
        from textual.widgets import TabbedContent
        app = backlog_tui.BacklogApp(spaces.discover(), colors={})

        async def forward_and_back(tabs, first, second):
            from_first = []
            for key in ("tab", "right", "shift+tab", "left"):
                await pilot.press(key)
                await pilot.pause(0.3)
                from_first.append(tabs.active)
            return from_first

        async def drive():
            nonlocal pilot
            async with app.run_test(size=(110, 40)) as pilot:
                await pilot.press("enter")                       # the core space: one session
                await pilot.pause(0.3)
                home = app.screen.query_one(TabbedContent)
                self.assertEqual(home.active, "sessions-tab")
                self.assertEqual(await forward_and_back(home, "sessions-tab", "refined-tab"),
                                 ["refined-tab", "unrefined-tab", "refined-tab", "sessions-tab"])
                await pilot.press("enter")                       # the session screen: the same keys
                await pilot.pause(0.3)
                detail = app.screen.query_one(TabbedContent)
                start = detail.active
                await pilot.press("right")
                await pilot.pause(0.3)
                moved = detail.active
                await pilot.press("left")
                await pilot.pause(0.3)
                self.assertNotEqual(moved, start)
                self.assertEqual(detail.active, start)

        pilot = None
        asyncio.run(drive())

    def test_spaces_then_space_then_task_and_discard_from_the_menu(self):
        import asyncio
        from redemoinho_cli.features.backlog.tui import app as backlog_tui
        app = backlog_tui.BacklogApp(spaces.discover(), colors={})

        async def drive():
            async with app.run_test(size=(110, 40)) as pilot:
                self.assertEqual(type(app.screen).__name__, "SpacesScreen")
                await pilot.press("enter")                       # the core: one session, no backlog
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "HomeScreen")
                await pilot.press("x")
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "DiscardScreen")
                await pilot.press(*sessions.t("sessions.danger.word"), "enter")
                await pilot.pause(0.5)
                self.assertFalse(self.path.exists())
                self.assertEqual(app.screen.sessions, [])
                await pilot.press("escape")
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "SpacesScreen")
                await pilot.press("down", "down", "enter")       # site: one task
                await pilot.pause(0.3)
                self.assertEqual(app.screen.space.name, "site")
                await pilot.press("enter")
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "TaskScreen")
                from textual.widgets import Static
                self.assertIn("Página", str(app.screen.query_one("#head", Static).render()))
                rows = " ".join(str(row.query_one(Static).render())
                                for row in app.screen.query_one("#task-fields").children)
                for expected in ("Descrição", "uma.", "Categoria", "Site"):
                    self.assertIn(expected, rows)

        asyncio.run(drive())


if __name__ == "__main__":
    unittest.main()
