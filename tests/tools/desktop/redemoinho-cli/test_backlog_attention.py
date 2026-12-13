"""What merits a look" in `redemoinho backlog`: the first level lists only the spaces that have an open task or a
session that is not finished, the same rule in the screen (Textual pilot, `a` toggles) and in the plain text
(`spaces`, with `--all`). The core is not special. A finished session (item 394) does not count.

The checkout is temporary (`test_spaces.Checkout`): `site` has a backlog item, `outro` has nothing, and the core
has no BACKLOG.md. Sessions are planted in the temporary `backlog/`; nothing real is touched.
"""
import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_fixtures import write_spec  # noqa: E402
from test_spaces import Checkout  # noqa: E402
from redemoinho_cli.features.backlog.tui import app as backlog_tui  # noqa: E402
from redemoinho_cli.features.backlog import view  # noqa: E402
from redemoinho_cli.features.backlog import model as sessions  # noqa: E402
from redemoinho_cli.features.backlog.tui import screens as session_tui  # noqa: E402
from redemoinho_cli.features.backlog import spaces  # noqa: E402
from redemoinho_cli.base.i18n import t  # noqa: E402

FINISHED = {"schema": 2, "title": "Feita", "session": "feita-1", "summary": "Tudo certo.",
            "decisions": [], "tasks": []}
OPEN = {"schema": 2, "title": "Aberta", "session": "aberta-1", "summary": "Falta decidir.",
        "decisions": [{"key": "modo", "question": "Agora?", "options": ["agora", "depois"],
                       "recommended": "agora"}], "tasks": []}
FAILED = {"schema": 2, "title": "Com falha", "session": "falha-1", "summary": "Conferir o hub.",
          "decisions": [{"key": "hub", "question": "O hub aparece?", "options": ["aparecem", "não aparecem"],
                         "recommended": "aparecem", "bad": ["não aparecem"]}], "tasks": []}
DANGER = {"schema": 2, "title": "Apagar", "session": "perigo-1", "summary": "Comando perigoso.",
          "decisions": [], "tasks": [{"name": "apagar", "description": "irreversível", "argv": ["true"],
                                      "danger": True}]}


def names_of(lines):
    """The space names of the plain listing (`* name<TAB>line`)."""
    return [line.split("\t")[0][2:] for line in lines.splitlines() if "\t" in line]


def text_of(widget):
    rendered = widget.render()
    return getattr(rendered, "plain", str(rendered))


class Plant(Checkout):
    """The base checkout, with helpers that plant sessions in the core's or in `outro`'s session folder."""

    def setUp(self):
        super().setUp()
        self.found = spaces.discover()                      # core, outro, site
        self.core, self.other, self.site = self.found
        self.assertIsNone(spaces.ensure_sessions(self.other))

    def plant(self, space, spec, answer=None):
        path = space.sessions / f"sessao-{spec['session']}.json"
        write_spec(path, spec)
        if answer is not None:
            self.assertTrue(sessions.record_answer(path, *answer))
        return path

    def merits(self, space):
        return view.merits_attention(view.load(space))


class MeritsRuleTest(Plant):
    def test_empty_repo_and_empty_core_are_not_worth_a_look(self):
        self.assertEqual([self.merits(s) for s in self.found], [False, False, True])

    def test_open_task_is_worth_a_look(self):
        self.assertTrue(self.merits(self.site))             # site has item 1 in its BACKLOG.md

    def test_open_session_is_worth_a_look_in_the_core_and_in_a_repo(self):
        self.plant(self.core, OPEN)
        self.plant(self.other, dict(OPEN, session="aberta-2"))
        self.assertTrue(self.merits(self.core))
        self.assertTrue(self.merits(self.other))

    def test_finished_session_is_not_worth_a_look(self):
        self.plant(self.other, FINISHED)
        self.assertFalse(self.merits(self.other))           # item 394: it only shows under Sessões

    def test_failed_decision_is_worth_a_look(self):
        self.plant(self.other, FAILED, answer=("hub", "não aparecem"))
        self.assertTrue(self.merits(self.other))

    def test_unrun_danger_command_is_worth_a_look(self):
        self.plant(self.other, DANGER)
        self.assertTrue(self.merits(self.other))

    def test_unreadable_session_is_worth_a_look(self):
        (self.other.sessions / "sessao-quebrada.json").write_text("{não é json", encoding="utf-8")
        self.assertTrue(self.merits(self.other))


