"""`redemoinho backlog` in a real pty (24x80): live output, keyboard on stdin, pager only when the
output does not fit, the task's exit code and the Enter prompt back. Fake tasks in a temporary
folder that stands in for `backlog/`; nothing touches the real one.
"""
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_fixtures import ROOT, SessionFixture, write_spec  # noqa: E402


LIVE = {
    "schema": 2, "title": "Ao vivo", "session": "live-1",
    "tasks": [
        {"name": "rapida", "description": "termina logo", "argv": ["true"]},
        {"name": "longa", "description": "200 linhas", "argv": ["seq", "1", "200"]},
        {"name": "falha", "description": "sai com 3", "argv": ["sh", "-c", "echo vai-falhar; exit 3"]},
        {"name": "pergunta", "description": "le do teclado",
         "argv": ["sh", "-c", "printf 'dig%s: ' ite; read x; echo leu=$x"]}],
}

DRIVER = """import sys
sys.path.insert(0, {src!r})
from redemoinho_cli.features.backlog import model as sessions
sessions.BASE = sessions.Path({base!r})
code = sessions.run_and_wait({path!r}, sys.argv[1], prompt="TECLE-ENTER")
print("FIM code=%d" % code)
"""

FAKE_PAGER = """#!/bin/sh
echo "PAGER_RAN $(wc -l < "$1")"
exit 7
"""


@unittest.skipUnless(shutil.which("script") and sys.platform.startswith("linux"),
                     "util-linux script is not installed")
class LiveTerminalTest(SessionFixture):
    """Real pty (24x80): live output, keyboard on stdin, pager only when it does not fit."""

    ROWS, COLS = 24, 80

    def setUp(self):
        super().setUp()
        write_spec(self.path, LIVE)
        self.driver = self.dir / "driver.py"
        self.driver.write_text(DRIVER.format(src=str(ROOT), path=str(self.path),
                                             base=str(self.dir)),
                               encoding="utf-8")
        self.pager = self.dir / "fake-pager"
        self.pager.write_text(FAKE_PAGER, encoding="utf-8")
        self.pager.chmod(0o700)

    def spawn(self, task):
        import fcntl
        import pty
        import struct
        import termios
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", self.ROWS, self.COLS, 0, 0))
        env = {k: v for k, v in os.environ.items() if k not in ("LINES", "COLUMNS", "NO_COLOR")}
        env.update(PAGER=str(self.pager), TERM="xterm")
        proc = subprocess.Popen([sys.executable, str(self.driver), task], stdin=slave, stdout=slave,
                                stderr=slave, env=env, cwd=self.dir, start_new_session=True)
        os.close(slave)
        self.addCleanup(os.close, master)
        self.addCleanup(lambda: proc.poll() is None and proc.kill())
        self.master, self.proc, self.seen = master, proc, b""
        return proc

    def expect(self, text, timeout=10):
        import select
        import time
        deadline = time.monotonic() + timeout
        while text.encode() not in self.seen:
            left = deadline - time.monotonic()
            if left <= 0:
                self.fail(f"{text!r} did not show up; screen so far: {self.seen[-600:]!r}")
            ready, _, _ = select.select([self.master], [], [], left)
            if ready:
                try:
                    chunk = os.read(self.master, 65536)
                except OSError:
                    chunk = b""
                if not chunk:
                    self.fail(f"{text!r} did not show up before the end: {self.seen[-600:]!r}")
                self.seen += chunk

    def send(self, keys):
        os.write(self.master, keys.encode())

    def finish(self, code):
        self.expect("TECLE-ENTER")                    # the Enter prompt comes back
        self.send("\r")
        self.expect(f"FIM code={code}")
        self.assertEqual(self.proc.wait(timeout=10), 0)

    def test_quick_task_ends_fast_without_pager(self):
        import time
        t0 = time.monotonic()
        self.spawn("rapida")
        self.finish(0)
        self.assertLess(time.monotonic() - t0, 10)
        self.assertNotIn(b"PAGER_RAN", self.seen)
        self.assertIn("rapida ok saida=saida-live-1-rapida.txt exit=0", self.log.read_text(encoding="utf-8"))

    def test_long_output_scrolls_live_then_pages(self):
        self.spawn("longa")
        self.expect("200\r\n")                        # live, before any pager
        self.expect("PAGER_RAN")                       # 200 lines do not fit in 24 rows
        self.finish(0)                                 # the pager's exit 7 is not the code

    def test_failing_task_keeps_its_exit_code(self):
        self.spawn("falha")
        self.expect("vai-falhar")
        self.finish(3)
        self.assertNotIn(b"PAGER_RAN", self.seen)
        self.assertIn("falha falhou saida=saida-live-1-falha.txt exit=3", self.log.read_text(encoding="utf-8"))
        self.assertIn("vai-falhar", (self.dir / "saida-live-1-falha.txt").read_text(encoding="utf-8"))

    def test_task_reads_the_keyboard(self):
        self.spawn("pergunta")
        self.expect("digite: ")
        self.send("abc\r")
        self.expect("leu=abc")
        self.finish(0)


if __name__ == "__main__":
    unittest.main()
