"""The single queue (schema 3): one ordered list of decisions, commands and reviews.

Pins the order (topological over `requires`, `needs` and `after`, keeping the written order when nothing
forces a change), the refusals (cycle across kinds, repeated id, bad review), what the screen lists
(position, status, why, what comes before, what it unlocks, the next item) and the review's diff, which is
read-only git built from validated fields.
"""
import asyncio
import io
import json
import shutil
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from redemoinho_cli.features.backlog import model as sessions  # noqa: E402
from redemoinho_cli.features.backlog import runner as core  # noqa: E402
from redemoinho_cli.features.backlog import queue  # noqa: E402
from redemoinho_cli.features.backlog.tui import text  # noqa: E402
from session_fixtures import (REPO, SessionFixture, entry_of, open_session, plain, session_app,  # noqa: E402
                              told, write_spec)  # noqa: E402
from redemoinho_cli.features.backlog.state import ready_to_close, session_event  # noqa: E402


def cmd(name, **extra):
    return dict({"kind": "command", "name": name, "argv": ["true"], "label": name.capitalize()}, **extra)


def decision(key, **extra):
    return dict({"kind": "decision", "key": key, "question": f"{key}?", "options": ["sim", "nao"]}, **extra)


def review(key, **extra):
    return dict({"kind": "review", "key": key, "question": f"Revisar {key}", "paths": ["src/"]}, **extra)


def spec3(*items, **over):
    return dict({"schema": 3, "title": "Fila", "session": "demo-1", "queue": list(items)}, **over)


def ids(spec):
    return [q["id"] for q in spec["queue"]]


class OrderTest(unittest.TestCase):
    def test_written_order_is_the_recommendation_when_nothing_forces_a_change(self):
        spec = core.parse(spec3(cmd("b"), decision("d"), review("r"), cmd("a")))
        self.assertEqual(ids(spec), ["b", "d", "r", "a"])
        self.assertEqual([q["kind"] for q in spec["queue"]], ["command", "decision", "review", "command"])

    def test_each_link_moves_the_dependent_after_what_it_waits_for(self):
        spec = core.parse(spec3(
            cmd("apply", needs="ok=sim", requires=["build"]),      # needs a decision, requires a command
            decision("ok", after=["scan"]),                         # answered after a command
            cmd("build"), cmd("scan")))
        self.assertEqual(ids(spec), ["build", "scan", "ok", "apply"])
        self.assertEqual([t["name"] for t in spec["tasks"]], ["build", "scan", "apply"])

    def test_review_gates_a_command_like_a_decision(self):
        spec = core.parse(spec3(cmd("commit", needs="diff=aprovar"), review("diff", recommended="aprovar")))
        self.assertEqual(ids(spec), ["diff", "commit"])
        self.assertEqual(spec["decisions"][0]["options"], ["aprovar", "pedir mudança"])

    def test_why_is_kept_per_item(self):
        spec = core.parse(spec3(cmd("a", why="destrava o resto")))
        self.assertEqual(spec["tasks"][0]["why"], "destrava o resto")

    def test_schema_2_keeps_working_and_gets_a_queue(self):
        spec = core.parse({"schema": 2, "title": "x", "session": "s",
                           "decisions": [{"key": "modo", "question": "?"},
                                         {"key": "seg", "question": "?", "risk": "seguranca", "after": ["eco"]}],
                           "tasks": [{"name": "eco", "argv": ["true"]},
                                     {"name": "modo", "argv": ["true"], "needs": "modo=x"}]})
        self.assertEqual([d["key"] for d in spec["decisions"]], ["modo", "seg"])     # written order kept
        self.assertEqual(spec["queue"], [{"kind": "decision", "id": "modo"}, {"kind": "command", "id": "eco"},
                                         {"kind": "decision", "id": "seg"}, {"kind": "command", "id": "modo"}])


