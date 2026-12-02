"""Template padrão de pendência (docs/harness/pendencia.py): saída, log puro e NO_COLOR."""

import importlib.util
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

SRC = Path(__file__).resolve().parents[3] / "docs" / "harness" / "pendencia.py"


def load():
    spec = importlib.util.spec_from_file_location("pendencia", SRC)
    mod = importlib.util.module_from_spec(spec)
    import sys
    sys.modules["pendencia"] = mod
    spec.loader.exec_module(mod)
    return mod


class PendingTemplate(unittest.TestCase):
    def setUp(self):
        self.mod = load()
        self.tmp = tempfile.TemporaryDirectory()
        self.mod.LOG = Path(self.tmp.name) / "p.log"
        self.mod.DECISOES = Path(self.tmp.name) / "p.dec"
        self.p = self.mod.Pending("Titulo", "sess-1")
        self.p.task("boa", "ok", ["true"])
        self.p.task("ruim", "falha", ["false"], admin=True)
        self.p.task("depois", "nao roda", ["true"])

    def tearDown(self):
        self.tmp.cleanup()

    def run_all_output(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = self.p.run_all()
        return code, buf.getvalue()

    def test_list_shows_command_and_admin(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.p.show_list()
        out = buf.getvalue()
        self.assertIn("PENDÊNCIA", out)
        self.assertIn("[admin]", out)
        self.assertIn("$ false", out)

    def test_run_all_stops_on_failure_and_logs_plain(self):
        code, out = self.run_all_output()
        self.assertEqual(code, 1)
        self.assertIn("✔", out)
        self.assertIn("✘", out)
        self.assertIn("(não rodou)", out)
        log = self.mod.LOG.read_text().splitlines()
        self.assertEqual(len(log), 2)
        self.assertTrue(log[0].endswith("sess-1 boa ok exit=0"))
        self.assertTrue(log[1].endswith("sess-1 ruim falhou exit=1"))
        self.assertNotIn("\033", self.mod.LOG.read_text())

    def test_no_color_outside_tty(self):
        _, out = self.run_all_output()
        self.assertNotIn("\033", out)

    def test_unknown_target(self):
        with self.assertRaises(SystemExit) as cm:
            self.p.main(["nada"])
        self.assertEqual(cm.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
