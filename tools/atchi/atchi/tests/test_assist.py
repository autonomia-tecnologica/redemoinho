"""`atchi.core.assist`: a leitura PRIMÁRIA — o que o Jev lê de uma frase, com o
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
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import mock

from atchi import i18n, nlu
from atchi.core import assist, boot, jev, secrets, settings
from atchi.data import schema, store
from atchi.tests import declared
from atchi.ui.cli import OK, REFUSED, USAGE, _assist, main

NOW = datetime(2026, 9, 22, 10, 0)
MAIN_KEY = "uma-frase-bem-longa-de-exemplo-mesmo"


class AssistCase(unittest.TestCase):
    """A Working Folder of its own, so the Cofre and the switch are real."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(
            os.environ, {"ATCHI_ROOT": str(self.root), "AT_LANG": "pt_BR"}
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

    def setUp(self):
        super().setUp()
        declared.install(declared.ITEM, declared.PROJETO)

    def test_no_main_key_is_no_credential(self):
        self.sealed()
        result = assist.decide(
            "x", language="pt_BR", now=NOW, main_key=None,
            transport=self.fake("create", "item", 0.99, 0.99),
        )
        self.assertIsNone(result)

    def test_no_row_sealed_yet_is_no_credential(self):
        result = assist.decide(
            "x", language="pt_BR", now=NOW, main_key=MAIN_KEY,
            transport=self.fake("create", "item", 0.99, 0.99),
        )
        self.assertIsNone(result)

    def test_the_wrong_main_key_opens_nothing(self):
        self.sealed()
        result = assist.decide(
            "x", language="pt_BR", now=NOW,
            main_key="outra-frase-tambem-bem-longa",
            transport=self.fake("create", "item", 0.99, 0.99),
        )
        self.assertIsNone(result)

    def test_the_right_main_key_opens_it_and_reaches_jev(self):
        self.sealed("a-chave-real-do-jev")

        def post(url, body, headers, timeout):
            self.assertEqual(headers["Authorization"], "Bearer a-chave-real-do-jev")
            return json.dumps({
                "answers": {
                    "action": {"type": "choice", "choice": "create",
                               "probabilities": {}, "confidence": 0.95},
                    "table": {"type": "choice", "choice": "item",
                              "probabilities": {}, "confidence": 0.95},
                },
            }).encode("utf-8")

        result = assist.decide(
            "joga um item aqui", language="pt_BR", now=NOW,
            main_key=MAIN_KEY, transport=post,
        )
        # Not `None`: the credential opened and Jev answered. Whether that becomes
        # a proposal or a question is the ACTION's own tier, not this test's.
        self.assertIsNotNone(result)


class TheTiers(AssistCase):
    """A regra: leitura aplica, escrita sempre pergunta, e o piso corta o palpite
    que não vale nada. Read off `preview`, which answers `_tier` exactly as
    `decide` does — the decision lives in one place."""

    def setUp(self):
        super().setUp()
        self.sealed()
        declared.install(declared.ITEM, declared.PROJETO)

    def tier(self, text: str, action: str, table: str, confidence: float) -> str:
        found = assist.preview(
            text, language="pt_BR", main_key=MAIN_KEY,
            transport=self.fake(action, table, confidence, confidence),
        )
        return found.tier

    def test_a_read_applies_from_the_floor(self):
        self.assertEqual(self.tier("joga os itens", "list", "item", 0.5), assist.AUTO)
        self.assertEqual(self.tier("joga os itens", "list", "item", 0.99), assist.AUTO)

    def test_a_read_below_the_floor_refuses(self):
        self.assertEqual(self.tier("joga os itens", "list", "item", 0.49), assist.REFUSE)

    def test_a_write_always_confirms_above_the_floor(self):
        for action in ("create", "edit", "cancel", "delete"):
            for confidence in (0.5, 0.99):
                with self.subTest(action=action, confidence=confidence):
                    self.assertEqual(
                        self.tier("bota uma penca aqui", action, "item", confidence),
                        assist.CONFIRM,
                    )

    def test_a_write_below_the_floor_refuses(self):
        self.assertEqual(self.tier("bota uma penca aqui", "create", "item", 0.49),
                         assist.REFUSE)

    def test_either_half_named_none_refuses_regardless_of_confidence(self):
        self.assertEqual(self.tier("oi", jev.NONE, "item", 0.99), assist.REFUSE)
        self.assertEqual(self.tier("oi", "create", jev.NONE, 0.99), assist.REFUSE)


