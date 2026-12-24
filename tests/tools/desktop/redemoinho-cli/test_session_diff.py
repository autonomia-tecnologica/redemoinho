"""The diff of a review as one continuous reading (backlog/diff.py and tui/diff.py): split by file in the
order of the review's paths, a JSONL file record by record, nothing left out and nothing hidden."""
import asyncio
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_fixtures import SessionFixture, screen_lines, session_app, sessions  # noqa: E402
from redemoinho_cli.features.backlog import diff  # noqa: E402

CHANGED = """diff --git a/docs/a.md b/docs/a.md
index 1..2 100644
--- a/docs/a.md
+++ b/docs/a.md
@@ -3,3 +3,3 @@ Um título
 igual
--- traço que saiu
+++ traço que entrou
"""
NEW = """diff --git a/b.py b/b.py
new file mode 100644
index 0..1
--- /dev/null
+++ b/b.py
@@ -0,0 +1 @@
+x = 1
"""


def jsonl(old, new):
    body = [f"-{json.dumps(r, ensure_ascii=False)}" for r in old] + [f"+{json.dumps(r, ensure_ascii=False)}" for r in new]
    return "\n".join(["diff --git a/d.jsonl b/d.jsonl", "--- a/d.jsonl", "+++ b/d.jsonl",
                      "@@ -1,9 +1,9 @@", *body, ""])


def record(name, text, line, **extra):
    return {"id": name, "text": text, "source": {"file": "d.jsonl", "lines": line}, **extra}


class ParseTest(unittest.TestCase):
    def test_files_follow_the_order_of_the_review(self):
        found = diff.parse(NEW + CHANGED, ["docs/", "b.py"])
        self.assertEqual([(f.path, f.state, f.added, f.removed) for f in found.files],
                         [("docs/a.md", "changed", 1, 1), ("b.py", "new", 1, 0)])
        self.assertEqual(found.files[0].hunks, [(3, [" igual", "--- traço que saiu", "+++ traço que entrou"])])

    def test_rename_mode_and_binary_are_kept(self):
        found = diff.parse("diff --git a/a b.txt b/c.txt\nsimilarity index 100%\nrename from a b.txt\nrename to c.txt\n"
                           "diff --git a/x y.png b/x y.png\nold mode 100644\nnew mode 100755\nBinary files differ\n").files
        self.assertEqual((found[0].state, found[0].old, found[0].path), ("renamed", "a b.txt", "c.txt"))
        self.assertEqual((found[1].path, found[1].notes),
                         ("x y.png", ["old mode 100644", "new mode 100755", "Binary files differ"]))

    def test_an_error_of_git_is_shown(self):
        self.assertEqual(diff.parse("fatal: bad revision 'x'\n").loose, ["fatal: bad revision 'x'"])

    def test_what_the_eye_does_not_see_is_spelled_out(self):
        found = diff.parse(NEW.replace("x = 1", "x = 1 \x1b[8m# ‮oculto\r"))
        self.assertEqual(found.files[0].lines("+"), ["x = 1 \\x1b[8m# \\u202eoculto\\r"])


class RecordsTest(unittest.TestCase):
    def read(self, old, new):
        return diff.records(diff.parse(jsonl(old, new)).files[0])

    def test_each_record_says_only_what_changed(self):
        found = self.read([record("a", "a regra era esta aqui", "1-1"), record("b", "igual", "2-2"), record("c", "x", "3-3")],
                          [record("a", "a regra agora é outra", "1-1"), record("b", "igual", "1-1"), record("d", "y", "4-4")])
        by = {r.id: r for r in found}
        self.assertEqual(by["a"].fields, [("text", "a regra era esta aqui", "a regra agora é outra", True)])
        self.assertEqual((by["b"].state, by["b"].fields, by["b"].moved), ("changed", [], True))
        self.assertEqual((by["c"].state, by["d"].state), ("removed", "new"))
        self.assertEqual(len(by["d"].fields), 2)

    def test_a_change_of_type_or_of_the_source_file_is_a_change(self):
        changed = record("a", "t", "1-1", flag=1)
        self.assertEqual(self.read([changed], [dict(changed, flag=True)])[0].fields, [("flag", "1", "true", False)])
        other = dict(changed, source={"file": "outro.jsonl", "lines": "2-2"})
        self.assertEqual([f[0] for f in self.read([changed], [other])[0].fields], ["source"])

    def test_what_is_not_plain_records_keeps_its_lines(self):
        self.assertIsNone(diff.records(diff.parse(CHANGED).files[0]))
        self.assertIsNone(self.read([{"sem": "id"}], []))
        self.assertIsNone(self.read([], [record("a", "x", "1"), record("a", "y", "2")]))
        twice = jsonl([], []) + '+{"id": "a", "text": "escondido", "text": "visto"}\n'
        self.assertIsNone(diff.records(diff.parse(twice).files[0]))


