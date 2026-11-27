"""`at.core.assist`: a leitura PRIMÁRIA — o que o Jev lê de uma frase, com o
matcher determinístico como apoio (TASK-180; invertido a pedido da pessoa,
03/10/2026 — o motor é provado com um cliente Jev FALSO, nunca um real).

Três coisas são regradas: o SWITCH, nascido ligado e separado do `nlu.SWITCH`;
o JEV PRIMEIRO, consultado para TODA frase (`nlu.propose` pergunta a ele antes
de tentar o matcher determinístico — não há mais gatilho); e a REGRA que o
protótipo (`jev-test/slang_dispatch.py`) provou antes deste módulo existir —
uma leitura aplica, uma escrita SEMPRE pergunta, e abaixo do piso (ou um
palpite que não nomeia nada) é o mesmo que palpite nenhum.

Nada aqui toca a rede: toda chamada ao Jev passa por um `transport` injetado,
o mesmo seam que `test_jev.py` exercita sozinho.
"""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import mock

from at import i18n, nlu
from at.core import assist, boot, jev, secrets, settings
from at.data import schema, store
from at.ui.cli import OK, REFUSED, USAGE, _assist, main

NOW = datetime(2026, 9, 22, 10, 0)
MAIN_KEY = "uma-frase-bem-longa-de-exemplo-mesmo"


class AssistCase(unittest.TestCase):
    """A Working Folder of its own, so the Cofre and the switch are real."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(
            os.environ, {"AT_ROOT": str(self.root), "AT_LANG": "pt_BR"}
        )
        self.env.start()
        i18n.reset()
        schema.reset()
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        schema.reset()
        store.reset()
        self.scratch.cleanup()

    def sealed(self, value: str = "a-chave-de-exemplo-do-jev") -> dict:
        return secrets.seal("jev", jev.SERVICE, value, MAIN_KEY)

    def fake(self, action: str, table: str, action_confidence: float, table_confidence: float):
        def post(url, body, headers, timeout):
            import json
            return json.dumps(
                {
                    "answers": {
                        "action": {
                            "type": "choice", "choice": action,
                            "probabilities": {}, "confidence": action_confidence,
                        },
                        "table": {
                            "type": "choice", "choice": table,
                            "probabilities": {}, "confidence": table_confidence,
                        },
                    },
                }
            ).encode("utf-8")
        return post


class TheSwitch(AssistCase):
    """Born on, separate from the interpreter's own."""

    def test_the_switch_is_born_on(self):
        self.assertTrue(assist.enabled())

    def test_it_is_not_the_interpreter_s_switch(self):
        self.assertNotEqual(assist.SWITCH, nlu.SWITCH)
        settings.save({**settings.load(), assist.SWITCH: False})
        self.assertTrue(nlu.enabled())
        self.assertFalse(assist.enabled())




class TheCredential(AssistCase):
    """It lives in the Cofre, scoped to `jev.SERVICE`, and a read never raises."""





    def test_a_service_that_does_not_answer_stands_by_the_refusal(self):
        self.sealed()

        def failing(url, body, headers, timeout):
            raise jev.JevError("503")

        result = assist.decide(
            "x", language="pt_BR", now=NOW,
            main_key=MAIN_KEY, transport=failing,
        )
        self.assertIsNone(result)


class TheTiers(AssistCase):
    """A regra: leitura aplica, escrita sempre pergunta, e o piso corta o
    palpite que não vale nada.

    Read off `preview`, which answers `_tier` exactly as `decide` does — the
    decision lives in one place.
    """

    def setUp(self):
        super().setUp()
        self.sealed()

    def tier(self, text: str, action: str, table: str, confidence: float) -> str:
        found = assist.preview(
            text, language="pt_BR", main_key=MAIN_KEY,
            transport=self.fake(action, table, confidence, confidence),
        )
        return found.tier







class TheRewrite(AssistCase):
    """Plants the canonical words and resubmits to the REAL matcher — and a
    WRITE always asks first."""

    def setUp(self):
        super().setUp()
        self.sealed()










class TheReminder(AssistCase):
    """A frase que o Jev lê e o matcher executa: a data e a hora entram nos
    campos do lembrete SEM palavra-campo nenhuma ("hoje 18h", não "data
    hoje horário 18h") — o Jev aponta os trechos, o rewrite planta as
    palavras-campo da própria tabela e o matcher lê a frase comum."""

    def setUp(self):
        super().setUp()
        self.sealed()

    def answer(self, **spans: str):
        def post(url, body, headers, timeout):
            import json
            answers = {
                "action": {"type": "choice", "choice": "create", "confidence": 0.95},
                "table": {"type": "choice", "choice": "reminder", "confidence": 0.95},
            }
            for name, choice in spans.items():
                answers[name] = {"type": "choice", "choice": choice, "confidence": 0.95}
            return json.dumps({"answers": answers}).encode("utf-8")
        return post

    def decide(self, text: str, **spans: str):
        return assist.decide(
            text, language="pt_BR", now=NOW, main_key=MAIN_KEY,
            transport=self.answer(**spans),
        )