class RefusalTest(unittest.TestCase):
    def bad(self, data, fragment):
        with self.assertRaises(core.SpecError) as cm:
            core.parse(data)
        self.assertIn(fragment, str(cm.exception))

    def test_cycles_across_kinds_are_refused(self):
        self.bad(spec3(cmd("a", needs="d=sim"), decision("d", after=["a"])), "cycle")
        self.bad({"schema": 2, "title": "x", "session": "s",
                  "decisions": [{"key": "d", "question": "?", "after": ["a"]}],
                  "tasks": [{"name": "a", "argv": ["true"], "needs": "d=x"}]}, "cycle")
        self.bad(spec3(cmd("a", requires=["a"])), "cycle")

    def test_queue_fields(self):
        self.bad(spec3(cmd("a"), decision("a")), "must be unique")
        self.bad(spec3({"name": "a", "argv": ["true"]}), "kind")
        self.bad(spec3(dict(cmd("a"), kind="script")), "kind")
        self.bad(spec3(cmd("a"), decisions=[]), "unknown field 'decisions'")
        self.bad({"schema": 2, "title": "x", "session": "s", "queue": []}, "unknown field 'queue'")
        self.bad(spec3(dict(cmd("a"), why=3)), "why")

    def test_review_fields(self):
        self.bad(spec3(review("r", paths=[])), "paths")
        self.bad(spec3(review("r", paths=["../fora"])), "without '..'")
        self.bad(spec3(review("r", paths=["/etc"])), "relative")
        self.bad(spec3(review("r", paths=["--output=x"])), "relative")
        self.bad(spec3(review("r", ref="--output=/tmp/x")), "git revision")
        self.bad(spec3(review("r", ref="a b")), "git revision")
        self.bad(spec3(review("r", options=["sim"])), "unknown field 'options'")
        self.bad(spec3(review("r", recommended="talvez")), "one of the options")
        self.bad(spec3(review("r"), cmd("a", needs="r=talvez")), "not an option")


class QueueFixture(SessionFixture):
    def setUp(self):
        super().setUp()
        write_spec(self.path, spec3(
            review("diff", why="o resto depende do que você aprovar", risk="seguranca"),
            cmd("commit", needs="diff=aprovar"),
            cmd("refaz", needs="diff=pedir mudança"),
            decision("push", after=["commit"]),
            cmd("apagar", danger=True)))


class EntriesTest(QueueFixture):
    def entries(self):
        return queue.entries(sessions.read_state(self.path).state)

    def test_positions_status_links_and_the_next_item(self):
        first = self.entries()
        self.assertEqual([e["id"] for e in first], ["diff", "commit", "refaz", "push", "apagar"])
        self.assertEqual([e["position"] for e in first], [1, 2, 3, 4, 5])
        self.assertEqual([e["status"] for e in first], ["ready", "waiting", "waiting", "waiting", "ready"])
        self.assertTrue(first[0]["next"])
        self.assertEqual(first[0]["unlocks"], [("c", "commit"), ("c", "refaz")])
        self.assertEqual(first[3]["before"], [("c", "commit")])

    def test_first_actionable_is_the_first_not_done_and_keeps_a_failed_one(self):
        self.assertEqual(queue.first_actionable(self.entries())["id"], "diff")
        self.assertTrue(sessions.record_answer(self.path, "diff", "aprovar"))
        self.assertEqual(queue.first_actionable(self.entries())["id"], "commit")
        self.assertEqual(sessions.run_task(self.path, "commit", caller=lambda *a, **k: 1,
                                           pager=[], rows=0), 1)
        failed = self.entries()
        self.assertEqual(failed[1]["status"], "failed")
        self.assertEqual(queue.first_actionable(failed)["id"], "commit")

    def test_answer_discards_the_alternative_and_moves_next(self):
        self.assertTrue(sessions.record_answer(self.path, "diff", "aprovar"))
        after = self.entries()
        self.assertEqual([e["id"] for e in after], ["diff", "commit", "push", "apagar"])   # refaz discarded
        self.assertEqual(after[0]["status"], "done")
        self.assertEqual([e["id"] for e in after if e["next"]], ["commit"])
        self.assertEqual(sessions.run_task(self.path, "commit", caller=lambda *a, **k: 0, pager=[], rows=0), 0)
        last = self.entries()
        self.assertEqual([e["id"] for e in last if e["next"]], ["push"])      # danger is never the suggestion
        self.assertEqual(last[2]["open_before"], [])

    def test_a_review_is_answered_like_a_decision(self):
        state = sessions.read_state(self.path).state
        self.assertFalse(ready_to_close(state))
        self.assertTrue(sessions.record_answer(self.path, "diff", "pedir mudança"))
        self.assertTrue(sessions.record_answer(self.path, "diff", "talvez"))       # an open answer counts too
        self.assertTrue(sessions.read_state(self.path).state["decisions"][0]["answer_open"])
        event = session_event(sessions.read_state(self.path).state, {})
        self.assertEqual(event, ("answered", ("diff", "talvez")))

    def test_texts_show_position_kind_why_and_order(self):
        state = sessions.read_state(self.path).state
        first = plain(text.detail_sections(entry_of(state, "diff"), state))
        self.assertIn("posição o resto depende do que você aprovar", first)
        self.assertIn("destrava Commit, Refaz", first)
        self.assertIn("arquivos src/", first)
        self.assertIn("vem depois de Commit", plain(text.detail_sections(entry_of(state, "push"), state)))
        self.assertIn("1 ⚠ Segurança: Revisar diff\no resto depende", plain(text.summary_sections(state)))

    def test_plain_text_and_check_list_the_queue_in_order(self):
        data = json.loads(self.path.read_text(encoding="utf-8"))
        write_spec(self.path, dict(data, queue=[told(item) for item in data["queue"]]))
        out = sessions.plain_text(sessions.discover(self.dir))
        self.assertIn("1. [Revisão] [SEGURANÇA] Revisar diff: pronto para você  ▶ próximo", out)
        self.assertIn("diff: git -c core.fsmonitor=false --no-pager diff --no-color --no-ext-diff --no-textconv HEAD -- src/",
                      out)
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(sessions.check(self.path), 0)
        self.assertIn("1 decisão(ões), 1 revisão(ões), 3 comando(s)", buf.getvalue())
        self.assertIn("Ordem da fila: 1. Revisar diff · 2. Commit", buf.getvalue())


