"""Dispatch: which word reaches what, and what an unknown one costs.

`atchi` with no word opens the Control Panel (§5, TASK-169 /3) — the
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

from atchi import __version__, i18n
from atchi.core import boot, paths
from atchi.ui.cli import OK, USAGE, _lang, _webapp, main, tree
from atchi.ui.webapp import app as webapp
from atchi.ui.webapp import local


class Dispatch(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(
            os.environ,
            {"ATCHI_ROOT": str(Path(self.scratch.name)), "AT_LANG": "pt_BR"},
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


    def test_an_unknown_word_is_a_usage_error(self):
        code, text = self.run_words("nowhere")
        self.assertEqual(code, 2)
        self.assertIn("nowhere", text)

    def test_a_word_that_takes_no_argument_says_so(self):
        code, _ = self.run_words("help", "extra")
        self.assertEqual(code, 2)



    def test_a_word_that_takes_an_argument_keeps_help_as_the_argument(self):
        code, text = self.run_words("search", "help")
        self.assertEqual(code, OK)
        self.assertNotIn("atchi search", text)


    def test_the_language_word_answers(self):
        code, text = self.run_words("lang")
        self.assertEqual(code, OK)
        self.assertIn("pt_BR", text)


class TheConvertWord(Dispatch):
    """`atchi convert <arquivo> --to pdf|docx` (TASK-165, /4)."""

    def _source(self, name: str = "nota.md") -> None:
        (paths.prose_dir() / name).write_text("# Título\n\nUm parágrafo.", encoding="utf-8")








class TheLanguage(unittest.TestCase):
    """`atchi lang` — the language Atchi speaks, and the choice of it ().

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
            os.environ, {"ATCHI_ROOT": str(self.root), "AT_LANG": "pt_BR"}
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
            with redirect_stdout(output):
                code = _lang(list(words))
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



    def test_an_unsupported_code_is_refused_and_writes_nothing(self):
        code, text = self.run_lang("es")
        self.assertEqual(code, USAGE)
        self.assertIn("es", text)
        self.assertEqual(self.active(), "pt_BR")

    def test_an_extra_argument_is_a_usage_error(self):
        code, text = self.run_lang("en_US", "extra")
        self.assertEqual(code, USAGE)
        self.assertIn("lang", text)





class TheSubcommandWords(unittest.TestCase):
    """Command words exist only in canonical English: no map, no setting, no flag."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        environ = {key: value for key, value in os.environ.items() if key != "AT_LANG"}
        environ["ATCHI_ROOT"] = str(Path(self.scratch.name))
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
        from atchi.core import settings

        self.assertNotIn("subcommands", settings.KNOWN)

    def test_the_option_to_choose_them_is_gone(self):
        code, _ = self.say("lang", "pt_BR", "--include-subcommands")
        self.assertEqual(code, USAGE)








class TheWebappWords(unittest.TestCase):
    """`atchi webapp` — the flags it takes, and what a word it does not take costs.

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





class FunctionsSwitched(unittest.TestCase):
    """: a word of a switched-off function leaves the tree and the help,
    answers that it is off when typed, and comes back when switched on again.
    The data of the folder is the same bytes before and after."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(
            os.environ,
            {"ATCHI_ROOT": str(Path(self.scratch.name)), "AT_LANG": "pt_BR"},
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










if __name__ == "__main__":
    unittest.main()
