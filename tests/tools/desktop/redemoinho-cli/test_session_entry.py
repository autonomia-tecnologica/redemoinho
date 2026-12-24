"""A queue entry tells the person three things (har-207): what was done, how to see it and why their opinion
matters. Pins the refusal of a new entry without them or with a long text (`--check`), the reading of the
files written before, the fixed order of the blocks, the one-line rows of the list, and the real screen at
80x24 and 200x50: nothing wraps into its neighbour. Headless (Textual pilot)."""
import asyncio
import io
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_fixtures import (  # noqa: E402
    SessionFixture, core, entry_of, open_session, plain, screen_lines, session_app, sessions, told, write_spec,
)
from redemoinho_cli.features.backlog import queue  # noqa: E402
from redemoinho_cli.features.backlog.tui import text  # noqa: E402

LONG = "Uma pergunta comprida sobre a pasta nova da rede, que não cabe em uma linha de oitenta colunas?"
SIZES = ((80, 24), (200, 50))


def items():
    return [
        told({"kind": "decision", "key": "pasta", "question": "Onde fica a pasta?", "options": ["aqui", "ali"],
              "recommended": "ali", "basis": "ARCH.md: cada coisa tem um lugar.", "why": "o resto depende dela"}),
        told({"kind": "review", "key": "diff", "question": LONG[:90], "paths": ["src/"]}),
        told({"kind": "command", "name": "aplica", "label": "Aplica a mudança", "argv": ["true", "a" * 150],
              "admin": True, "needs": "diff=aprovar"}),
        told({"kind": "command", "name": "apaga", "label": "Apaga a cópia", "argv": ["false"], "danger": True}),
    ]


def spec(*queue_items):
    return {"schema": 3, "title": "Entrada", "session": "demo-1", "summary": "Mudou a pasta.",
            "queue": list(queue_items or items())}


class CheckTest(SessionFixture):
    def check(self, data):
        write_spec(self.path, data)
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            return sessions.check(self.path), out.getvalue()

    def test_a_complete_file_passes(self):
        self.assertEqual(self.check(spec())[0], 0)

    def test_every_kind_is_refused_without_each_part(self):
        for number, name in enumerate(("pasta", "diff", "aplica", "apaga")):
            for part in ("done", "consequence"):
                if name == "diff" and part == "consequence":
                    continue          # a review only needs the reason it changed
                with self.subTest(name=name, part=part):
                    data = spec()
                    del data["queue"][number][part]
                    code, shown = self.check(data)
                    self.assertEqual(code, 1)
                    self.assertIn(f"{name}: missing `{part}`", shown)

    def test_long_texts_are_refused_with_the_limit(self):
        for part, limit in (("done", 280), ("see", 200), ("consequence", 300), ("question", 90), ("why", 120)):
            with self.subTest(part=part):
                data = spec()
                data["queue"][0][part] = "a" * limit
                self.assertEqual(self.check(data)[0], 0)
                data["queue"][0][part] = "a" * (limit + 1)
                code, shown = self.check(data)
                self.assertEqual(code, 1)
                self.assertIn(f"pasta.{part}: {limit + 1} characters, at most {limit}", shown)
        self.assertEqual(self.check(dict(spec(), summary="a" * 401))[0], 1)
        self.assertEqual(self.check(dict(spec(), done=[{"text": "a" * 201}]))[0], 1)

    def test_an_answered_entry_is_not_asked_again(self):
        data = spec()
        del data["queue"][0]["done"]
        write_spec(self.path, data)
        self.assertTrue(sessions.record_answer(self.path, "pasta", "ali"))
        self.assertEqual(self.check(data)[0], 0)

    def test_the_screen_still_reads_a_file_without_the_parts(self):
        bare = [{k: v for k, v in item.items() if k not in ("done", "see", "consequence")} for item in items()]
        write_spec(self.path, spec(*bare))
        entry = sessions.read_state(self.path)
        self.assertTrue(entry.readable)
        shown = plain(text.detail_sections(entry_of(entry.state, "pasta"), entry.state))
        self.assertIn("O que foi feito\nA sessão não disse.", shown)


class EntryTextTest(SessionFixture):
    def setUp(self):
        super().setUp()
        self.state = core.state(core.parse(spec()), self.dir)

    def test_the_blocks_come_in_the_fixed_order(self):
        titles = [s.title[0][0] for s in text.detail_sections(entry_of(self.state, "pasta"), self.state)]
        self.assertEqual(titles, ["Onde fica a pasta?", "O que foi feito", "O que está em jogo",
                                  "Resposta recomendada", "Opções", "Detalhes"])

    def test_a_review_names_the_reason_and_has_no_how_to_see(self):
        titles = [s.title[0][0] for s in text.detail_sections(entry_of(self.state, "diff"), self.state)]
        self.assertEqual(titles[1], "Por que mudou")
        self.assertNotIn("Como ver", titles)

    def test_support_is_only_in_the_details_and_dimmed(self):
        for which, words in (("pasta", ("ARCH.md", "demo-1/pasta")), ("diff", ("src/",)), ("aplica", ("a" * 150,))):
            *main, details = text.detail_sections(entry_of(self.state, which), self.state)
            for word in words:
                self.assertIn(word, plain([details]))
                self.assertNotIn(word, plain(main))
            self.assertEqual({color for _, parts in details.rows for _, color, _ in parts}, {"muted"})

    def test_the_recommended_option_comes_first(self):
        self.assertIn("1. ali  (recomendado)\n2. aqui", plain(text.detail_sections(entry_of(self.state, "pasta"), self.state)))

    @unittest.skipUnless(sessions.textual_available(), "Textual not installed (deps/arch/core.txt)")
    def test_a_row_is_one_line_of_the_exact_width(self):
        for width in (40, 76, 120):
            from rich.cells import cell_len          # comes with Textual
            for entry in queue.entries(self.state):
                row = "".join(part[0] for part in text.row_parts(entry, self.state, width))
                self.assertNotIn("\n", row)
                self.assertEqual(cell_len(row), width, row)
        wide = "".join(p[0] for p in text.row_parts(entry_of(self.state, "apaga"), self.state, 76))
        self.assertIn("⚠ Perigo: Apaga a cópia", wide)

    def test_groups_put_the_person_first_and_the_answered_last(self):
        entries = queue.entries(self.state)
        entries[0]["status"] = "done"
        found = [(title, [e["id"] for e in group]) for title, group in text.groups(entries)]
        self.assertEqual(found, [("Precisa de você (2)", ["diff", "apaga"]), ("Esperando outro item (1)", ["aplica"]),
                                 ("Já respondido ou rodado (1)", ["pasta"])])


