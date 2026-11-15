"""The container environment (§7c) — the WebApp's container, and nothing else.

 took Caddy, the identity provider, the edge, the gate's secret and the
low-port elevation out of the deploy. What is left is one service: the WebApp, on the
host's network namespace, reached on its loopback, and handed the vault's derived
keys once the Main Key is read and checked against `Cofre/`. No machine is touched:
the runtime is a fake that records its argv and answers the questions asked of it.
"""

from __future__ import annotations

import io
import os
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from at import i18n
from at.core import boot, gate_secret, paths, strongbox
from at.encryption import vault
from at.ui.webapp import keys as webapp_keys
from at_deploy import environment as env
from at_deploy import podman
from at_deploy.environment_base import NETWORK_MODE, WEBAPP, WEBAPP_PORT
from at_deploy.environment_models import Image, Mirror
from at_deploy.environment_run import run_argv

ROOT = Path(__file__).resolve().parents[2]

# A Main Key the suite may use: long enough for the vault's own rule, and it opens
# nothing of anybody's.
PHRASE = "a frase de acesso da suite, e ela nao abre nada de ninguem"
OTHER = "outra frase de acesso, que nunca selou nada nesta pasta"


def reader(*answers: str):
    """A no-echo reader that answers in order, the way the terminal would."""
    queue = list(answers)

    def ask(question: str) -> str:
        return queue.pop(0) if queue else PHRASE

    return ask


class FakeRuntime:
    """The runtime's seam: it records every call and answers from a small table."""

    def __init__(self, running: bool = False) -> None:
        self.calls: list[list[str]] = []
        self.running = running

    def run(self, args, **kw) -> SimpleNamespace:
        call = [str(part) for part in args]
        self.calls.append(call)
        if call[:2] == ["container", "inspect"]:
            return SimpleNamespace(returncode=0 if self.running else 1,
                                   stdout="true\n" if self.running else "", stderr="")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    def argv_of_run(self) -> list[str]:
        return next(call for call in self.calls if call[:1] == ["run"])


