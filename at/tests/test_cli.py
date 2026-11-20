"""Dispatch: which word reaches what, and what an unknown one costs.

`at-cli` with no word opens the Control Panel (§5, TASK-169 /3) — the
browser, on the app itself. The module under test here is dispatch, not the
local mode's own server/browser/idle-death machinery (`test_webapp_local.py`
is that), so every test that reaches the wordless path replaces
`local.run` the same way `TheWebappWords` already replaces `webapp.run` — no
path here pops a real window, and the suite that runs on a build machine
stays awake.
"""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from at import __version__, i18n
from at.core import boot, functions, paths, permissions
from at.i18n import tr
from at.ui.cli import OK, REFUSED, USAGE, _lang, _webapp, main, tree
from at.ui.webapp import app as webapp
from at.ui.webapp import local


class Dispatch(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(
            os.environ,
            {"AT_ROOT": str(Path(self.scratch.name)), "AT_LANG": "pt_BR"},
        )
        self.env.start()
        i18n.reset()
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        self.scratch.cleanup()

    def run_words(self, *words: str) -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(list(words))
        return code, output.getvalue()

    def test_help_offers_every_word_it_dispatches(self):
        code, text = self.run_words("help")
        self.assertEqual(code, 0)
        for node in tree.roots():
            self.assertIn(node.name, text)

    def test_ajuda_is_help(self):
        self.assertEqual(self.run_words("ajuda"), self.run_words("help"))
        code, _ = self.run_words("ajuda", "extra")
        self.assertEqual(code, 2)

    def test_version_answers_with_the_packaged_version(self):
        code, text = self.run_words("version")
        self.assertEqual(code, 0)
        self.assertIn(__version__, text)

    def test_no_word_at_all_opens_the_local_app(self):
        with mock.patch.object(local, "run", return_value=OK) as started:
            code, text = self.run_words()
        self.assertEqual(code, OK)
        started.assert_called_once_with()
        self.assertEqual(text, "")

    def test_no_word_at_all_never_asks_the_terminal_for_the_folder(self):
        # TASK-169, /3: o modo local não tem terminal, e é por isso
        # que ele corre ANTES de `ensure_working_folder` — mesmo numa pasta
        # que ainda não existe (o `boot.create_working_folder` do `setUp`
        # desta classe fica sem efeito aqui, porque este caminho nem olha
        # para ele).
        with mock.patch.object(boot, "ensure_working_folder") as asked, \
             mock.patch.object(local, "run", return_value=OK):
            code, _ = self.run_words()
        self.assertEqual(code, OK)
        asked.assert_not_called()

    def test_an_unknown_word_is_a_usage_error(self):
        code, text = self.run_words("nowhere")
        self.assertEqual(code, 2)
        self.assertIn("nowhere", text)

    def test_a_word_that_takes_no_argument_says_so(self):
        code, _ = self.run_words("help", "extra")
        self.assertEqual(code, 2)

    def test_a_word_help_shows_only_its_subtree(self):
        code, text = self.run_words("backup", "help")
        self.assertEqual(code, OK)
        self.assertIn("at-cli backup", text)
        self.assertIn("make", text)
        self.assertIn("restore", text)
        # nothing of the rest of the tree
        for other in ("webapp", "license", "install"):
            self.assertNotIn(other, text)
        self.assertNotIn(i18n.tr("cli.help.no_args"), text)
        # a table is a word with a subtree too
        code, text = self.run_words("task", "help")
        self.assertEqual(code, OK)
        self.assertIn("create", text)
        self.assertNotIn("backup", text)

    def test_a_word_help_with_something_after_it_names_what_failed(self):
        code, text = self.run_words("backup", "help", "extra")
        self.assertEqual(code, 2)
        self.assertIn(i18n.tr("cli.error.surplus_argument", word="help", argument="extra"), text)

    def test_a_word_that_takes_an_argument_keeps_help_as_the_argument(self):
        code, text = self.run_words("search", "help")
        self.assertEqual(code, OK)
        self.assertNotIn("at-cli search", text)

    def test_the_rejection_names_the_word_that_failed(self):
        code, text = self.run_words("backup", "nope")
        self.assertEqual(code, 2)
        self.assertIn(i18n.tr("cli.error.unknown_word", word="nope"), text)
        code, text = self.run_words("help", "extra")
        self.assertIn(i18n.tr("cli.error.surplus_argument", word="help", argument="extra"), text)
        code, text = self.run_words("backup", "make", "a", "b")
        self.assertEqual(code, 2)
        self.assertIn(i18n.tr("cli.error.surplus_argument", word="make", argument="b"), text)

    def test_the_language_word_answers(self):
        code, text = self.run_words("lang")
        self.assertEqual(code, OK)
        self.assertIn("pt_BR", text)


class TheConvertWord(Dispatch):
    """`at-cli convert <arquivo> --to pdf|docx` (TASK-165, /4)."""

    def _source(self, name: str = "nota.md") -> None:
        (paths.prose_dir() / name).write_text("# Título\n\nUm parágrafo.", encoding="utf-8")

    def test_it_writes_into_convertidos_and_says_so(self):
        self._source()
        code, text = self.run_words("convert", "nota.md", "--to", "pdf")
        self.assertEqual(code, OK)
        self.assertTrue((paths.convert_dir() / "nota.pdf").is_file())
        self.assertIn("nota.pdf", text)

    def test_docx_too(self):
        self._source()
        code, _ = self.run_words("convert", "nota.md", "--to", "docx")
        self.assertEqual(code, OK)
        self.assertTrue((paths.convert_dir() / "nota.docx").is_file())

    def test_an_unknown_format_is_a_usage_error(self):
        self._source()
        code, _ = self.run_words("convert", "nota.md", "--to", "epub")
        self.assertEqual(code, USAGE)

    def test_a_file_outside_arquivos_is_refused_not_crashed(self):
        code, _ = self.run_words("convert", "../fora.md", "--to", "pdf")
        self.assertNotEqual(code, OK)

    def test_a_file_that_does_not_exist_is_refused(self):
        code, text = self.run_words("convert", "nao-existe.md", "--to", "pdf")
        self.assertNotEqual(code, OK)
        self.assertIn(i18n.tr("prose.not_served"), text)

    def test_the_wrong_shape_is_a_usage_error(self):
        self._source()
        code, _ = self.run_words("convert", "nota.md")
        self.assertEqual(code, USAGE)
        code, _ = self.run_words("convert", "nota.md", "para", "pdf")
        self.assertEqual(code, USAGE)


class TheLanguage(unittest.TestCase):
    """`at-cli lang` — the language AT speaks, and the choice of it ().

    A folder born under the machine's own locale has no door to another
    language: the resolution reads `$AT_LANG`, then the folder, then the
    system, and only the folder's own choice is the folder's. This is that
    door — and the rename that follows the language is offered in the SAME run,
    because the terminal that just chose is where the question can be asked.
    """

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(
            os.environ, {"AT_ROOT": str(self.root), "AT_LANG": "pt_BR"}
        )
        self.env.start()
        i18n.reset()
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        self.scratch.cleanup()

    def active(self) -> str:
        return (self.root / "App" / "i18n" / "active").read_text(encoding="utf-8").strip()

    def run_lang(self, *words: str, answer: str | None = None,
                 own: bool = True) -> tuple[int, str]:
        """`_lang` the way the command reads it.

        `own` is the folder's own choice: `$AT_LANG` is out of the way, because
        an override in the environment is not the folder's decision and the
        rename is never offered for one. `answer` is the person at the terminal;
        with none there is none, which is the state a build machine runs in.
        """
        environ = os.environ
        if own:
            environ = {key: value for key, value in os.environ.items() if key != "AT_LANG"}
        output = io.StringIO()
        with mock.patch.dict(os.environ, environ, clear=True):
            i18n.reset()
            ask = None if answer is None else (lambda question: answer)
            with redirect_stdout(output):
                code = _lang(list(words), ask=ask)
        return code, output.getvalue()

    def test_it_shows_the_code_and_the_folder_it_came_from(self):
        code, text = self.run_lang()
        self.assertEqual(code, OK)
        self.assertIn("pt_BR", text)
        self.assertIn(i18n.tr("cli.lang.origin.folder"), text)

    def test_it_names_the_override_when_the_environment_is_what_chose(self):
        # The origin is reported, and this is why: whoever reads the wrong
        # language learns WHICH thing to change, and `$AT_LANG` is not the
        # folder's own choice — it is the one that wins over it.
        code, text = self.run_lang(own=False)
        self.assertEqual(code, OK)
        self.assertIn(i18n.tr("cli.lang.origin.env"), text)

    def test_choosing_writes_the_file_and_answers_in_it_at_once(self):
        # The same process answers in the new language, because neither the
        # `cli` nor the server keeps a language of its own.
        code, text = self.run_lang("en_US", answer="n")
        self.assertEqual(code, OK)
        self.assertEqual(self.active(), "en_US")
        self.assertIn(
            i18n.text("cli.lang.chosen", "en_US").format(code="en_US"), text
        )

    def test_choosing_offers_the_rename_in_the_same_run(self):
        code, text = self.run_lang("en_US", answer="s")
        self.assertEqual(code, OK)
        self.assertIn("Tabelas → Tables", text)
        self.assertTrue((self.root / "Tables").is_dir())
        self.assertFalse((self.root / "Tabelas").exists())

    def test_without_a_terminal_nothing_moves(self):
        # The folders are the person's, and moving them where nobody could
        # answer is not a decision — the language changes, the names do not.
        code, text = self.run_lang("en_US")
        self.assertEqual(code, OK)
        self.assertEqual(self.active(), "en_US")
        self.assertIn(i18n.text("boot.migration.folders.no_tty", "en_US"), text)
        self.assertTrue((self.root / "Tabelas").is_dir())

    def test_an_unsupported_code_is_refused_and_writes_nothing(self):
        code, text = self.run_lang("es")
        self.assertEqual(code, USAGE)
        self.assertIn("es", text)
        self.assertEqual(self.active(), "pt_BR")

    def test_an_extra_argument_is_a_usage_error(self):
        code, text = self.run_lang("en_US", "extra")
        self.assertEqual(code, USAGE)
        self.assertIn("lang", text)

    def test_the_flag_renames_with_nobody_to_ask(self):
        # The flag IS the answer: the question the run would have asked is the
        # one the person typed, so a run with no terminal renames where the
        # plain command leaves the names alone (`test_without_a_terminal...`).
        code, text = self.run_lang("en_US", "--include-app-folders")
        self.assertEqual(code, OK)
        self.assertEqual(self.active(), "en_US")
        self.assertIn("Tabelas → Tables", text)
        self.assertTrue((self.root / "Tables").is_dir())
        self.assertFalse((self.root / "Tabelas").exists())

    def test_the_flag_does_not_reopen_a_decline_that_was_not_there(self):
        # The memory is of the OFFER, and a person who typed the decision is
        # deciding again: the same run twice moves nothing the second time,
        # because there is nothing left to move — not because it was remembered.
        self.run_lang("en_US", "--include-app-folders")
        code, text = self.run_lang("en_US", "--include-app-folders")
        self.assertEqual(code, OK)
        self.assertTrue((self.root / "Tables").is_dir())

    def test_the_flag_without_a_code_is_a_usage_error(self):
        # It decorates a CHOICE: there is no language for the folders to take
        # the names of, so the flag alone names nothing.
        code, text = self.run_lang("--include-app-folders")
        self.assertEqual(code, USAGE)
        self.assertIn("lang", text)


class TheSubcommandWords(unittest.TestCase):
    """Command words exist only in canonical English: no map, no setting, no flag."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        environ = {key: value for key, value in os.environ.items() if key != "AT_LANG"}
        environ["AT_ROOT"] = str(Path(self.scratch.name))
        self.env = mock.patch.dict(os.environ, environ, clear=True)
        self.env.start()
        i18n.reset()
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()
        self.say("lang", "pt_BR")

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        self.scratch.cleanup()

    def say(self, *words: str) -> tuple[int, str]:
        output = io.StringIO()
        i18n.reset()
        with redirect_stdout(output):
            code = main(list(words))
        i18n.reset()
        return code, output.getvalue()

    def test_there_is_no_word_map_nor_setting(self):
        self.assertFalse(hasattr(tree, "SUBCOMMAND_WORDS"))
        self.assertFalse(hasattr(tree, "SUBCOMMANDS_KEY"))
        from at.core import settings

        self.assertNotIn("subcommands", settings.KNOWN)

    def test_the_option_to_choose_them_is_gone(self):
        code, _ = self.say("lang", "pt_BR", "--include-subcommands")
        self.assertEqual(code, USAGE)

    def test_help_in_pt_BR_has_english_words_and_portuguese_text(self):
        code, text = self.say("ajuda")
        self.assertEqual(code, OK)
        for word in ("task", "backup", "setting", "license", "version", "lang"):
            self.assertIn(word, text)
        for word in ("tarefa", "copia", "configuracao", "licenca", "versao"):
            self.assertNotIn(word, text)
        self.assertIn(tr("cli.lang.about"), text)

    def test_a_word_help_keeps_the_english_actions(self):
        code, text = self.say("task", "help")
        self.assertEqual(code, OK)
        self.assertIn("create", text)
        self.assertNotIn("criar", text)

    def test_a_translated_word_is_refused_with_the_usage(self):
        for words in (("tarefa", "listar"), ("task", "listar"), ("listar",),
                      ("copia", "fazer"), ("versao",)):
            with self.subTest(words=words):
                code, text = self.say(*words)
                self.assertEqual(code, USAGE)
                self.assertIn("desconhecida", text)

    def test_the_canonical_words_dispatch(self):
        for words in (("task", "list"), ("setting", "list"), ("version",), ("lang",)):
            with self.subTest(words=words):
                code, _ = self.say(*words)
                self.assertEqual(code, OK)

    def test_an_old_subcommands_setting_is_ignored_without_error(self):
        from at.core import settings

        settings.put("subcommands", "pt_BR")
        code, text = self.say("help")
        self.assertEqual(code, OK)
        self.assertNotIn("tarefa", text)
        code, _ = self.say("task", "list")
        self.assertEqual(code, OK)
        code, _ = self.say("tarefa", "listar")
        self.assertEqual(code, USAGE)

    def test_the_completion_stays_canonical(self):
        names = {name for name, _ in tree.completion()}
        self.assertIn("task", names)
        self.assertNotIn("tarefa", names)


class TheWebappWords(unittest.TestCase):
    """`at-cli webapp` — the flags it takes, and what a word it does not take costs.

    Starting a server is `run`'s business and is not what is under test here, so
    `run` is replaced: what this reads is which words reach it. The refusals
    themselves — the loop, the wildcard, the payload for another platform — are
    the Caddy's, and they left with it ().
    """

    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"AT_LANG": "pt_BR"})
        self.env.start()
        i18n.reset()

    def tearDown(self):
        self.env.stop()
        i18n.reset()

    def run_webapp(self, *words: str) -> tuple[int, mock.Mock]:
        output = io.StringIO()
        with mock.patch.object(webapp, "run", return_value=OK) as started:
            with redirect_stdout(output):
                code = _webapp(list(words))
        return code, started

    def test_no_flag_leaves_the_port_to_the_folder(self):
        # `run(None)` resolves `webapp_port`, and the default when there is none.
        code, started = self.run_webapp()
        self.assertEqual(code, OK)
        started.assert_called_once_with(None)

    def test_the_port_reaches_the_server(self):
        # `run` is what a person types as well.
        code, started = self.run_webapp("run", "--port", "12399")
        self.assertEqual(code, OK)
        started.assert_called_once_with(12399)

    def test_the_port_keeps_its_other_spelling(self):
        code, started = self.run_webapp("--porta", "12399")
        self.assertEqual(code, OK)
        started.assert_called_once_with(12399)

    def test_a_word_it_does_not_take_is_a_usage_error(self):
        # `--host`, `--public-port` and `--no-caddy` left with the Caddy ().
        for words in (["--port", "abc"], ["--port"], ["--port", "0"],
                      ["--port", "70000"], ["--host", "127.0.0.1"],
                      ["--no-caddy"], ["--public-port", "443"], ["--caddy"]):
            with self.subTest(words=words):
                code, started = self.run_webapp(*words)
                self.assertEqual(code, USAGE)
                started.assert_not_called()



class FunctionsSwitched(unittest.TestCase):
    """: a word of a switched-off function leaves the tree and the help,
    answers that it is off when typed, and comes back when switched on again.
    The data of the folder is the same bytes before and after."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(
            os.environ,
            {"AT_ROOT": str(Path(self.scratch.name)), "AT_LANG": "pt_BR"},
        )
        self.env.start()
        i18n.reset()
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()
        self.run_words("note", "create", "--set", "text=um")

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        self.scratch.cleanup()

    def run_words(self, *words: str) -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(list(words))
        return code, output.getvalue()

    def notes_bytes(self) -> bytes:
        return (paths.data_dir() / "notes.jsonl").read_bytes()

    def test_library_off_takes_convert_out_of_the_tree_and_the_help(self):
        functions.set_enabled(functions.LIBRARY, False)
        self.assertIsNone(tree.find("convert"))
        code, text = self.run_words("help")
        self.assertEqual(code, 0)
        self.assertNotIn(tr("cli.convert.about"), text)
        self.assertIn(tr("cli.search.about"), text)

    def test_library_off_refuses_convert_in_words_not_a_traceback(self):
        functions.set_enabled(functions.LIBRARY, False)
        code, text = self.run_words("convert", "nota.md", "--to", "pdf")
        self.assertEqual(code, REFUSED)
        self.assertIn("Função desabilitada: Biblioteca.", text)
        code, text = self.run_words("convert", "help")
        self.assertEqual(code, REFUSED)
        self.assertIn("Função desabilitada: Biblioteca.", text)

    def test_library_back_on_brings_convert_back(self):
        functions.set_enabled(functions.LIBRARY, False)
        functions.set_enabled(functions.LIBRARY, True)
        self.assertIsNotNone(tree.find("convert"))
        code, text = self.run_words("help")
        self.assertIn(tr("cli.convert.about"), text)
        code, text = self.run_words("convert", "nao.md", "--to", "pdf")
        self.assertNotIn("Função desabilitada", text)

    def test_vault_off_takes_secret_out_of_the_tree_and_the_help(self):
        functions.set_enabled(functions.STRONGBOX, False)
        self.assertIsNone(tree.find(permissions.SECRET))
        code, text = self.run_words("help")
        self.assertEqual(code, 0)
        self.assertNotIn(tr("table.secret.name.many"), text)
        self.assertIn(tr("table.note.name.many"), text)

    def test_vault_off_refuses_secret_words_with_the_name_of_the_function(self):
        functions.set_enabled(functions.STRONGBOX, False)
        for words in (("secret", "list"), ("secret", "scan"), ("secret", "help")):
            code, text = self.run_words(*words)
            self.assertEqual(code, REFUSED, words)
            self.assertIn("Função desabilitada: Cofre.", text)

    def test_vault_back_on_brings_secret_back(self):
        functions.set_enabled(functions.STRONGBOX, False)
        functions.set_enabled(functions.STRONGBOX, True)
        self.assertIsNotNone(tree.find(permissions.SECRET))
        code, text = self.run_words("secret", "list")
        self.assertEqual(code, OK, text)
        self.assertNotIn("Função desabilitada", text)

    def test_switching_off_and_on_leaves_the_data_as_it_was(self):
        before = self.notes_bytes()
        functions.set_enabled(functions.LIBRARY, False)
        functions.set_enabled(functions.STRONGBOX, False)
        self.run_words("note", "list")
        functions.set_enabled(functions.LIBRARY, True)
        functions.set_enabled(functions.STRONGBOX, True)
        self.assertEqual(self.notes_bytes(), before)
        code, text = self.run_words("note", "list")
        self.assertEqual(code, OK)
        self.assertIn("um", text)

    def test_a_function_with_no_row_is_not_switched_off(self):
        # The same rule the WebApp gate keeps: no row is never a refusal.
        with mock.patch.object(functions, "row", return_value=None):
            self.assertIsNone(tree.off_function("convert"))
            self.assertFalse(functions.switched_off(functions.LIBRARY))


if __name__ == "__main__":
    unittest.main()
