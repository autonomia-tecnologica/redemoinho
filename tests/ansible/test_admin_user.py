"""Role `admin_user`: migracao do login para `admin` sem root (arquivos) e estrutura idempotente.

O role real usa `groupmod`/`user`/`hostname`/`loginctl` (root). O teste roda a parte de arquivos com
`admin_user_manage_account: false` e confere a estrutura das tarefas de conta: `creates` no `mv`,
`stat` antes do `chown`, GID preservado no `groupmod` e o hostname/Tailscale com guarda.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import pwd
import os
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ansible as base  # noqa: E402
from desktop_helpers import _inventory, _play  # noqa: E402

ROLE = base.ROLES / "admin_user"
MAIN = ROLE / "tasks" / "main.yml"


class Structure(unittest.TestCase):
    def setUp(self):
        self.data = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text(encoding="utf-8"))
        self.text = "\n".join(p.read_text(encoding="utf-8") for p in sorted(MAIN.parent.glob("*.yml")))

    def test_opt_in_and_required(self):
        self.assertIs(self.data["admin_user_enabled"], False)
        self.assertEqual(self.data["admin_user_required_vars"], ["admin_user_name"])
        self.assertTrue((ROLE / "tasks" / "required.yml").is_file())

    def test_block_is_identity_and_always(self):
        main = yaml.safe_load(MAIN.read_text(encoding="utf-8"))
        self.assertEqual(len(main), 1)
        self.assertIn("identity", main[0]["tags"])
        self.assertIn("always", main[0]["tags"])
        self.assertIn("admin_user_enabled", main[0]["when"])

    def test_move_home_is_guarded_by_creates(self):
        self.assertIn("creates:", self.text)
        self.assertIn("argv: [mv,", self.text)

    def test_group_keeps_the_old_gid(self):
        self.assertIn("groupmod", self.text)
        self.assertIn("--new-name", self.text)

    def test_hostname_and_tailscale_are_optional(self):
        self.assertIn("ansible.builtin.hostname", self.text)
        self.assertIn("tailscale, set,", self.text)
        self.assertIn("admin_user_hostname | length > 0", self.text)
        self.assertIn("admin_user_tailscale_hostname | length > 0", self.text)

    def test_no_literal_user_home(self):
        for path in ROLE.rglob("*.yml"):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"/home/[a-z]", str(path))


@unittest.skipUnless(base.HAVE_ANSIBLE and shutil.which("getent"), "ansible-playbook/getent ausente")
class FilesOnly(unittest.TestCase):
    """Sem root: home, caminho e chave em tmp; a conta fica intocada."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.home = self.tmp / "home"
        self.old = self.tmp / "oldhome"
        self.srv = self.tmp / "srv"
        for pasta in (self.home, self.old, self.srv):
            pasta.mkdir()

    def inventory(self, **extra) -> Path:
        vars = {
            "admin_user_enabled": True,
            "admin_user_name": pwd.getpwuid(os.getuid()).pw_name,
            "admin_user_from": "origem-inexistente",
            "admin_user_from_home": str(self.old),
            "admin_user_home": str(self.home),
            "admin_user_paths": [str(self.srv)],
            "admin_user_manage_account": False,
            "admin_user_linger": False,
            "admin_user_hostname": "",
            "admin_user_tailscale_hostname": "",
            **extra,
        }
        return _inventory(self.tmp, ["admin_user"], vars)

    def run_play(self, inv: Path, *args: str):
        return _play(self.tmp, inv, "-e", "ansible_become=false", "--tags", "identity", *args)

    def test_check_writes_nothing(self):
        result = self.run_play(self.inventory(), "--check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.home / ".ssh").exists())

    def test_applies_and_is_idempotent(self):
        first = self.run_play(self.inventory())
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertIn("changed=1", first.stdout)  # so a pasta .ssh da home existente
        second = self.run_play(self.inventory())
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("changed=0", second.stdout)

    def test_authorized_key_is_copied_only_when_target_is_missing(self):
        (self.old / ".ssh").mkdir()
        (self.old / ".ssh" / "authorized_keys").write_text("ssh-ed25519 AAA teste\n", encoding="utf-8")
        # Home de destino ainda existe (migracao interrompida): `.ssh` e criado e a chave copiada.
        result = self.run_play(self.inventory())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.home / ".ssh" / "authorized_keys").is_file())
        second = self.run_play(self.inventory())
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("changed=0", second.stdout)


if __name__ == "__main__":
    unittest.main()