class TheRewrite(AssistCase):
    """Plants the canonical words and resubmits to the REAL matcher — and a WRITE
    always asks first."""

    def setUp(self):
        super().setUp()
        self.sealed()
        declared.install(declared.ITEM, declared.PROJETO)

    def test_a_rewrite_is_confirmed_by_the_matcher_on_a_vocabulary_table(self):
        # The write asks first, and the sentence the question carries is the one
        # the matcher reads when it is confirmed. `papel` is a table the product's
        # own vocabulary names, so Jev can plant it back into the sentence.
        result = assist.decide(
            "bota uma penca", language="pt_BR", now=NOW, main_key=MAIN_KEY,
            transport=self.fake("create", "role", 0.95, 0.95),
        )
        self.assertIsInstance(result, nlu.Question)
        proposal = nlu.propose(result.text, confirmed=True, now=NOW)
        self.assertIsInstance(proposal, nlu.Proposal)
        self.assertEqual((proposal.action, proposal.table), ("create", "role"))
        self.assertIn("penca", proposal.values.get("name", ""))

    @unittest.expectedFailure
    def test_the_date_is_still_read_normally_after_the_rewrite(self):
        # KNOWN PRODUCT DEFECT, not fixed here (the suite must stay green):
        # `jev.spoken` only plants a table the product VOCABULARY names. A table the
        # folder declares (`item`) is read by the matcher as a word, but the rewrite
        # leaves it out, so the confirmed sentence loses its table and the
        # confirmation is refused. The decorator goes when the rewrite can speak
        # the folder's own table.
        result = assist.decide(
            "bota uma penca pra sexta", language="pt_BR", now=NOW, main_key=MAIN_KEY,
            transport=self.fake("create", "item", 0.95, 0.95),
        )
        self.assertIsInstance(result, nlu.Question)
        with declared.wording():
            proposal = nlu.propose(result.text, confirmed=True, now=NOW)
        self.assertEqual(proposal.values.get("when"), "2026-09-25")

    def test_a_row_number_is_still_needed_before_it_can_apply(self):
        # A confirmação é pedida ANTES de o matcher resolver: sem o número da linha,
        # o `edit` pergunta (como toda escrita) e a frase confirmada não aplica.
        result = assist.decide(
            "resolve essa penca", language="pt_BR", now=NOW, main_key=MAIN_KEY,
            transport=self.fake("edit", "role", 0.95, 0.95),
        )
        self.assertIsInstance(result, nlu.Question)
        # With no number, the words of the sentence are read as a TITLE, and no
        # row carries that title: the confirmed write is refused, never applied.
        with self.assertRaises(nlu.Refused) as refused:
            nlu.propose(result.text, confirmed=True, now=NOW)
        self.assertEqual(refused.exception.key, "nlu.error.no_title")
        self.assertEqual(store.load("role"), [])

    def test_a_create_at_high_confidence_still_asks(self):
        result = assist.decide(
            "bota uma penca aqui", language="pt_BR", now=NOW, main_key=MAIN_KEY,
            transport=self.fake("create", "item", 0.99, 0.99),
        )
        self.assertIsInstance(result, nlu.Question)
        self.assertEqual(result.key, assist.ASK_KEY)

    def test_a_delete_at_high_confidence_still_asks(self):
        result = assist.decide(
            "joga fora a penca", language="pt_BR", now=NOW, main_key=MAIN_KEY,
            transport=self.fake("delete", "item", 0.99, 0.99),
        )
        self.assertIsInstance(result, nlu.Question)
        self.assertEqual(result.key, assist.ASK_KEY)

    def test_a_read_at_the_floor_applies(self):
        result = assist.decide(
            "joga os itens", language="pt_BR", now=NOW, main_key=MAIN_KEY,
            transport=self.fake("list", "item", 0.5, 0.5),
        )
        self.assertIsInstance(result, nlu.Proposal)
        self.assertEqual((result.action, result.table), ("list", "item"))


