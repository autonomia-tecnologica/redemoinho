"""Command-to-command links (`requires`): order, cycle, lock and the words shown on the screen."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from redemoinho_cli.features.backlog import runner as core  # noqa: E402
from redemoinho_cli.features.backlog.tui import text  # noqa: E402
from session_fixtures import entry_of, plain  # noqa: E402
from test_session_core import Folder, spec_of  # noqa: E402


def task(name, **extra):
    return dict({"name": name, "argv": ["true"]}, **extra)


class RequiresTest(Folder):
    def parsed(self, *tasks):
        return core.parse(spec_of(tasks=list(tasks)))

    def test_requirement_comes_first_even_when_written_last(self):
        spec = self.parsed(task("b", requires=["a"]), task("a"), task("c"))
        self.assertEqual([t["name"] for t in spec["tasks"]], ["a", "b", "c"])

    def test_written_order_is_kept_when_nothing_forces_a_change(self):
        spec = self.parsed(task("z"), task("a"), task("m", requires=["z"]))
        self.assertEqual([t["name"] for t in spec["tasks"]], ["z", "a", "m"])

    def test_unknown_name_cycle_and_self_reference_are_refused(self):
        for tasks in ([task("a", requires=["nope"])],
                      [task("a", requires=["b"]), task("b", requires=["a"])],
                      [task("a", requires=["a"])]):
            with self.assertRaises(core.SpecError):
                self.parsed(*tasks)

    def test_command_stays_blocked_until_the_requirement_ran_ok(self):
        spec = self.parsed(task("a"), task("b", requires=["a"]))
        self.quiet(core.run, spec, self.dir, "b")
        self.assertEqual(core.results(self.dir, "sess-1")["b"]["exit"], core.BLOCKED_CODE)
        before = core.state(spec, self.dir)["tasks"][1]
        self.assertTrue(before["blocked"])
        self.assertEqual(before["waiting_tasks"], ["a"])
        self.quiet(core.run, spec, self.dir, "a")
        after = core.state(spec, self.dir)["tasks"][1]
        self.assertFalse(after["blocked"])

    def test_tolerated_failure_releases_the_next_command(self):
        spec = self.parsed(task("a", argv=["false"], tolerate_failure=True), task("b", requires=["a"]))
        self.quiet(core.run, spec, self.dir, "a")
        self.assertFalse(core.state(spec, self.dir)["tasks"][1]["blocked"])

    def test_queue_never_shows_done_a_task_whose_decision_is_still_locked(self):
        # a `diff` that exits 1 is shown done by tolerate_failure, but a decision `after` it opens only on
        # an ok result: the queue must agree with the lock, never "done" above a decision that waits for it
        from redemoinho_cli.features.backlog import queue
        for tolerate in (True, False):
            spec = core.parse(spec_of(
                tasks=[task("a", argv=["false"], tolerate_failure=tolerate)],
                decisions=[{"key": "d", "question": "ok?", "options": ["sim"], "after": ["a"]}]))
            self.quiet(core.run, spec, self.dir, "a")
            st = core.state(spec, self.dir)
            by_id = {e["id"]: e for e in queue.entries(st)}
            self.assertTrue(st["decisions"][0]["locked"])
            self.assertEqual(by_id["a"]["status"], "failed")
            self.assertEqual(by_id["d"]["status"], "waiting")

    def test_screen_says_what_it_runs_after_and_what_it_releases(self):
        spec = self.parsed(task("a", label="Primeiro"), task("b", label="Segundo", requires=["a"]))
        st = core.state(spec, self.dir)
        first = plain(text.detail_sections(entry_of(st, "a"), st))
        second = plain(text.detail_sections(entry_of(st, "b"), st))
        self.assertIn("destrava Segundo", first)
        self.assertIn("vem depois de Primeiro", second)
        self.assertIn("espera: Primeiro", second.split("O que foi feito")[0])     # next to the question, not only below


class TypedAheadTest(Folder):
    def test_keys_typed_before_the_task_are_dropped_on_a_terminal(self):
        import unittest.mock as mock
        spec = core.parse(spec_of(tasks=[task("a")]))
        with mock.patch("os.isatty", return_value=True), \
                mock.patch("termios.tcflush") as flush:
            self.quiet(core.run, spec, self.dir, "a")
        flush.assert_called_once()

    def test_nothing_is_flushed_without_a_terminal(self):
        import unittest.mock as mock
        spec = core.parse(spec_of(tasks=[task("a")]))
        with mock.patch("os.isatty", return_value=False), \
                mock.patch("termios.tcflush") as flush:
            self.quiet(core.run, spec, self.dir, "a")
        flush.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class DiscardedCommandTest(Folder):
    """A command released by one answer disappears with another; what waited for it must not stay stuck."""

    D = {"key": "d", "question": "q?", "options": ["sim", "nao"], "recommended": "sim"}

    def parsed(self, tasks, extra=()):
        return core.parse(spec_of(decisions=[dict(self.D), *extra], tasks=tasks))

    def test_decision_does_not_wait_for_a_discarded_command(self):
        waiting = {"key": "e", "question": "q?", "options": ["a", "b"], "recommended": "a", "after": ["x"]}
        spec = self.parsed([task("x", needs="d=sim")], [waiting])
        self.assertFalse(core.record(spec, self.dir, "e", "a"), "locked while x may still run")
        self.assertTrue(core.record(spec, self.dir, "d", "nao"))
        self.assertTrue(core.record(spec, self.dir, "e", "a"), "x was discarded, nothing to wait for")
        self.assertEqual(core.answers(spec, self.dir)["e"], "a")

    def test_command_requiring_a_discarded_one_is_discarded_too(self):
        spec = self.parsed([task("x", needs="d=sim"), task("y", requires=["x"]), task("z", requires=["y"])])
        core.record(spec, self.dir, "d", "nao")
        from redemoinho_cli.features.backlog import state as session_state
        state = core.state(spec, self.dir)
        names = [t["name"] for t in session_state.live_tasks(state)]
        self.assertEqual(names, [])
        self.assertEqual(core.dead_tasks(spec, core.answers(spec, self.dir)), {"x", "y", "z"})

    def test_everything_stays_live_with_the_matching_answer(self):
        spec = self.parsed([task("x", needs="d=sim"), task("y", requires=["x"])])
        core.record(spec, self.dir, "d", "sim")
        from redemoinho_cli.features.backlog import state as session_state
        self.assertEqual([t["name"] for t in session_state.live_tasks(core.state(spec, self.dir))], ["x", "y"])
