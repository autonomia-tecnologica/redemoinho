"""Role vps_sync: um arquivo só (tar determinístico), selo por checksum em `.sync-sha256` e
transferência pulada quando nada mudou. O teste roda o role de verdade em local, em tmp, sem rede,
sem sudo e com árvores de fixture: o público primeiro, a instância por cima e cache de teste fora."""

from __future__ import annotations

import grp
import os
import pwd
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from test_ansible import ANSIBLE, HAVE_ANSIBLE, ROLES, _command, _env

ROLE = ROLES / "vps_sync"
SITE = ANSIBLE / "playbooks" / "site.yml"
HAVE_TAR = shutil.which("tar") is not None


class Structure(unittest.TestCase):
    def test_disabled_by_default_with_required_var(self):
        data = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text(encoding="utf-8"))
        self.assertIs(data["vps_sync_enabled"], False)
        self.assertEqual(data["vps_sync_required_vars"], ["vps_sync_dest"])
        self.assertEqual(data["vps_sync_kinds"], ["host", "cloud-init"])

    def test_stamp_and_caches(self):
        data = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text(encoding="utf-8"))
        self.assertTrue(data["vps_sync_stamp"].endswith("/.sync-sha256"))
        for cache in ("__pycache__", ".pytest_cache", "*.pyc"):
            self.assertIn(cache, data["vps_sync_excludes"])

    def test_single_guarded_block_tagged_sync(self):
        main = yaml.safe_load((ROLE / "tasks" / "main.yml").read_text(encoding="utf-8"))
        self.assertEqual(len(main), 1)
        self.assertIn("vps_sync_enabled", main[0]["when"])
        self.assertEqual(main[0]["tags"], ["sync"])
        self.assertIn("always", main[0], "o temporário do controlador é limpo sempre")

    def test_one_archive_checked_before_transfer(self):
        text = (ROLE / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertIn("ansible.builtin.unarchive", text)
        self.assertIn("'tar'", text)
        self.assertEqual(text.count("ansible.builtin.unarchive"), 1)
        self.assertLess(text.index("vps_sync_uptodate"), text.index("ansible.builtin.unarchive"))

    def test_no_posix_collection(self):
        text = (ROLE / "tasks" / "main.yml").read_text(encoding="utf-8")
        defaults = (ROLE / "defaults" / "main.yml").read_text(encoding="utf-8")
        for name in ("ansible.posix", "synchronize", "rsync"):
            self.assertNotIn(name, text + defaults)


def changed(result: subprocess.CompletedProcess) -> int:
    match = re.search(r"(?m)^vps\s+:.*changed=(\d+)", result.stdout)
    assert match, result.stdout + result.stderr
    return int(match.group(1))


@unittest.skipUnless(HAVE_ANSIBLE and HAVE_TAR, "ansible-playbook ou tar nao instalado")
class Sync(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="vps-sync-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.public = self.tmp / "public"
        self.instance = self.tmp / "instance"
        self.dest = self.tmp / "srv" / "hosts" / "vps"
        self.dest.parent.mkdir(parents=True)
        # Legado que o role remove (vps_sync_legacy = dirname(dest)/contabo).
        (self.dest.parent / "contabo").mkdir()
        (self.dest.parent / "contabo" / "velho").write_text("x", encoding="utf-8")
        self.write(self.public / "host" / "shared.txt", "publico")
        self.write(self.public / "host" / "only-public.txt", "publico")
        self.write(self.public / "host" / "bin" / "run.sh", "#!/bin/sh\n", mode=0o755)
        self.write(self.public / "cloud-init" / "unit.txt", "publico")
        self.services = self.tmp / "repo" / "services" / "vps"
        self.write(self.services / "edge" / "compose.yaml", "services: {}\n")
        self.write(self.services / "edge" / "authelia" / "configuration.yml",
                   "access_control:\n  rules:\n    - domain:\n        - '*.{{ env \"D\" }}'\n      policy: deny\n"
                   "identity_providers:\n  oidc:\n    clients:\n      - client_id: core\n")
        self.write(self.tmp / "frag" / "access.yml",
                   "rules:\n  - domain:\n      - 'jellyfin.{{ env \"D\" }}'\n    subject:\n      - 'group:guest'\n"
                   "    policy: one_factor\n")
        self.write(self.tmp / "frag" / "clients.yml", "clients:\n  - client_id: immich\n    public: false\n")
        self.write(self.public / "host" / "scripts" / "__pycache__" / "x.pyc", "cache")
        self.write(self.public / "host" / "scripts" / ".pytest_cache" / "v" / "cache" / "lastfailed", "{}")
        self.write(self.instance / "host" / "shared.txt", "instancia")
        self.write(self.instance / "host" / "only-instance.txt", "instancia")
        self.write(self.instance / "cloud-init" / "unit.txt", "instancia")
        self.write(self.instance / "host" / "__pycache__" / "y.pyc", "cache")
        self.user = pwd.getpwuid(os.getuid()).pw_name
        self.group = grp.getgrgid(os.getgid()).gr_name
        self.inventory = self.tmp / "inventory.yml"
        self.inventory.write_text(yaml.safe_dump({"all": {
            "hosts": {"vps": {
                "ansible_connection": "local",
                "redemoinho_features": ["vps_sync"],
                "vps_sync_dest": str(self.dest),
                "vps_sync_src_public": str(self.public),
                "vps_sync_become": False,
                "vps_sync_owner": self.user,
                "vps_sync_group": self.group,
                "vps_sync_sentinels": ["host/shared.txt"],
                "vps_sync_services_src": str(self.tmp / "repo" / "services" / "vps"),
                "vps_sync_services_dest": str(self.tmp / "srv" / "services" / "vps"),
                "vps_sync_authelia_merge_script": str(
                    ANSIBLE.parent / "tools" / "desktop" / "redemoinho-cli" / "deploy" / "vps" / "merge_extras.py"),
                "vps_sync_authelia_fragments": [
                    {"access": str(self.tmp / "frag" / "access.yml"), "clients": str(self.tmp / "frag" / "clients.yml")}],
            }},
            "vars": {"redemoinho_instance_marker": "fixture"},
        }}), encoding="utf-8")

    @staticmethod
    def write(path: Path, text: str, mode: int = 0o644) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        path.chmod(mode)

    def run_play(self, *extra: str) -> subprocess.CompletedProcess:
        with tempfile.TemporaryDirectory() as home:
            return subprocess.run(
                [*_command(), "-i", str(self.inventory), str(SITE), *extra],
                capture_output=True, text=True, env=_env(home), cwd=home, timeout=180,
            )

    def stamp(self) -> str:
        return (self.dest / ".sync-sha256").read_text(encoding="utf-8").strip()

    def test_only_public_without_caches(self):
        result = self.run_play()
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, out)
        self.assertGreaterEqual(changed(result), 2)
        self.assertEqual((self.dest / "host" / "shared.txt").read_text(encoding="utf-8"), "publico")
        self.assertEqual((self.dest / "host" / "only-public.txt").read_text(encoding="utf-8"), "publico")
        self.assertFalse((self.dest / "host" / "only-instance.txt").exists())
        self.assertEqual((self.dest / "cloud-init" / "unit.txt").read_text(encoding="utf-8"), "publico")
        self.assertTrue((self.dest / "host" / "bin" / "run.sh").stat().st_mode & 0o100, "script segue executável")
        self.assertFalse((self.dest / "host" / "scripts" / "__pycache__" / "x.pyc").exists())
        self.assertFalse((self.dest / "host" / "scripts" / ".pytest_cache").exists())
        self.assertFalse((self.dest / "host" / "__pycache__" / "y.pyc").exists())
        self.assertRegex(self.stamp(), r"^[0-9a-f]{64}$")
        self.assertFalse((self.dest.parent / "contabo").exists(), "checkout legado removido")

    def test_second_run_transfers_nothing(self):
        first = self.run_play()
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        before = self.stamp()
        second = self.run_play()
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertEqual(changed(second), 0)
        self.assertIn("publicado", second.stdout)
        self.assertEqual(self.stamp(), before)

    def test_services_tree_is_copied(self):
        result = self.run_play()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        target = self.tmp / "srv" / "services" / "vps" / "edge" / "compose.yaml"
        self.assertEqual(target.read_text(encoding="utf-8"), "services: {}\n")

    def test_extension_rules_are_merged_into_authelia(self):
        result = self.run_play()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        conf = (self.tmp / "srv" / "services" / "vps" / "edge" / "authelia" / "configuration.yml").read_text(encoding="utf-8")
        self.assertIn("group:guest", conf)
        self.assertLess(conf.index("jellyfin."), conf.index("'*."), "a regra do guest vem antes do curinga")
        self.assertIn("client_id: immich", conf)
        src = (self.services / "edge" / "authelia" / "configuration.yml").read_text(encoding="utf-8")
        self.assertNotIn("group:guest", src, "o repo não é alterado pelo merge")

    def test_second_run_with_merge_changes_nothing(self):
        self.assertEqual(self.run_play().returncode, 0)
        second = self.run_play()
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertEqual(changed(second), 0)

    def test_missing_sentinel_republishes(self):
        first = self.run_play()
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        (self.dest / "host" / "shared.txt").unlink()
        result = self.run_play()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertGreaterEqual(changed(result), 1, "o selo não vale sem o sentinela")
        self.assertTrue((self.dest / "host" / "shared.txt").exists())

    def test_change_republishes(self):
        self.assertEqual(self.run_play().returncode, 0)
        self.write(self.public / "host" / "shared.txt", "publico v2")
        result = self.run_play()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertGreaterEqual(changed(result), 1)
        self.assertEqual((self.dest / "host" / "shared.txt").read_text(encoding="utf-8"), "publico v2")

    def test_check_mode_does_not_write(self):
        result = self.run_play("--check")
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, out)
        self.assertGreaterEqual(changed(result), 1)
        self.assertFalse(self.dest.exists(), "o --check não cria o destino")
        self.assertTrue((self.dest.parent / "contabo").exists(), "o --check não remove o legado")


if __name__ == "__main__":
    unittest.main()
