"""clipboard.copy_text and the copy retry: the command that puts plain text on the OS clipboard and
the best-effort read-back that decides whether it gets one more attempt.

Nothing here touches a real clipboard: the platform, the tools and the subprocess are patched, and
the built argv and stdin are inspected.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import clipboard  # noqa: E402


def which_for(*commands):
    def which(name):
        return f"/usr/bin/{name}" if name in commands else None
    return which


class CopyTextCommandTest(unittest.TestCase):
    def test_darwin_uses_pbcopy_with_utf8_stdin(self):
        cmd, data = clipboard.build_text_command("/tmp/Relatório final.pdf", platform="darwin")
        self.assertEqual(cmd, ["pbcopy"])
        self.assertEqual(data, "/tmp/Relatório final.pdf".encode("utf-8"))

    def test_linux_wayland_uses_wl_copy_as_text_plain(self):
        cmd, data = clipboard.build_text_command("/tmp/a b.pdf", platform="linux",
                                                 which=which_for("wl-copy", "xclip"))
        self.assertEqual(cmd, ["wl-copy", "--type", "text/plain"])
        self.assertEqual(data, b"/tmp/a b.pdf")

    def test_linux_x11_uses_xclip_clipboard_as_text_plain(self):
        cmd, data = clipboard.build_text_command("/tmp/a.pdf", platform="linux",
                                                 which=which_for("xclip"))
        self.assertEqual(cmd, ["xclip", "-selection", "clipboard", "-t", "text/plain"])
        self.assertEqual(data, b"/tmp/a.pdf")

    def test_no_tool_returns_none(self):
        self.assertIsNone(clipboard.build_text_command("/tmp/a.pdf", platform="linux",
                                                       which=which_for()))

    def test_unknown_platform_returns_none(self):
        self.assertIsNone(clipboard.build_text_command("/tmp/a.pdf", platform="win32",
                                                       which=which_for("xclip")))

    def test_copy_text_runs_the_built_command(self):
        with mock.patch.object(clipboard, "build_text_command",
                               return_value=(["pbcopy"], b"/tmp/a.pdf")) as build, \
                mock.patch.object(clipboard, "_run", return_value=True) as run:
            self.assertEqual(clipboard.copy_text("/tmp/a.pdf"), "text")
        build.assert_called_once_with("/tmp/a.pdf")
        run.assert_called_once_with(["pbcopy"], b"/tmp/a.pdf")

    def test_copy_text_without_tool_returns_none_and_runs_nothing(self):
        with mock.patch.object(clipboard, "build_text_command", return_value=None), \
                mock.patch.object(clipboard, "_run") as run:
            self.assertIsNone(clipboard.copy_text("/tmp/a.pdf"))
        run.assert_not_called()

    def test_copy_text_returns_none_when_the_tool_fails(self):
        with mock.patch.object(clipboard, "build_text_command",
                               return_value=(["xclip"], b"x")), \
                mock.patch.object(clipboard, "_run", return_value=False):
            self.assertIsNone(clipboard.copy_text("/tmp/a.pdf"))


class ReadCommandTest(unittest.TestCase):
    def test_xclip_reads_the_same_selection_and_type(self):
        built = (["xclip", "-selection", "clipboard", "-t", "text/uri-list"], b"x")
        self.assertEqual(
            clipboard.build_read_command(built[0], which_for("xclip")),
            ["xclip", "-o", "-selection", "clipboard", "-t", "text/uri-list"])

    def test_wl_copy_reads_with_wl_paste_and_the_same_type(self):
        built = (["wl-copy", "--type", "text/plain"], b"x")
        self.assertEqual(clipboard.build_read_command(built[0], which_for("wl-copy", "wl-paste")),
                         ["wl-paste", "--type", "text/plain"])

    def test_wl_copy_without_wl_paste_has_no_reader(self):
        self.assertIsNone(clipboard.build_read_command(["wl-copy", "--type", "text/plain"],
                                                       which_for("wl-copy")))

    def test_macos_and_unknown_tools_have_no_reader(self):
        self.assertIsNone(clipboard.build_read_command(["osascript", "-e", "x"],
                                                       which_for("xclip", "wl-paste")))
        self.assertIsNone(clipboard.build_read_command([]))

    def test_the_verify_timeout_is_short(self):
        self.assertLessEqual(clipboard.VERIFY_TIMEOUT, 2)


class VerifyTest(unittest.TestCase):
    BUILT = (["xclip", "-selection", "clipboard", "-t", "text/plain"], b"/tmp/a.pdf")

    def test_matching_content_is_a_match(self):
        completed = mock.Mock(stdout=b"/tmp/a.pdf\n")
        with mock.patch.object(clipboard.shutil, "which", which_for("xclip")), \
                mock.patch.object(clipboard.subprocess, "run",
                                   return_value=completed) as run:
            self.assertTrue(clipboard._verify(self.BUILT, b"/tmp/a.pdf"))
        self.assertEqual(run.call_args[0][0],
                         ["xclip", "-o", "-selection", "clipboard", "-t", "text/plain"])
        self.assertEqual(run.call_args[1]["timeout"], clipboard.VERIFY_TIMEOUT)

    def test_different_content_is_a_divergence(self):
        completed = mock.Mock(stdout=b"/tmp/b.pdf")
        with mock.patch.object(clipboard.shutil, "which", which_for("xclip")), \
                mock.patch.object(clipboard.subprocess, "run", return_value=completed):
            self.assertFalse(clipboard._verify(self.BUILT, b"/tmp/a.pdf"))

    def test_a_reader_error_is_a_divergence_and_does_not_raise(self):
        with mock.patch.object(clipboard.shutil, "which", which_for("xclip")), \
                mock.patch.object(clipboard.subprocess, "run",
                                   side_effect=clipboard.subprocess.TimeoutExpired("xclip", 2)):
            self.assertFalse(clipboard._verify(self.BUILT, b"/tmp/a.pdf"))

    def test_without_a_reader_there_is_nothing_to_check(self):
        with mock.patch.object(clipboard.subprocess, "run") as run:
            self.assertTrue(clipboard._verify(("osascript", "-e", "x"), None))
        run.assert_not_called()


class CopyRetryTest(unittest.TestCase):
    """copy_file and copy_text: at most two attempts, the second only after a failure."""

    BUILT = (["xclip", "-selection", "clipboard", "-t", "text/plain"], b"/tmp/a.pdf")

    def copy_with(self, build, run_effects, verify_effects=(True,)):
        stack = [mock.patch.object(clipboard, build, return_value=self.BUILT),
                 mock.patch.object(clipboard, "_run", side_effect=run_effects),
                 mock.patch.object(clipboard, "_verify", side_effect=list(verify_effects))]
        started = [patch.start() for patch in stack]
        for patch in stack:
            self.addCleanup(patch.stop)
        return started[1], started[2]

    def test_success_on_the_first_attempt_does_not_retry(self):
        for build, result in (("build_command", "file"), ("build_text_command", "text")):
            with self.subTest(build=build):
                run, verify = self.copy_with(build, [True])
                copy = clipboard.copy_file if build == "build_command" else clipboard.copy_text
                self.assertEqual(copy("/tmp/a.pdf"), result)
                self.assertEqual(run.call_count, 1)
                verify.assert_called_once()

    def test_a_failed_first_attempt_is_retried(self):
        for build, result in (("build_command", "file"), ("build_text_command", "text")):
            with self.subTest(build=build):
                run, verify = self.copy_with(build, [False, True])
                copy = clipboard.copy_file if build == "build_command" else clipboard.copy_text
                self.assertEqual(copy("/tmp/a.pdf"), result)
                self.assertEqual(run.call_count, 2)
                self.assertEqual(verify.call_count, 1)

    def test_two_failures_return_none(self):
        for build in ("build_command", "build_text_command"):
            with self.subTest(build=build):
                run, verify = self.copy_with(build, [False, False])
                copy = clipboard.copy_file if build == "build_command" else clipboard.copy_text
                self.assertIsNone(copy("/tmp/a.pdf"))
                self.assertEqual(run.call_count, 2)
                verify.assert_not_called()

    def test_a_divergent_read_is_retried(self):
        for build, result in (("build_command", "file"), ("build_text_command", "text")):
            with self.subTest(build=build):
                run, verify = self.copy_with(build, [True, True], verify_effects=(False, True))
                copy = clipboard.copy_file if build == "build_command" else clipboard.copy_text
                self.assertEqual(copy("/tmp/a.pdf"), result)
                self.assertEqual(run.call_count, 2)
                self.assertEqual(verify.call_count, 2)

    def test_a_read_back_that_never_matches_stops_at_two_attempts(self):
        run, verify = self.copy_with("build_text_command", [True, True],
                                     verify_effects=(False, False))
        self.assertIsNone(clipboard.copy_text("/tmp/a.pdf"))
        self.assertEqual(run.call_count, 2)
        self.assertEqual(verify.call_count, 2)

    def test_without_a_reader_the_exit_code_is_enough(self):
        built = (["wl-copy", "--type", "text/plain"], b"/tmp/a.pdf")
        with mock.patch.object(clipboard, "build_text_command", return_value=built), \
                mock.patch.object(clipboard, "_run", return_value=True) as run, \
                mock.patch.object(clipboard.shutil, "which", which_for("wl-copy")):
            self.assertEqual(clipboard.copy_text("/tmp/a.pdf"), "text")
        run.assert_called_once()

    def test_no_tool_does_not_attempt_anything(self):
        with mock.patch.object(clipboard, "build_command", return_value=None), \
                mock.patch.object(clipboard, "_run") as run:
            self.assertIsNone(clipboard.copy_file("/tmp/a.pdf"))
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