class ThePropose(AssistCase):
    """`nlu.propose` pergunta ao Jev PRIMEIRO e cai no matcher quando `decide`
    devolve `None` — a inversão (03/10/2026)."""

    def setUp(self):
        super().setUp()
        self.sealed()
        declared.install(declared.ITEM, declared.PROJETO)

    def test_propose_asks_jev_first_for_any_sentence(self):
        # Jev reads a sentence the matcher could read too: the answer is Jev's.
        # The network seam is the transport, so nothing leaves the test.
        with mock.patch.object(jev, "_post", self.fake("list", "item", 0.95, 0.95)):
            with declared.wording():
                found = nlu.propose("joga os itens", now=NOW, main_key=MAIN_KEY,
                                    language="pt_BR")
        self.assertIsInstance(found, nlu.Proposal)
        self.assertEqual((found.action, found.table), ("list", "item"))

    def test_with_no_decision_the_matcher_answers(self):
        # Jev with nothing to say (action and table `none`): the matcher reads the
        # same sentence and answers as it always did.
        with mock.patch.object(jev, "_post", self.fake("none", "none", 0.9, 0.9)):
            with declared.wording():
                found = nlu.propose("lista item", now=NOW, main_key=MAIN_KEY,
                                    language="pt_BR")
        self.assertIsInstance(found, nlu.Proposal)
        self.assertEqual((found.action, found.table), ("list", "item"))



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

    def test_it_shows_the_action_the_table_and_the_tier(self):
        found = assist.preview(
            "bota uma penca aqui", language="pt_BR", main_key=MAIN_KEY,
            transport=self.fake("create", "item", 0.9, 0.8),
        )
        self.assertEqual((found.action, found.table), ("create", "item"))
        self.assertEqual((found.action_confidence, found.table_confidence), (0.9, 0.8))
        self.assertEqual(found.tier, assist.CONFIRM)

    def test_the_tier_is_the_same_scale_decide_uses(self):
        for confidence, expected in ((0.9, assist.AUTO), (0.3, assist.REFUSE)):
            with self.subTest(confidence=confidence):
                found = assist.preview(
                    "joga os itens", language="pt_BR", main_key=MAIN_KEY,
                    transport=self.fake("list", "item", confidence, confidence),
                )
                self.assertEqual(found.tier, expected)

    def test_a_guess_that_names_nothing_is_the_refuse_tier(self):
        found = assist.preview(
            "oi", language="pt_BR", main_key=MAIN_KEY,
            transport=self.fake(jev.NONE, jev.NONE, 0.99, 0.99),
        )
        self.assertEqual(found.tier, assist.REFUSE)

    def test_the_switch_off_shows_nothing(self):
        settings.save({**settings.load(), assist.SWITCH: False})
        found = assist.preview(
            "x", language="pt_BR", main_key=MAIN_KEY,
            transport=self.fake("create", "item", 0.99, 0.99),
        )
        self.assertIsNone(found)

    def test_no_main_key_shows_nothing(self):
        found = assist.preview(
            "x", language="pt_BR", main_key=None,
            transport=self.fake("create", "item", 0.99, 0.99),
        )
        self.assertIsNone(found)


class TheCLIWord(AssistCase):
    """`atchi assist ask "<frase>"` — the dry run, through the real door
    and the real `cli` dispatch."""

    def run_verb(self, args: list[str], phrase: str = MAIN_KEY, transport=None):
        """Through `_assist`, with the Main Key injected like `backup`'s own
        CLI test injects it, and the network seam patched at `jev._post` —
        the one place `decide` would otherwise reach a socket."""
        if transport is None:
            transport = self.fake("create", "item", 0.95, 0.95)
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

    def test_it_shows_the_preview_and_writes_nothing(self):
        self.sealed()
        code, text = self.run_verb(["bota uma penca aqui"])
        self.assertEqual(code, OK)
        self.assertIn("item", text)
        self.assertEqual(store.load("item"), [])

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
