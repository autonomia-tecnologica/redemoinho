"""`redemoinho 3d`: the local viewer serves only the viewer, the tokens and the named GLB."""
import http.client
import io
import json
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
sys.path.insert(0, str(ROOT / "src"))

import view3d_cmd  # noqa: E402

GLB = b"glTF\x02\x00\x00\x00fake"


class ViewerServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.glb = Path(cls.tmp.name) / "box.glb"
        cls.glb.write_bytes(GLB)
        (Path(cls.tmp.name) / "secret.txt").write_text("nope")
        cls.server, cls.url = view3d_cmd.make_server(cls.glb)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def get(self, path, host=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.putrequest("GET", path, skip_host=True)
        conn.putheader("Host", host or f"127.0.0.1:{self.port}")
        conn.endheaders()
        res = conn.getresponse()
        body = res.read()
        conn.close()
        return res.status, body

    def test_binds_loopback_only(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_serves_viewer_page_with_import_map(self):
        status, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn(b"importmap", body)

    def test_serves_vendored_three_without_a_cdn(self):
        status, _ = self.get("/vendor/three/three.module.js")
        self.assertEqual(status, 200)
        page = (view3d_cmd.VIEWER / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("http://", page.replace("http://www.w3.org", ""))
        self.assertNotIn("https://", page)

    def test_serves_the_named_glb_and_its_state(self):
        status, body = self.get("/model.glb?v=1")
        self.assertEqual((status, body), (200, GLB))
        status, body = self.get("/api/state")
        info = json.loads(body)
        self.assertEqual((status, info["name"], info["size"]), (200, "box.glb", len(GLB)))

    def test_state_changes_when_the_file_changes(self):
        before = json.loads(self.get("/api/state")[1])["mtime_ns"]
        self.glb.write_bytes(GLB + b"more")
        after = json.loads(self.get("/api/state")[1])["mtime_ns"]
        self.glb.write_bytes(GLB)
        self.assertNotEqual(before, after)

    def test_serves_tokens_and_viewer_strings(self):
        self.assertEqual(self.get("/tokens.css")[0], 200)
        self.assertEqual(self.get("/i18n/pt-BR.json")[0], 200)

    def test_refuses_other_files_and_traversal(self):
        for path in ("/../../../etc/passwd", "/..%2f..%2fetc%2fpasswd", "/%2e%2e/%2e%2e/README.md",
                     "/secret.txt", "/vendor/", "/missing.js"):
            self.assertEqual(self.get(path)[0], 404, path)

    def test_refuses_foreign_host_header(self):
        self.assertEqual(self.get("/", host="evil.example")[0], 403)
        self.assertEqual(self.get("/api/state", host=f"evil.example:{self.port}")[0], 403)

    def test_viewer_files_have_no_fixed_colors(self):
        css = (view3d_cmd.VIEWER / "viewer.css").read_text(encoding="utf-8")
        import re
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", css), [])


class MainTest(unittest.TestCase):
    def run_main(self, args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = view3d_cmd.main(args, opener=lambda url: self.opened.append(url))
        return code, out.getvalue(), err.getvalue()

    def setUp(self):
        self.opened = []

    def test_rejects_non_glb_and_missing_file(self):
        code, _, err = self.run_main(["model.stl"])
        self.assertEqual(code, 2)
        self.assertIn("GLB", err)
        code, _, err = self.run_main(["/nonexistent/none.glb"])
        self.assertEqual(code, 1)
        self.assertEqual(self.opened, [])

    def test_opens_default_browser_with_the_url_then_stops_on_ctrl_c(self):
        with tempfile.TemporaryDirectory() as tmp:
            glb = Path(tmp) / "a.glb"
            glb.write_bytes(GLB)
            real = view3d_cmd.http.server.ThreadingHTTPServer.serve_forever

            def interrupted(self, *a, **k):
                raise KeyboardInterrupt

            view3d_cmd.http.server.ThreadingHTTPServer.serve_forever = interrupted
            try:
                code, out, _ = self.run_main([str(glb)])
            finally:
                view3d_cmd.http.server.ThreadingHTTPServer.serve_forever = real
        self.assertEqual(code, 0)
        self.assertEqual(len(self.opened), 1)
        self.assertTrue(self.opened[0].startswith("http://127.0.0.1:"))
        self.assertIn(self.opened[0], out)

    def test_no_open_prints_address_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            glb = Path(tmp) / "a.glb"
            glb.write_bytes(GLB)
            real = view3d_cmd.http.server.ThreadingHTTPServer.serve_forever
            view3d_cmd.http.server.ThreadingHTTPServer.serve_forever = lambda self, *a, **k: (_ for _ in ()).throw(KeyboardInterrupt())
            try:
                code, out, _ = self.run_main([str(glb), "--no-open"])
            finally:
                view3d_cmd.http.server.ThreadingHTTPServer.serve_forever = real
        self.assertEqual((code, self.opened), (0, []))
        self.assertIn("http://127.0.0.1:", out)


class DispatcherTest(unittest.TestCase):
    def test_3d_is_registered_and_dispatchable(self):
        commands = json.loads((ROOT / "commands.json").read_text(encoding="utf-8"))["commands"]
        self.assertTrue(commands["3d"]["builtin"])
        import cli
        self.assertIs(cli.COMMANDS["3d"], view3d_cmd.main)

    def test_name_rule_still_blocks_path_and_shell_characters(self):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("redemoinho_dispatcher", str(ROOT / "redemoinho"))
        spec = importlib.util.spec_from_loader("redemoinho_dispatcher", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        for ok in ("3d", "backlog", "claude-statusline"):
            self.assertTrue(mod.NAME_RE.match(ok), ok)
        for bad in ("-3d", "../3d", "3d;ls", "3D", "3 d", ""):
            self.assertFalse(mod.NAME_RE.match(bad), bad)


if __name__ == "__main__":
    unittest.main()