@unittest.skipUnless(sessions.textual_available(), "Textual not installed (deps/arch/core.txt)")
class DiffScreenTest(SessionFixture):
    def open(self, raw, size, steps):
        from redemoinho_cli.features.backlog.tui.diff import DiffScreen
        app = session_app()

        async def run():
            async with app.run_test(size=size) as pilot:
                app.push_screen(DiffScreen("Está certo?", raw, ["docs/", "b.py"], app.st))
                await pilot.pause(0.4)
                await steps(pilot, app)

        asyncio.run(run())

    def test_every_file_is_in_one_screen_under_its_heading(self):
        async def steps(pilot, app):
            shown = "\n".join(screen_lines(app))
            for words in ("Está certo?", "2 arquivos  +2 −1", "━━ 1/2  docs/a.md  mudou", "━━ 2/2  b.py  arquivo novo",
                          "- -- traço que saiu", "+ ++ traço que entrou", "+ x = 1"):
                self.assertIn(words, shown)
            await pilot.press("escape")
            await pilot.pause(0.2)
            self.assertEqual(type(app.screen).__name__, "HomeScreen")

        for size in ((80, 30), (200, 50)):
            with self.subTest(size=size):
                self.open(NEW + CHANGED, size, steps)

    def test_long_lines_wrap_whole_and_n_goes_to_the_next_file(self):
        words = " ".join(f"palavra{i}" for i in range(400))
        raw = CHANGED.replace("traço que entrou", words) + NEW

        async def steps(pilot, app):
            log = app.screen.query_one("#diff-log")
            drawn = " ".join(strip.text for strip in log.lines).split()
            self.assertEqual([w for w in drawn if w.startswith("palavra")], words.split())
            await pilot.press("n", "n")
            await pilot.pause(0.2)
            self.assertIn("━━ 2/2  b.py", "\n".join(screen_lines(app)))
            await pilot.press("p", "p", "p")
            await pilot.pause(0.2)
            self.assertIn("Nesta tela, nesta ordem", "\n".join(screen_lines(app)))

        self.open(raw, (80, 24), steps)

    def test_an_empty_diff_says_so(self):
        async def steps(pilot, app):
            self.assertIn("Nada mudou nestes caminhos.", "\n".join(screen_lines(app)))

        self.open("", (80, 24), steps)


class InlineDiffTest(SessionFixture):
    """The diff of a review is read in the queue itself, between the reason and the options."""

    def test_the_review_shows_its_diff_in_the_entry(self):
        from unittest import mock
        from session_fixtures import write_spec
        review = {"kind": "review", "key": "grafo", "question": "Os assuntos estão certos?", "paths": ["b.py"],
                  "done": "Onze assuntos novos do vídeo.", "recommended": "aprovar"}
        write_spec(self.path, {"schema": 3, "title": "t", "session": "demo-1", "summary": "s", "done": [],
                               "queue": [review]})
        found = (dict(review, paths=["docs/", "b.py"]), NEW + CHANGED)

        async def run():
            app = session_app()
            with mock.patch.object(sessions, "read_review", return_value=found):
                async with app.run_test(size=(120, 40)) as pilot:
                    await pilot.press("enter")
                    await pilot.pause(0.3)
                    await pilot.press("right")
                    await pilot.pause(0.5)
                    shown = "\n".join(screen_lines(app))
                    for words in ("Por que mudou", "Onze assuntos novos do vídeo.", "O que mudou",
                                  "+ x = 1", "+ ++ traço que entrou"):
                        self.assertIn(words, shown)
                    self.assertNotIn("Como ver", shown)

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