class PlainSpacesTest(Plant):
    def test_plain_lists_only_the_spaces_that_merit_a_look(self):
        code, out, _ = self.run_cmd("spaces")
        self.assertEqual(code, 0)
        self.assertEqual(names_of(out), ["site"])
        self.assertIn(t("backlog.spaces.plain_hidden", n=2), out)

    def test_all_lists_every_space_and_says_nothing_is_hidden(self):
        code, out, _ = self.run_cmd("spaces", "--all")
        self.assertEqual(code, 0)
        self.assertEqual(names_of(out), ["redemoinho", "outro", "site"])
        self.assertNotIn(t("backlog.spaces.plain_hidden", n=2), out)

    def test_a_planted_session_brings_its_repo_back(self):
        self.plant(self.other, OPEN)
        self.assertEqual(names_of(self.run_cmd("spaces")[1]), ["outro", "site"])

    def test_nothing_to_look_at_says_so(self):
        (self.site.backlog).unlink()
        out = self.run_cmd("spaces")[1]
        self.assertEqual(names_of(out), [])
        self.assertIn(t("backlog.spaces.plain_nothing"), out)


class ScreenTest(Plant):
    def run_app(self, body, found=None):
        app = backlog_tui.BacklogApp(self.found if found is None else found,
                                     colors=session_tui.brand_palette())

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.pause(0.3)
                await body(app, pilot)

        asyncio.run(drive())

    def test_screen_lists_only_the_spaces_that_merit_a_look_and_counts_the_hidden(self):
        async def body(app, pilot):
            screen = app.screen
            self.assertEqual(type(screen).__name__, "SpacesScreen")
            self.assertEqual([s.name for s in screen.listed], ["site"])
            self.assertIn(t("backlog.spaces.hidden", n=2), text_of(screen.query_one("#head")))
            self.assertEqual(len(screen.query_one("#spaces").children), 1)

        self.run_app(body)

    def test_home_shows_tasks_in_refined_and_unrefined_tabs(self):
        async def body(app, pilot):
            await pilot.press("enter")                       # the only space worth a look: site
            await pilot.pause(0.3)
            screen = app.screen
            self.assertEqual(type(screen).__name__, "HomeScreen")
            from textual.widgets import TabPane, TabbedContent
            tabs = screen.query_one(TabbedContent)
            self.assertEqual([pane.id for pane in tabs.query(TabPane)],
                             ["sessions-tab", "refined-tab", "unrefined-tab"])
            self.assertEqual(tabs.get_tab("refined-tab").label, t("backlog.home.refined", n=1))
            self.assertEqual(tabs.get_tab("unrefined-tab").label, t("backlog.home.unrefined", n=0))

        self.run_app(body)

    def test_a_shows_every_space_and_a_again_goes_back(self):
        async def body(app, pilot):
            screen = app.screen
            await pilot.press("a")
            await pilot.pause(0.2)
            self.assertEqual([s.name for s in screen.listed], ["redemoinho", "outro", "site"])
            self.assertIn(t("backlog.spaces.all"), text_of(screen.query_one("#head")))
            await pilot.press("a")
            await pilot.pause(0.2)
            self.assertEqual([s.name for s in screen.listed], ["site"])

        self.run_app(body)

    def test_nothing_to_look_at_shows_the_message_and_the_key_for_all(self):
        self.site.backlog.unlink()
        self.found = spaces.discover()

        async def body(app, pilot):
            screen = app.screen
            self.assertEqual(type(screen).__name__, "SpacesScreen")
            self.assertEqual(screen.listed, [])
            box = screen.query_one("#spaces")
            self.assertEqual(text_of(box.children[0].query_one("Static")), t("backlog.spaces.nothing"))
            self.assertIn(t("backlog.spaces.hidden", n=3), text_of(screen.query_one("#head")))
            await pilot.press("a")                            # the key the message names
            await pilot.pause(0.2)
            self.assertEqual(len(screen.listed), 3)

        self.run_app(body)

    def test_empty_core_alone_is_not_special(self):
        core_only = self.found[:1]

        async def body(app, pilot):
            self.assertEqual(type(app.screen).__name__, "SpacesScreen")
            self.assertEqual(app.screen.listed, [])

        self.run_app(body, found=core_only)

    def test_core_alone_with_an_open_session_opens_its_menu_as_before(self):
        self.plant(self.core, OPEN)
        core_only = spaces.discover()[:1]

        async def body(app, pilot):
            self.assertEqual(type(app.screen).__name__, "HomeScreen")

        self.run_app(body, found=core_only)


if __name__ == "__main__":
    unittest.main()
