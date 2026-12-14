"""The local page: host, token and origin checks, and only declared actions."""

import http.client
import json
import sys
import threading
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[5] / "tools/desktop/redemoinho-cli"
sys.path[:0] = [str(CLI)]

from redemoinho_cli.ui.web import declaration, server  # noqa: E402

TOKEN = "t" * 32


class PageTest(unittest.TestCase):
    def setUp(self):
        self.saved, self.ran = [], []
        page = server.Page(
            declaration=CLI / "crossing/ui.json", text=lambda key: key, values=lambda: {"a": 1},
            save=lambda data: self.saved.append(data), revision=lambda: "1", state=dict,
            actions={"flash": lambda body: (self.ran.append(body) or True, "ok")})
        self.server = server.make_server(page, Path("/nonexistent"), TOKEN)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def call(self, method, path, body=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        sent = {"Host": f"127.0.0.1:{self.port}", "X-Redemoinho-Token": TOKEN,
                "Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json", **headers}
        connection.request(method, path, body and json.dumps(body), sent)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response.status, data

    def test_serves_only_its_files(self):
        self.assertEqual(self.call("GET", "/")[0], 200)
        self.assertEqual(self.call("GET", "/static/page.js")[0], 200)
        self.assertEqual(self.call("GET", "/static/text.js")[0], 200)
        self.assertEqual(self.call("GET", "/static/../server.py")[0], 404)

    def test_refuses_other_host_token_and_origin(self):
        self.assertEqual(self.call("GET", "/", Host="evil.example")[0], 403)
        self.assertEqual(self.call("GET", "/api/page", **{"X-Redemoinho-Token": "x"})[0], 403)
        self.assertEqual(self.call("POST", "/api/actions/flash", {}, Origin="http://evil.example")[0], 403)
        self.assertEqual(self.ran, [])

    def test_saves_and_runs_only_what_is_declared(self):
        self.assertEqual(self.call("PUT", "/api/config", {"revision": "0", "values": 1})[0], 409)
        self.assertEqual(self.call("PUT", "/api/config", {"revision": "1", "values": 2})[0], 200)
        self.assertEqual(self.call("POST", "/api/actions/flash", {"text": "oi"})[0], 202)
        self.assertEqual(self.call("POST", "/api/actions/other", {})[0], 403)
        self.assertEqual(self.call("POST", "/api/actions/flash", [1])[0], 422)
        self.assertEqual((self.saved, self.ran), ([2], [{"text": "oi"}]))

    def test_every_text_of_the_declaration_has_a_translation(self):
        texts = json.loads((CLI / "crossing/i18n/pt-BR.json").read_text(encoding="utf-8"))
        missing = []
        declaration.translate(declaration.load(CLI / "crossing/ui.json"),
                              lambda key: missing.append(key) if key not in texts else key)
        self.assertEqual(missing, [])

    def test_text_starts_with_a_capital_letter(self):
        data = {
            "schema": 1, "title": "tela de teste", "labels": {"save": "salvar"},
            "sections": [{"id": "a", "type": "form", "title": "ponteiro", "fields": [
                {"key": "mode", "label": "modo do ponteiro", "type": "select",
                 "options": [{"value": "absolute", "label": "absoluto (mesmo tamanho físico)"}]},
                {"key": "name", "label": "nome", "type": "number", "placeholder": "digite o nome"},
            ]}],
        }
        shown = declaration.translate(data, lambda key: key)
        self.assertEqual(shown["title"], "Tela de teste")
        self.assertEqual(shown["labels"]["save"], "Salvar")
        self.assertEqual(shown["sections"][0]["title"], "Ponteiro")
        fields = shown["sections"][0]["fields"]
        self.assertEqual(fields[0]["label"], "Modo do ponteiro")
        self.assertEqual(fields[0]["options"][0]["label"], "Absoluto (mesmo tamanho físico)")
        self.assertEqual(fields[1]["label"], "Nome")
        self.assertEqual(fields[1]["placeholder"], "Digite o nome")


if __name__ == "__main__":
    unittest.main()
