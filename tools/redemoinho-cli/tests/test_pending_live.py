"""`redemoinho pending` in a real pty (24x80): live output, keyboard on stdin, pager only when the
output does not fit, the task's exit code and the Enter prompt back. Fake tasks in a temporary
folder that stands in for `pending/`; nothing touches the real one.
"""
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_pending import ROOT, TEMPLATE_DIR, PendingFixture  # noqa: E402


LIVE = """#!/usr/bin/env bash
export PENDING_DIR=$(cd "$(dirname "$0")" && pwd)
exec python3 - "$@" <<'PY'
import sys
sys.path.insert(0, {template!r})
from pendencia import Pending
p = Pending("Ao vivo", "live-1")
p.task("rapida", "termina logo", ["true"])
p.task("longa", "200 linhas", ["seq", "1", "200"])
p.task("falha", "sai com 3", ["sh", "-c", "echo vai-falhar; exit 3"])
p.task("pergunta", "le do teclado", ["sh", "-c", "printf 'dig%s: ' ite; read x; echo leu=$x"])
p.main()
PY
"""

DRIVER = """import sys
sys.path.insert(0, {src!r})
import pending
pending.BASE = pending.Path({base!r})
code = pending.run_and_wait({path!r}, sys.argv[1], prompt="TECLE-ENTER")
print("FIM code=%d" % code)
"""

FAKE_PAGER = """#!/bin/sh
echo "PAGER_RAN $(wc -l < "$1")"
exit 7
"""


@unittest.skipUnless(shutil.which("script") and sys.platform.startswith("linux"),
                     "util-linux script is not installed")
class LiveTerminalTest(PendingFixture):
    """Real pty (24x80): live output, keyboard on stdin, pager only when it does not fit."""

    ROWS, COLS = 24, 80

    def setUp(self):
        super().setUp()
        self.path.write_text(LIVE.format(template=str(TEMPLATE_DIR)), encoding="utf-8")
        self.driver = self.dir / "driver.py"
        self.driver.write_text(DRIVER.format(src=str(ROOT / "src"), path=str(self.path),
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
        self.assertIn("rapida ok exit=0", self.log.read_text(encoding="utf-8"))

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