class FolderCase(unittest.TestCase):
    """A scratch Working Folder, which is where every path below resolves to."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(os.environ, {"AT_ROOT": str(self.root), "AT_LANG": "pt_BR"})
        self.env.start()
        i18n.reset()
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        self.scratch.cleanup()

    def machine(self, running: bool = False) -> FakeRuntime:
        """A machine WITH a Podman, and a runtime that answers instead of doing."""
        fake = FakeRuntime(running=running)
        for patch in (
            mock.patch.object(podman, "present", lambda: True),
            mock.patch.object(podman, "run", fake.run),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        return fake

    def absent(self) -> None:
        patch = mock.patch.object(podman, "present", lambda: False)
        patch.start()
        self.addCleanup(patch.stop)

    def quiet(self, call, *args, **kw):
        output = io.StringIO()
        with redirect_stdout(output):
            result = call(*args, **kw)
        return result, output.getvalue()

    def seal_cofre(self, phrase: str = PHRASE) -> None:
        """Seal one value of `Cofre/` with a Main Key, the way the product does."""
        folder = strongbox.folder()
        folder.mkdir(parents=True, exist_ok=True)
        clear = folder / "nota.txt"
        clear.write_text("uma nota de teste", encoding="utf-8")
        key = vault.derived_key(vault.vault_key(phrase), strongbox.SCOPE)
        strongbox.seal_file(clear, key)
        clear.unlink(missing_ok=True)


class TheManifest(unittest.TestCase):
    """The manifest is the WebApp alone, pinned in version and digest (§3)."""

    def test_the_environment_is_the_webapp_and_nothing_else(self):
        self.assertEqual([service.name for service in env.SERVICES], [WEBAPP])

    def test_the_image_is_pinned_by_digest(self):
        for service in env.SERVICES:
            with self.subTest(service=service.name):
                self.assertTrue(service.image.at_the_pin())

    def test_the_webapp_mounts_the_folder_at_its_own_path(self):
        (service,) = env.SERVICES
        self.assertEqual(service.mounts, (Mirror(),))

    def test_the_deploy_imports_neither_caddy_nor_authelia(self):
        for path in (ROOT / "at_deploy").rglob("*.py"):
            if "tests" in path.parts:
                continue
            with self.subTest(module=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertIsNone(re.search(r"at\.services\.(caddy|authelia)", text))


class TheRunArgv(FolderCase):
    """The one list that IS the container: no port, no edge, the loopback reached."""

    def setUp(self):
        super().setUp()
        (self.service,) = env.SERVICES
        self.image = Image("docker.io/library/x", "1", "sha256:" + "a" * 64)

    def test_the_container_shares_the_hosts_network_and_publishes_nothing(self):
        argv = run_argv(self.service, self.image)
        self.assertEqual(argv[argv.index("--network") + 1], NETWORK_MODE)
        self.assertNotIn("--publish", argv)

    def test_every_capability_is_dropped(self):
        self.assertIn("--cap-drop=ALL", run_argv(self.service, self.image))

    def test_the_command_takes_a_port_and_no_host_flag(self):
        argv = run_argv(self.service, self.image)
        command = argv[argv.index(self.image.reference()) + 1:]
        self.assertEqual(command[1:], ["webapp", "--port", str(WEBAPP_PORT)])
        self.assertNotIn("--host", command)

    def test_the_gate_file_is_handed_only_when_it_exists(self):
        gate = gate_secret.gate_path()
        self.assertNotIn(gate_secret.GATE_PATH_ENV, dict(self.service.env(None)))
        gate.parent.mkdir(parents=True, exist_ok=True)
        gate.write_text("segredo-de-teste\n", encoding="utf-8")
        self.assertEqual(dict(self.service.env(None))[gate_secret.GATE_PATH_ENV], str(gate))

    def test_the_folder_is_handed_as_the_root(self):
        self.assertEqual(dict(self.service.env(None))[paths.ROOT_ENV],
                         str(paths.working_folder()))

    def test_the_derived_keys_are_handed_and_the_main_key_is_not(self):
        key = vault.vault_key(PHRASE)
        argv = run_argv(self.service, self.image, key)
        env_pairs = [argv[i + 1] for i, part in enumerate(argv) if part == "--env"]
        names = {pair.split("=", 1)[0] for pair in env_pairs}
        self.assertIn(webapp_keys.WEBAPP_KEY_ENV, names)
        self.assertIn(webapp_keys.STRONGBOX_KEY_ENV, names)
        self.assertNotIn(PHRASE, " ".join(argv))

    def test_without_a_key_no_derived_key_is_handed(self):
        names = {name for name, _ in self.service.env(None)}
        self.assertNotIn(webapp_keys.WEBAPP_KEY_ENV, names)
        self.assertNotIn(webapp_keys.STRONGBOX_KEY_ENV, names)

    def test_no_gate_secret_is_drawn_or_written_by_the_deploy(self):
        self.machine()
        self.quiet(env.up, reader())
        self.assertFalse(gate_secret.gate_path().exists())


class TheUp(FolderCase):
    """`up` is the first time, `update` every time after, and neither without Podman."""

    def test_without_podman_up_says_how_to_install_and_is_not_standing(self):
        self.absent()
        outcome, said = self.quiet(env.up, reader())
        self.assertEqual(outcome, env.INSTALL)
        self.assertIn(i18n.tr("services.no_podman.install"), said)
        self.assertFalse(env.standing())

    def test_a_folder_that_has_an_environment_is_told_to_update(self):
        self.machine()
        (self.root / "App" / "services").mkdir(parents=True, exist_ok=True)
        (self.root / "App" / "services" / "images.json").write_text(
            '{"webapp": {"version": "latest", "digest": "%s"}}' % env.SERVICES[0].image.digest,
            encoding="utf-8")
        outcome, said = self.quiet(env.up, reader())
        self.assertEqual(outcome, env.PROVISIONED)
        self.assertIn(i18n.tr("services.up.provisioned"), said)

    def test_up_pulls_then_recreates_the_container_at_the_pin(self):
        fake = self.machine()
        outcome, _ = self.quiet(env.up, reader())
        self.assertEqual(outcome, env.UP)
        pull = ["pull", env.SERVICES[0].image.reference()]
        self.assertLess(fake.calls.index(pull),
                        next(i for i, call in enumerate(fake.calls) if call[:2] == ["run", "--detach"]))
        self.assertIn(env.SERVICES[0].image.reference(), fake.argv_of_run())

    def test_up_records_the_pin_the_folder_is_at(self):
        self.machine()
        self.quiet(env.up, reader())
        recorded = (self.root / "App" / "services" / "images.json").read_text(encoding="utf-8")
        self.assertIn(env.SERVICES[0].image.digest, recorded)

    def test_up_hands_the_webapp_its_derived_keys_from_the_main_key(self):
        fake = self.machine()
        self.quiet(env.up, reader())
        self.assertIn(webapp_keys.WEBAPP_KEY_ENV, " ".join(fake.argv_of_run()))

    def test_update_on_a_folder_that_never_came_up_is_refused(self):
        self.machine()
        outcome, said = self.quiet(env.update, reader())
        self.assertEqual(outcome, env.FAILED)
        self.assertIn(i18n.tr("services.update.unprovisioned"), said)


class TheMainKeyOfTheBoot(FolderCase):
    """The Main Key is read once, checked against what `Cofre/` holds, and never kept."""

    def test_without_a_terminal_nothing_starts(self):
        self.machine()
        outcome, said = self.quiet(env.up, None)
        self.assertEqual(outcome, env.NO_ANSWER)
        self.assertIn(i18n.tr("services.phrase.no_tty"), said)

    def test_a_short_main_key_is_refused_and_nothing_starts(self):
        fake = self.machine()
        outcome, _ = self.quiet(env.up, reader("curta", "curta"))
        self.assertEqual(outcome, env.UNREADABLE)
        self.assertFalse([call for call in fake.calls if call[:1] == ["run"]])

    def test_a_first_boot_asks_the_main_key_twice(self):
        self.machine()
        outcome, said = self.quiet(env.up, reader(PHRASE, OTHER))
        self.assertEqual(outcome, env.UNREADABLE)
        self.assertIn(i18n.tr("services.phrase.mismatch"), said)

    def test_a_main_key_that_does_not_open_the_cofre_is_refused(self):
        self.seal_cofre(PHRASE)
        fake = self.machine()
        outcome, said = self.quiet(env.up, reader(OTHER))
        self.assertEqual(outcome, env.UNREADABLE)
        self.assertIn(str(strongbox.folder()), said)
        self.assertFalse([call for call in fake.calls if call[:1] == ["run"]])

    def test_the_right_main_key_opens_the_cofre_and_the_container_starts(self):
        self.seal_cofre(PHRASE)
        fake = self.machine()
        outcome, _ = self.quiet(env.up, reader(PHRASE))
        self.assertEqual(outcome, env.UP)
        self.assertIn(webapp_keys.STRONGBOX_KEY_ENV, " ".join(fake.argv_of_run()))


class TheDown(FolderCase):

    def test_down_removes_the_containers_and_leaves_the_folder(self):
        fake = self.machine()
        self.quiet(env.down)
        removed = [call for call in fake.calls if call[:2] == ["rm", "--force"]]
        self.assertEqual(removed, [["rm", "--force", "at-webapp"]])
        self.assertTrue((self.root / "App").is_dir())

    def test_down_without_podman_says_so(self):
        self.absent()
        _, said = self.quiet(env.down)
        self.assertIn(i18n.tr("services.no_podman.down"), said)


class TheStatus(FolderCase):

    def test_status_is_a_table_of_the_one_service(self):
        self.machine(running=True)
        _, said = self.quiet(env.status)
        self.assertIn(i18n.tr("services.status.running"), said)
        self.assertIn(i18n.tr("services.webapp.name"), said)

    def test_standing_is_the_running_container(self):
        self.machine(running=True)
        self.assertTrue(env.standing())
        self.machine(running=False)
        self.assertFalse(env.standing())


class TheWords(unittest.TestCase):
    """Every sentence the environment prints exists in both languages."""

    def test_the_sentences_of_the_environment_are_written_in_both_languages(self):
        keys = ("services.up.provisioned", "services.update.unprovisioned",
                "services.update.done", "services.down.done", "services.no_podman.install",
                "services.no_podman.down", "services.no_podman.status",
                "services.status.head.service", "services.status.running",
                "services.webapp.name", "services.phrase", "services.phrase.no_tty")
        for code in i18n.SUPPORTED:
            for key in keys:
                with self.subTest(key=key, language=code):
                    self.assertNotEqual(i18n.text(key, code), key)


if __name__ == "__main__":
    unittest.main()
