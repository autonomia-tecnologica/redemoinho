"""Testes do carregador de config dos builds (apps/shared/app_config.py).

Cobre a ordem de procura (argumento, REDEMOINHO_<APP>_CONFIG, instance/), o erro claro quando falta
a config e a expansão de `~` e `$VAR`. Também confere que cada `config.example.json` tem as chaves que o
build lê, para o modelo público não virar um arquivo quebrado.

Rodar da raiz do repo:
    python3 -m unittest discover -s apps/shared/tests -v
"""

from __future__ import annotations

import json
import re
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

APPS = pathlib.Path(__file__).resolve().parent.parent.parent
SHARED = APPS / "shared"
sys.path.insert(0, str(SHARED))

import app_config  # noqa: E402

REQUIRED = {
    "alertas": {
        "nas_url", "auth_url", "public_url", "metrics_url", "machine_order", "nas_topics",
        "heartbeat_topic", "app_name", "icon_color", "icon_svg", "account_svg", "output",
        "sdk_dir", "build_tools", "platform", "keystore_dir", "topic_file", "oauth",
    },
    "apps": {
        "server_url", "app_name", "package_id", "icon_color", "icon_svg", "output", "sdk_dir",
        "build_tools", "platform", "keystore_dir",
    },
    "painel": {
        "api_url", "apps_url", "opencode_url", "auth_url", "app_name", "icon_color", "icon_svg",
        "ca_file", "output", "sdk_dir", "build_tools", "platform", "keystore_dir",
    },
}


class FindTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="app-config-")
        self.root = pathlib.Path(self.tmp.name)
        patcher = mock.patch.object(app_config, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        env = mock.patch.dict(os.environ, {}, clear=False)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("REDEMOINHO_TESTE_CONFIG", None)

    def tearDown(self):
        self.tmp.cleanup()

    def test_explicit_path_wins_over_env_and_instance(self):
        real = self.root / "instance" / "apps" / "teste" / "config.json"
        real.parent.mkdir(parents=True)
        real.write_text("{}", encoding="utf-8")
        os.environ["REDEMOINHO_TESTE_CONFIG"] = "/caminho/da/env.json"
        self.assertEqual(app_config.find("teste", pathlib.Path("/x.json")), pathlib.Path("/x.json"))

    def test_env_var_wins_over_instance(self):
        real = self.root / "instance" / "apps" / "teste" / "config.json"
        real.parent.mkdir(parents=True)
        real.write_text("{}", encoding="utf-8")
        os.environ["REDEMOINHO_TESTE_CONFIG"] = "/caminho/da/env.json"
        self.assertEqual(app_config.find("teste", None), pathlib.Path("/caminho/da/env.json"))

    def test_instance_is_the_default(self):
        real = self.root / "instance" / "apps" / "teste" / "config.json"
        real.parent.mkdir(parents=True)
        real.write_text("{}", encoding="utf-8")
        self.assertEqual(app_config.find("teste", None), real)

    def test_missing_config_stops_with_a_clear_message(self):
        with self.assertRaises(SystemExit) as ctx:
            app_config.find("teste", None)
        msg = str(ctx.exception)
        self.assertIn("config.example.json", msg)
        self.assertIn("REDEMOINHO_TESTE_CONFIG", msg)


class LoadTests(unittest.TestCase):
    def test_expands_home_and_env_vars_in_every_string(self):
        with tempfile.TemporaryDirectory(prefix="app-config-") as tmp:
            path = pathlib.Path(tmp) / "config.json"
            path.write_text(json.dumps({
                "sdk_dir": "~/sdk",
                "keystore_dir": "$HOME/chaves",
                "oauth": {"audience": ["https://ntfy.example.org"]},
            }), encoding="utf-8")
            with mock.patch.dict(os.environ, {"HOME": str(pathlib.Path.home())}):
                cfg = app_config.load(path)
        self.assertEqual(cfg["sdk_dir"], os.path.join(str(pathlib.Path.home()), "sdk"))
        self.assertEqual(cfg["keystore_dir"], os.path.join(str(pathlib.Path.home()), "chaves"))
        self.assertEqual(cfg["oauth"]["audience"], ["https://ntfy.example.org"])

    def test_invalid_json_is_reported_without_echoing_content(self):
        with tempfile.TemporaryDirectory(prefix="app-config-") as tmp:
            path = pathlib.Path(tmp) / "config.json"
            path.write_text("{segredo-quebrado", encoding="utf-8")
            with self.assertRaises(SystemExit) as ctx:
                app_config.load(path)
        self.assertNotIn("segredo-quebrado", str(ctx.exception))


class ExampleConfigTests(unittest.TestCase):
    def test_each_example_has_the_keys_its_build_reads(self):
        for app, keys in REQUIRED.items():
            with self.subTest(app=app):
                path = APPS / app / "config.example.json"
                self.assertTrue(path.is_file(), path)
                data = json.loads(path.read_text(encoding="utf-8"))
                self.assertLessEqual(keys, set(data), f"faltam chaves em {app}")

    def test_examples_use_placeholder_domains_only(self):
        for app in REQUIRED:
            with self.subTest(app=app):
                text = (APPS / app / "config.example.json").read_text(encoding="utf-8")
                hosts = re.findall(r"https?://([A-Za-z0-9.-]+)", text)
                self.assertTrue(all(h.endswith(("example.org", "example.test", "ntfy.sh")) for h in hosts), hosts)
                self.assertNotIn("/home/", text)


if __name__ == "__main__":
    unittest.main()
