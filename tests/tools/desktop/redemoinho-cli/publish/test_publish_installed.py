"""The released binary of `redemoinho publish`: where it looks, how it is built and installed.

`install.sh` runs here with fake `curl`, `sudo` and `gh`: nothing is downloaded or elevated.
"""
import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import CLI

from publish_config import INSTALLED

PUBLISH = CLI / "publish"
BINARY = b"fake binary\n"


class BinaryTest(unittest.TestCase):
    def test_frozen_binary_reads_the_root_owned_policy(self):
        probe = ("import sys; sys.frozen = True; sys.path[:0] = sys.argv[1:];"
                 "import publish_config; print(publish_config.CHECKOUT)")
        result = subprocess.run([sys.executable, "-I", "-c", probe, str(PUBLISH), str(CLI)],
                                capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.strip(), str(INSTALLED))

    def test_build_never_extracts_to_tmp(self):
        self.assertIn("--runtime-tmpdir=/var/lib/redemoinho/run", (PUBLISH / "build.sh").read_text())

    def test_release_runs_only_on_tags_of_main(self):
        text = (CLI.parents[2] / ".github" / "workflows" / "publish-release.yml").read_text()
        trigger = text.split("\non:\n")[1].split("\npermissions:")[0]
        self.assertEqual(trigger.split(), ["push:", "tags:", "['publish-v*']"])
        self.assertIn('merge-base --is-ancestor "$GITHUB_SHA" origin/main', text)


class InstallTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp = Path(temporary.name).resolve()
        self.home, fakes = self.tmp / "home", self.tmp / "bin"
        instance = self.home / "Repos" / "redemoinho" / "instance"
        instance.mkdir(parents=True)
        fakes.mkdir()
        (instance / "publish.yaml").write_text("hosts:\n  - nas\n")
        self.sudo_log = self.tmp / "sudo.log"
        self.sum = hashlib.sha256(BINARY).hexdigest()
        for name, body in (
                ("curl", 'while [ "$1" != -o ]; do shift; done\n'
                         f'case "$2" in *.sha256) cp {self.tmp}/sum "$2" ;; *) cp {self.tmp}/binary "$2" ;; esac\n'),
                ("sudo", f'echo "$*" >> {self.sudo_log}\n'),
                ("gh", "exit 0\n")):
            (fakes / name).write_text("#!/bin/sh\n" + body)
            (fakes / name).chmod(0o755)
        self.path = f"{fakes}:/usr/bin:/bin"

    def install(self, version="publish-v1", answer="sim", checksum=None):
        (self.tmp / "binary").write_bytes(BINARY)
        (self.tmp / "sum").write_text(f"{checksum or self.sum}  redemoinho-publish\n")
        (self.tmp / "tty").write_text(answer + "\n")
        env = {"PATH": self.path, "HOME": str(self.home), "REDEMOINHO_TTY": str(self.tmp / "tty")}
        return subprocess.run(["sh", str(PUBLISH / "install.sh"), version], env=env,
                              capture_output=True, text=True)

    def assert_untouched(self, result):
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.sudo_log.exists())

    def test_installs_after_confirmation_and_cleans_the_stage(self):
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("- nas", result.stdout)
        self.assertIn("/usr/local/bin/redemoinho-publish", self.sudo_log.read_text())
        self.assertNotIn("/tmp/redemoinho", self.sudo_log.read_text())
        self.assertEqual(list((self.home / ".local" / "state" / "redemoinho").iterdir()), [])

    def test_wrong_checksum_installs_nothing(self):
        self.assert_untouched(self.install(checksum="0" * 64))

    def test_no_confirmation_installs_nothing(self):
        self.assert_untouched(self.install(answer="n"))

    def test_version_is_required_and_pinned(self):
        self.assert_untouched(self.install(version="latest"))


if __name__ == "__main__":
    unittest.main()