class ThePropose(AssistCase):
    """`nlu.propose` pergunta ao Jev PRIMEIRO e cai no matcher quando `decide`
    devolve `None` — a inversão (03/10/2026)."""



    def test_with_no_main_key_the_matcher_answers_as_before(self):
        # Sem chave o Jev não é consultado — nem com credencial selada e switch
        # ligado —, e uma frase que o matcher não lê segue recusada como antes.
        self.sealed()
        with self.assertRaises(nlu.Refused) as refused:
            nlu.propose("banana", now=NOW)
        self.assertEqual(refused.exception.key, "nlu.error.no_action")






class ThePreview(AssistCase):
    """`assist.preview` — the raw guess and its tier, never applied,
    rewritten or handed to the matcher (TASK-180, /3)."""

    def setUp(self):
        super().setUp()
        self.sealed()






    def test_a_service_that_does_not_answer_shows_nothing(self):
        def failing(url, body, headers, timeout):
            raise jev.JevError("503")

        found = assist.preview(
            "x", language="pt_BR", main_key=MAIN_KEY, transport=failing,
        )
        self.assertIsNone(found)


class TheCLIWord(AssistCase):
    """`at-cli assist ask "<frase>"` — the dry run, through the real door
    and the real `cli` dispatch."""

    def run_verb(self, args: list[str], phrase: str = MAIN_KEY, transport=None):
        """Through `_assist`, with the Main Key injected like `backup`'s own
        CLI test injects it, and the network seam patched at `jev._post` —
        the one place `decide` would otherwise reach a socket."""
        if transport is None:
            transport = self.fake("create", "task", 0.95, 0.95)
        output = io.StringIO()
        with redirect_stdout(output):
            with mock.patch.object(jev, "_post", transport):
                code = _assist(args, secret=lambda question: phrase)
        return code, output.getvalue()


    def test_the_switch_off_refuses_before_asking_for_the_phrase(self):
        self.sealed()
        settings.save({**settings.load(), assist.SWITCH: False})
        # The switch is read BEFORE the secret reader is called at all — a
        # folder with it off never gets as far as asking for the phrase.
        asked: list[str] = []
        output = io.StringIO()
        with redirect_stdout(output):
            code = _assist(
                ["bota uma penca aqui"],
                secret=lambda question: asked.append(question) or MAIN_KEY,
            )
        self.assertEqual(code, REFUSED)
        self.assertEqual(asked, [])
        self.assertIn(i18n.tr("assist.preview.off"), output.getvalue())

    def test_no_credential_answers_in_its_own_words(self):
        code, text = self.run_verb(["bota uma penca aqui"])
        self.assertEqual(code, REFUSED)
        self.assertIn(i18n.tr("assist.preview.none"), text)

    def test_without_a_terminal_it_refuses_rather_than_assume(self):
        class _NoTerminal:
            def isatty(self) -> bool:
                return False

        self.sealed()
        output = io.StringIO()
        with mock.patch("sys.stdin", _NoTerminal()):
            with redirect_stdout(output):
                code = _assist(["bota uma penca aqui"])
        self.assertEqual(code, REFUSED)
        self.assertIn(i18n.tr("assist.preview.no_tty"), output.getvalue())

    def test_the_wrong_shape_is_a_usage_error(self):
        code, _ = self.run_verb([])
        self.assertEqual(code, USAGE)
        code, _ = self.run_verb(["uma", "frase", "em", "pedacos"])
        self.assertEqual(code, USAGE)

    def test_the_word_is_offered_by_the_help(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(["help"])
        self.assertEqual(code, OK)
        self.assertIn("assist", output.getvalue())

    def test_main_dispatches_the_word_without_a_terminal(self):
        class _NoTerminal:
            def isatty(self) -> bool:
                return False

        self.sealed()
        with mock.patch("sys.stdin", _NoTerminal()):
            self.assertEqual(main(["assist", "x"]), REFUSED)


class TheSwitchThroughSetting(AssistCase):
    """The generic `setting edit` already reaches the assist's own switch —
    proven through the real `cli`, and independent of the interpreter's."""

    def test_setting_edit_turns_it_off_and_on(self):
        self.assertTrue(assist.enabled())
        self.assertEqual(main(["setting", "edit", "assist", "false"]), OK)
        self.assertFalse(assist.enabled())
        self.assertTrue(nlu.enabled())
        self.assertEqual(main(["setting", "edit", "assist", "true"]), OK)
        self.assertTrue(assist.enabled())

    def test_it_is_listed_by_setting_list(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(["setting", "list"])
        self.assertEqual(code, OK)
        self.assertIn("assist", output.getvalue())

    def test_the_old_assist_mode_is_not_a_setting_anymore(self):
        # A pasta nova não conhece mais `assist_mode`: houve um só comportamento
        # desde a decisão da pessoa, e a chave saiu de `settings.KNOWN`.
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(["setting", "list"])
        self.assertEqual(code, OK)
        self.assertNotIn("assist_mode", output.getvalue())


if __name__ == "__main__":
    unittest.main()
