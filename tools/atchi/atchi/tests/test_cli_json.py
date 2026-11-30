"""`--json`: the same run said as one JSON object (TASK-131)."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from atchi import __version__, i18n
from atchi.core import boot
from atchi.data import schema
from atchi.prose import payload
from atchi.tests import declared
from atchi.ui import cli
from atchi.ui.cli import main
from atchi.ui.webapp import app as webapp
from atchi.ui.webapp import launch as webapp_launch
from atchi.ui.webapp import local


class JsonOut(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(
            os.environ, {"ATCHI_ROOT": str(Path(self.scratch.name)), "AT_LANG": "pt_BR"}
        )
        self.env.start()
        i18n.reset()
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()
        declared.install(declared.ITEM, declared.PROJETO)

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        schema.reset()
        self.scratch.cleanup()

    def say(self, *words: str) -> tuple[int, dict]:
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(list(words))
        text = out.getvalue()
        self.assertEqual(len(text.strip().splitlines()), 1)
        body = json.loads(text)
        self.assertEqual(body["code"], code)
        self.assertEqual(body["ok"], code == 0)
        return code, body




    def test_a_usage_error_is_ok_false_with_code_2(self):
        code, body = self.say("nada-disso", "--json")
        self.assertEqual(code, 2)
        self.assertFalse(body["ok"])
        self.assertTrue(body["message"])


    def test_version_carries_the_version(self):
        code, body = self.say("--json", "version")
        self.assertEqual(code, 0)
        self.assertEqual(body["version"], __version__)


    # ------------------------------------------- the declared table, in JSON ---

    def test_a_listing_of_a_declared_table_is_the_webapps_table_payload(self):
        self.say("item", "create", "--set", "name=comprar pão", "--json")
        with declared.wording():
            code, body = self.say("item", "list", "--json")
            expected = payload.table_payload("item", False)
        self.assertEqual(code, 0)
        self.assertEqual(body["table"], expected)
        self.assertEqual(len(body["table"]["records"]), 1)

    def test_a_view_carries_the_record(self):
        _, made = self.say("item", "create", "--set", "name=comprar pão", "--json")
        code, body = self.say("--json", "item", "view", "1")
        self.assertEqual(code, 0)
        self.assertEqual(body["record"]["shown_id"], "branch")
        self.assertEqual(body["record"]["title"], made["record"]["title"])

    def test_a_write_says_the_message_and_the_row(self):
        code, body = self.say("item", "create", "--set", "name=comprar pão", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(body["message"], "branch criado.")
        self.assertEqual(body["record"]["title"], "comprar pão")

    def test_a_refusal_keeps_code_1_and_names_the_row(self):
        code, body = self.say("item", "view", "9999", "--json")
        self.assertEqual(code, 1)
        self.assertFalse(body["ok"])
        self.assertIn("9999", body["message"])
        self.assertNotIn("table", body)

    def test_a_filtered_listing_answers_only_the_rows_the_filter_kept(self):
        self.say("item", "create", "--set", "name=de-alfa", "--set", "type=person", "--json")
        self.say("item", "create", "--set", "name=de-beta", "--set", "type=agent", "--json")
        code, body = self.say("--json", "ask", "lista item tipo pessoa")
        self.assertEqual(code, 0)
        self.assertIn("branch", body["message"])
        self.assertNotIn("branch", body["message"])

    def test_a_listing_sentence_reaches_the_door_in_json(self):
        self.say("item", "create", "--set", "name=comprar pão", "--json")
        code, body = self.say("--json", "ask", "lista item")
        self.assertEqual(code, 0)
        self.assertTrue(body["ok"])
        self.assertIn("branch", body["message"])

    def test_a_table_nobody_declares_is_a_refusal_without_a_table(self):
        code, body = self.say("--json", "ask", "lista teste")
        self.assertEqual(code, 1)
        self.assertFalse(body["ok"])
        self.assertNotIn("table", body)

    def test_a_sentence_outside_the_catalogue_is_a_refusal_in_json(self):
        code, body = self.say("--json", "ask", "banana")
        self.assertEqual(code, 1)
        self.assertFalse(body["ok"])
        self.assertIn("banana", body["message"])

    def test_the_flag_in_any_position_is_the_same_answer(self):
        a = self.say("--json", "help")[1]
        b = self.say("help", "--json")[1]
        self.assertEqual(a, b)

    # ------------------------------------------------------- the filtered list ---



    # ------------------------------------------------------------- no word ---

    def test_the_flag_alone_opens_the_panel_and_prints_no_json(self):
        out = io.StringIO()
        with mock.patch.object(local, "run", return_value=0) as opened, redirect_stdout(out):
            code = main(["--json"])
        self.assertEqual(code, 0)
        opened.assert_called_once_with()
        self.assertEqual(out.getvalue(), "")

    # -------------------------------------------------------------- webapp ---

    def test_webapp_says_it_started_at_once_and_nothing_at_the_end(self):
        real = io.StringIO()
        seen: list[str] = []

        class Server:
            server_address = ("127.0.0.1", 12399)

            def serve_forever(self):
                # Still serving: the object must already be out.
                seen.append(real.getvalue())
                raise KeyboardInterrupt

            def server_close(self):
                pass

        with mock.patch.object(webapp_launch, "make_server", return_value=Server()), \
             mock.patch.object(webapp_launch, "start_watch"), redirect_stdout(real):
            code = main(["webapp", "--port", "12399", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(len(seen[0].strip().splitlines()), 1)
        started = json.loads(seen[0])
        self.assertTrue(started["ok"])
        self.assertEqual(started["code"], 0)
        self.assertIn(":12399", started["url"])
        self.assertTrue(started["message"])
        self.assertEqual(real.getvalue(), seen[0])
        self.assertEqual(webapp.on_serving, [])

    def test_webapp_that_fails_says_so_in_one_object(self):
        code, body = self.say("webapp", "--port", "abc", "--json")
        self.assertEqual(code, 2)
        self.assertFalse(body["ok"])
        self.assertNotIn("url", body)

    # ------------------------------------------------------ the other words ---

    def readers(self, ask=None, secret=None):
        return mock.patch.object(cli, "_readers", return_value=(ask, secret))





    def test_license_summary(self):
        code, body = self.say("license", "--json")
        self.assertEqual(code, 0)
        self.assertIn("MIT", body["message"])

    def test_lang_shows_and_chooses(self):
        code, body = self.say("lang", "--json")
        self.assertEqual(code, 0)
        self.assertIn("pt_BR", body["message"])
        with self.readers(ask=lambda q: "n"):
            code, body = self.say("lang", "en_US", "--json")
        self.assertEqual(code, 0)
        self.assertIn("en_US", body["message"])
        self.assertEqual(self.say("lang", "es", "--json")[0], 2)

    def test_assist_that_cannot_preview_is_a_refusal(self):
        with self.readers(secret=lambda q: "uma frase de passe bem longa para o teste"):
            code, body = self.say("assist", "oi", "--json")
        self.assertEqual(code, 1)
        self.assertFalse(body["ok"])
        self.assertEqual(self.say("assist", "--json")[0], 2)

    def test_setting_list_and_a_wrong_action(self):
        code, body = self.say("setting", "list", "--json")
        self.assertEqual(code, 0)
        self.assertIn("interpreter", body["message"])
        self.assertEqual(self.say("setting", "view", "--json")[0], 2)
        self.assertEqual(self.say("setting", "nada", "--json")[0], 2)


