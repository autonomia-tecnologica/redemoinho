"""The deploy's Wizard, and the `cli` words it walks — with the environment reduced
to the WebApp's container ().

No machine is touched: Podman is patched away, the way every deploy suite does it,
and a scratch Working Folder is what the paths resolve to.
"""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from at import i18n
from at.core import boot
from at_deploy import cli, environment, podman, wizard
from at_deploy.cli import OK, REFUSED, USAGE, main


class FolderCase(unittest.TestCase):
    """A scratch Working Folder, which is where every path below resolves to."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(os.environ, {"AT_ROOT": str(self.root), "AT_LANG": "pt_BR"})
        self.env.start()
        i18n.reset()
        # The machine has NO Podman: the day one is installed, a test that read the
        # real machine would pull images from the network.
        self.absent = mock.patch.object(podman, "present", lambda: False)
        self.absent.start()
        self.addCleanup(self.absent.stop)
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        self.scratch.cleanup()

    def quiet(self, call, *args, **kw):
        output = io.StringIO()
        with redirect_stdout(output):
            result = call(*args, **kw)
        return result, output.getvalue()


class TheStepsAreTheClisWords(unittest.TestCase):
    """§5's one-way rule: every step is a word the `cli` offers, and nothing else."""

    def test_the_sequence_is_the_one_step_declared(self):
        self.assertEqual([step.word for step in wizard.STEPS], ["up"])

    def test_every_step_is_a_word_the_cli_offers(self):
        for step in wizard.STEPS:
            with self.subTest(step=step.word):
                self.assertIn(step.word, cli.WORDS)

    def test_the_step_sentence_is_written_in_both_languages(self):
        for code in i18n.SUPPORTED:
            for step in wizard.STEPS:
                with self.subTest(step=step.about, language=code):
                    self.assertNotEqual(i18n.text(step.about, code), step.about)


class TheSequenceHoldsItselfBack(FolderCase):

    def test_a_step_that_did_not_close_holds_the_sequence(self):
        walk = wizard.Walk(run=lambda word, secret=None: (REFUSED, ""))
        walk.run()
        self.assertTrue(walk.held())
        self.assertEqual(walk.advance(), wizard.Walk.BLOCKED)

    def test_the_last_step_that_closed_finishes(self):
        walk = wizard.Walk(run=lambda word, secret=None: (OK, ""))
        with mock.patch.object(environment, "standing", lambda: True):
            walk.run()
        self.assertFalse(walk.held())
        self.assertEqual(walk.advance(), wizard.Walk.FINISH)

    def test_a_zero_exit_without_a_standing_environment_is_not_a_closed_step(self):
        # A machine with no Podman exits with the install sentence: the code is
        # not the proof, the containers are.
        walk = wizard.Walk(run=lambda word, secret=None: (OK, ""))
        with mock.patch.object(environment, "standing", lambda: False):
            walk.run()
        self.assertTrue(walk.held())


class TheDoor(FolderCase):
    """`at-deploy` with no word, and the words it still answers."""

    def test_the_wordless_command_answers_the_help(self):
        code, text = self.quiet(main, [])
        self.assertEqual(code, OK)
        self.assertIn(i18n.tr("deploy.help.usage"), text)

    def test_the_help_offers_the_container_words_and_no_others(self):
        code, text = self.quiet(main, ["help"])
        self.assertEqual(code, OK)
        for word in ("container", "install", "license"):
            self.assertIn(word, text)
        for word in ("credential", "switch", "forms", "host"):
            self.assertNotIn(word, text)

    def test_a_step_without_podman_says_how_to_install_and_is_refused(self):
        # Sem Podman, `up` diz como instalar e não fecha o passo: o código é 1.
        _, said = wizard.run_step("up")
        self.assertIn(i18n.tr("services.no_podman.install"), said)
        self.assertEqual(wizard.run_step("up")[0], REFUSED)


class TheRetiredWords(FolderCase):
    """The words that drove Caddy, the identity provider and the hosted path are gone."""

    def test_each_retired_word_is_a_usage_error(self):
        for word in ("switch", "forms", "credential", "host"):
            with self.subTest(word=word):
                code, _ = self.quiet(main, [word])
                self.assertEqual(code, USAGE)

    def test_the_container_group_refuses_a_retired_word(self):
        code, _ = self.quiet(main, ["container", "credential", "x"])
        self.assertEqual(code, USAGE)


if __name__ == "__main__":
    unittest.main()
