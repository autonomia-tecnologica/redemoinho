"""`redemoinho backlog`: confiança do arquivo e da pasta (dono, modo, link, script antigo)."""

import io
import os
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_fixtures import (  # noqa: E402
    sessions,
    SessionFixture,
)
from redemoinho_cli.features.backlog import command as backlog_cmd  # noqa: E402


class TrustTest(SessionFixture):
    def test_own_file_is_trusted(self):
        self.assertTrue(sessions.trusted(self.path))

    def test_writable_by_others_is_not_trusted(self):
        self.path.chmod(0o666)
        self.assertFalse(sessions.trusted(self.path))
        self.assertEqual(sessions.read_state(self.path).problem, "sessions.problem.untrusted")

    def test_other_owner_is_not_trusted(self):
        self.assertFalse(sessions.trusted(self.path, uid=os.getuid() + 1))

    def test_symlink_is_not_trusted(self):
        link = self.dir / "sessao-link.json"
        link.symlink_to(self.path)
        self.assertFalse(sessions.trusted(link))

    def test_a_script_from_the_old_format_is_shown_as_a_problem_and_never_run(self):
        legacy = self.dir / "sessao-old.sh"
        legacy.write_text("#!/usr/bin/env bash\ntouch " + str(self.dir / "RAN") + "\n")
        legacy.chmod(0o600)
        entry = sessions.read_state(legacy)
        self.assertEqual(entry.problem, "sessions.problem.legacy")
        self.assertIn(".json", entry.why)
        self.assertEqual(sessions.run_task(legacy, "x", caller=self.fail_runner), 126)
        self.assertEqual([e.path.name for e in sessions.discover(self.dir)],
                         ["sessao-demo-1.json", "sessao-old.sh"])
        self.assertFalse((self.dir / "RAN").exists())

    def test_a_file_that_is_not_valid_says_what_is_wrong(self):
        bad = self.dir / "sessao-bad.json"
        bad.write_text('{"schema": 2, "title": "x", "session": "a b", "tasks": []}')
        bad.chmod(0o600)
        entry = sessions.read_state(bad)
        self.assertEqual(entry.problem, "sessions.problem.invalid")
        self.assertIn("no spaces", entry.why)
        notjson = self.dir / "sessao-notjson.json"
        notjson.write_text("isso não é json")
        notjson.chmod(0o600)
        self.assertIn("JSON", sessions.read_state(notjson).why)

    def test_untrusted_file_is_not_run_nor_answered(self):
        self.path.chmod(0o666)
        self.assertEqual(sessions.run_task(self.path, "eco", caller=self.fail_runner), 126)
        self.assertFalse(sessions.record_answer(self.path, "modo", "agora"))


class FolderTest(SessionFixture):
    """`backlog/` itself: mode 0700, the person's, no symlink; only files directly inside it."""

    def main_plain(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = backlog_cmd.main(["--plain"])
        return code, out.getvalue(), err.getvalue()

    def test_good_folder_has_no_problem(self):
        self.assertIsNone(sessions.folder_problem())
        self.assertIsNone(sessions.folder_problem(self.dir.parent / "missing"))   # created on demand
        self.assertEqual(sessions.discover(self.dir.parent / "missing"), [])

    def test_wrong_mode_is_refused_and_says_how_to_fix(self):
        for mode in (0o755, 0o770, 0o750, 0o711):
            self.dir.chmod(mode)
            self.assertIn(f"chmod 700 {self.dir}", sessions.folder_problem())
            self.assertFalse(sessions.trusted(self.path))
            self.assertEqual(sessions.discover(), [])
            self.assertEqual(sessions.run_task(self.path, "eco", caller=self.fail_runner), 126)
            self.assertFalse(sessions.record_answer(self.path, "modo", "agora"))
        code, out, err = self.main_plain()
        self.assertEqual((code, out), (1, ""))
        self.assertIn("0711", err)
        self.assertFalse(self.log.exists())
        self.dir.chmod(0o700)
        self.assertTrue(sessions.trusted(self.path))

    def test_symlinked_folder_is_refused(self):
        link = self.dir.parent / "link"
        link.symlink_to(self.dir, target_is_directory=True)
        self.assertIn("symlink", sessions.folder_problem(link))
        self.assertEqual(sessions.discover(link), [])
        self.assertFalse(sessions.trusted(link / self.path.name, base=link))
        sessions.BASE = link
        self.assertEqual(self.main_plain()[0], 1)

    def test_symlink_higher_in_the_path_is_refused(self):
        real = self.dir.parent / "real"
        real.mkdir()
        (real / "backlog").mkdir(mode=0o700)
        target = real / "backlog" / self.path.name
        target.write_text(self.path.read_text(encoding="utf-8"), encoding="utf-8")
        target.chmod(0o600)
        hop = self.dir.parent / "hop"
        hop.symlink_to(real, target_is_directory=True)
        self.assertIsNotNone(sessions.folder_problem(hop / "backlog"))
        self.assertFalse(sessions.trusted(hop / "backlog" / self.path.name, base=hop / "backlog"))

    def test_folder_of_another_owner_is_refused(self):
        problem = sessions.folder_problem(uid=os.getuid() + 1)
        self.assertIn("não é sua", problem)
        self.assertFalse(sessions.trusted(self.path, uid=os.getuid() + 1))

    def test_file_writable_by_group_or_others_is_refused(self):
        for mode in (0o620, 0o602, 0o666):
            self.path.chmod(mode)
            self.assertFalse(sessions.trusted(self.path))
            self.assertEqual(sessions.read_state(self.path).problem,
                             "sessions.problem.untrusted")

    def test_file_outside_backlog_is_never_read_nor_run(self):
        outside = self.dir.parent / self.path.name
        outside.write_text(self.path.read_text(encoding="utf-8"), encoding="utf-8")
        outside.chmod(0o600)
        self.assertFalse(sessions.trusted(outside))
        self.assertEqual(sessions.read_state(outside).problem,
                         "sessions.problem.outside")
        self.assertEqual(sessions.run_task(outside, "eco", caller=self.fail_runner), 126)
        self.assertFalse(sessions.record_answer(outside, "modo", "agora"))
        nested = self.dir / "sub"
        nested.mkdir(mode=0o700)
        (nested / self.path.name).write_text("x", encoding="utf-8")
        self.assertFalse(sessions.trusted(nested / self.path.name))
        self.assertEqual([e.path.name for e in sessions.discover()], [self.path.name])

    def test_directory_named_like_a_session_file_is_refused(self):
        fake = self.dir / "sessao-fake.json"
        fake.mkdir(mode=0o700)
        self.assertFalse(sessions.trusted(fake))

    def fail_runner(self, *_a, **_k):
        raise AssertionError("must not run the script")