@unittest.skipUnless(sessions.textual_available(), "Textual not installed (deps/arch/core.txt)")
class EntryScreenTest(SessionFixture):
    def setUp(self):
        super().setUp()
        write_spec(self.path, spec())

    def drive(self, size, steps):
        app = session_app()
        app.notify = lambda *a, **k: None

        async def run():
            async with app.run_test(size=size) as pilot:
                await open_session(pilot, app)
                await steps(pilot, app)

        asyncio.run(run())

    def test_each_entry_is_one_line_and_the_groups_are_apart(self):
        async def steps(pilot, app):
            await pilot.press("tab")
            await pilot.pause(0.3)
            lines = screen_lines(app)
            rows = [next(i for i, line in enumerate(lines) if f" {n}  {kind}" in line)
                    for n, kind in ((1, "Decisão"), (2, "Revisão"), (4, "Comando"), (3, "Comando"))]
            self.assertEqual(rows, [rows[0], rows[0] + 1, rows[0] + 2, rows[0] + 5])     # a blank line and a title
            self.assertIn("▶ agora", lines[rows[0]])
            self.assertIn("depois", lines[rows[1]])
            self.assertIn("esperando", lines[rows[3]])
            self.assertEqual(len(app.screen.query("QueueRow")), 4)
            self.assertTrue(all(row.size.height == 1 for row in app.screen.query("QueueRow")))

        for size in SIZES:
            with self.subTest(size=size):
                self.drive(size, steps)

    def test_no_widget_overlaps_its_neighbour(self):
        async def steps(pilot, app):
            for _ in range(3):
                screen = app.screen
                blocks = [w for w in screen.query("#head, ContentTabs, #queue-list, #queue-detail, #summary-text, "
                                                  "#done-list, #hint") if w.region.area and w.is_on_screen]
                self.assertGreaterEqual(len(blocks), 4)
                for i, one in enumerate(blocks):
                    for other in blocks[i + 1:]:
                        self.assertFalse(one.region.overlaps(other.region), (one, other))
                await pilot.press("tab")
                await pilot.pause(0.2)

        for size in SIZES:
            with self.subTest(size=size):
                self.drive(size, steps)

    def test_page_down_reaches_the_details_and_the_list_keeps_its_place(self):
        async def steps(pilot, app):
            await pilot.press("tab")
            await pilot.pause(0.2)
            self.assertNotIn("demo-1/pasta", "\n".join(screen_lines(app)))
            for _ in range(4):
                await pilot.press("pagedown")
            await pilot.pause(0.2)
            shown = "\n".join(screen_lines(app))
            self.assertIn("demo-1/pasta", shown)
            self.assertIn("▶ agora", shown)

        self.drive((80, 24), steps)

    def test_the_options_stay_in_view_under_a_long_text(self):
        data = spec()
        data["queue"][0]["consequence"] = "Um motivo bem comprido. " * 40      # a file written before the limits
        write_spec(self.path, data)

        async def steps(pilot, app):
            await pilot.press("tab")
            await pilot.pause(0.2)
            await pilot.press("enter")
            await pilot.pause(0.3)
            shown = "\n".join(screen_lines(app))
            self.assertIn("Onde fica a pasta?", shown)
            self.assertIn("ali  (recomendado)", shown)
            self.assertIn("Ou digite outra resposta", shown)
            self.assertIn("Esc volta", shown)

        self.drive((80, 24), steps)

    def test_an_answered_entry_stays_listed_last_and_does_not_open(self):
        async def steps(pilot, app):
            await pilot.press("tab")
            await pilot.pause(0.2)
            await pilot.press("enter", "enter")                # the recommended option
            await pilot.pause(0.5)
            self.assertEqual(app.screen.rows[-1]["id"], "pasta")
            self.assertEqual(app.screen._selected()["id"], "diff")       # the cursor went to the next one
            app.screen.select(("a", "pasta"))
            await pilot.press("enter")
            await pilot.pause(0.2)
            self.assertEqual(type(app.screen).__name__, "DetailScreen")

        self.drive((80, 24), steps)

    def test_no_color_still_says_every_state(self):
        async def steps(pilot, app):
            await pilot.press("tab")
            await pilot.pause(0.2)
            shown = "\n".join(screen_lines(app))
            for word in ("Precisa de você", "agora", "depois", "Perigo", "esperando"):
                self.assertIn(word, shown)

        with mock.patch.dict(os.environ, {"NO_COLOR": "1"}):
            self.drive((80, 40), steps)


if __name__ == "__main__":
    unittest.main()