@unittest.skipUnless(shutil.which("git"), "git not installed")
class DiffTest(SessionFixture):
    """The diff comes from a real repository: tracked changes and new files, or a ref range."""

    def git(self, *argv):
        subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", *argv], cwd=self.repo, check=True, capture_output=True)

    def setUp(self):
        super().setUp()
        self.repo = self.dir.parent / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.invalid")
        self.git("config", "user.name", "t")
        (self.repo / "a.txt").write_text("um\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        (self.repo / "a.txt").write_text("dois\n")
        (self.repo / "novo.txt").write_text("arquivo novo\n")

    def write(self, **extra):
        write_spec(self.path, spec3(review("diff", paths=["."], cwd=str(self.repo), **extra)))

    def test_uncommitted_changes_and_new_files(self):
        self.write()
        body, folder = core.review_diff(sessions.load(self.path), self.dir, "diff")
        self.assertEqual(folder, str(self.repo))
        self.assertIn("-um", body)
        self.assertIn("+dois", body)
        self.assertIn("+arquivo novo", body)

    def test_a_ref_range(self):
        self.git("commit", "-qam", "segundo")
        self.write(ref="HEAD~1..HEAD")
        body, _ = core.review_diff(sessions.load(self.path), self.dir, "diff")
        self.assertIn("+dois", body)
        self.assertNotIn("arquivo novo", body)

    def test_reading_a_review_writes_nothing_and_refuses_what_is_not_one(self):
        self.write()
        before = sorted(p.name for p in self.dir.iterdir())
        review_item, body = sessions.read_review(self.path, "diff")
        self.assertEqual(review_item["paths"], ["."])
        self.assertIn("+dois", body)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), before)
        self.assertIsNone(sessions.read_review(self.path, "nada"))
        self.path.chmod(0o666)
        self.assertIsNone(sessions.read_review(self.path, "diff"))       # a file others can write is not read

    def test_a_color_setting_of_the_person_does_not_reach_the_text(self):
        self.git("config", "color.diff", "always")
        self.write()
        self.assertNotIn("\x1b", sessions.read_review(self.path, "diff")[1])

    def test_the_repository_config_cannot_run_a_program(self):
        marker = self.dir.parent / "ran"
        self.git("config", "diff.external", f"touch {marker}")
        self.git("config", "core.fsmonitor", f"touch {marker}")
        self.write()
        core.review_diff(sessions.load(self.path), self.dir, "diff")
        self.assertFalse(marker.exists())


class ExampleTest(unittest.TestCase):
    def test_the_harness_example_is_a_valid_queue_with_every_kind(self):
        data = json.loads((REPO / "docs" / "harness" / "session.example.json").read_text(encoding="utf-8"))
        spec = core.parse(data)
        self.assertEqual(data["schema"], 3)
        self.assertEqual({q["kind"] for q in spec["queue"]}, {"decision", "command", "review"})
        self.assertEqual(core.unclear(spec), [])


@unittest.skipUnless(sessions.textual_available(), "Textual not installed (deps/arch/core.txt)")
class ReviewScreenTest(QueueFixture):
    def test_d_shows_the_diff_and_enter_approves(self):
        from redemoinho_cli.features.backlog.tui import screens as session_tui
        app = session_app()
        shown = []
        app.show_diff = lambda path, key: shown.append(key)

        async def drive():
            async with app.run_test(size=(100, 40)) as pilot:
                await open_session(pilot, app)
                await pilot.press("tab")
                await pilot.pause(0.2)
                self.assertEqual(app.screen.query_one("TabbedContent").active, "queue")
                await pilot.press("enter")                 # the review, first in the queue
                await pilot.pause(0.2)
                self.assertEqual(type(app.screen).__name__, "DecideScreen")
                await pilot.press("d")
                await pilot.pause(0.2)
                await pilot.press("enter")                 # first option: aprovar
                await pilot.pause(0.4)
                self.assertEqual(app.screen.queue[app.screen.query_one("#queue-list").index]["id"], "commit")

        asyncio.run(drive())
        self.assertEqual(shown, ["diff"])
        self.assertIn("demo-1 diff=aprovar", self.answers.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
