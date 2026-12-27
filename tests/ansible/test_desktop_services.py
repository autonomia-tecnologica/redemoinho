"""Role `trusted_device_services` em --check: unit cujo link ainda nao existe nao pode derrubar o check.

O `systemctl` de mentira responde "not-found" enquanto o link da unit nao existe na home de teste, como
o systemd de verdade: no --check o link e so simulado, entao habilitar a unit falhava com "Could not find
the requested service" (o falso positivo do `redemoinho deploy desktop --check`).
"""

from __future__ import annotations

import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ansible as base  # noqa: E402
from desktop_helpers import _inventory, _play  # noqa: E402

UNIT = "caddy-sync.timer"
STUB = r"""
echo "$*" >> "$HOME/calls.log"
unit=""
for arg in "$@"; do unit="$arg"; done
case "$*" in
  *" show "*)
    if [ -e "$HOME/.config/systemd/user/$unit" ]; then
      printf 'LoadState=loaded\nActiveState=inactive\nUnitFileState=disabled\n'
    else
      printf 'LoadState=not-found\nActiveState=inactive\n'
    fi ;;
  *is-enabled*) echo disabled; exit 1 ;;
esac
exit 0
"""


@unittest.skipUnless(base.HAVE_ANSIBLE, "ansible-playbook nao instalado")
class ServicesCheck(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        (self.tmp / "home").mkdir()
        (self.tmp / "bin").mkdir()
        stub = self.tmp / "bin" / "systemctl"
        stub.write_text("#!/bin/sh\n" + STUB, encoding="utf-8")
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
        self.link = self.tmp / "home" / ".config" / "systemd" / "user" / UNIT

    def inventory(self) -> Path:
        return _inventory(self.tmp, ["trusted_device_services"], {
            "trusted_device_services_enabled": True,
            "trusted_device_services_user": [{"name": UNIT, "src": f"ansible/files/trusted-device/systemd/{UNIT}", "enabled": False}],
        })

    def test_check_with_a_new_link_does_not_fail_and_creates_nothing(self):
        result = _play(self.tmp, self.inventory(), "--check", "--tags", "services")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.link.exists())

    def test_real_run_links_then_enables(self):
        result = _play(self.tmp, self.inventory(), "--tags", "services")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(self.link.is_symlink())

    def test_check_still_reaches_a_unit_that_is_already_linked(self):
        self.assertEqual(_play(self.tmp, self.inventory(), "--tags", "services").returncode, 0)
        result = _play(self.tmp, self.inventory(), "--check", "--tags", "services")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("skipping: [desktop] => (item=" + UNIT, result.stdout)   # ja linkada: nao pula

    def test_started_unit_gets_its_start_limit_reset(self):
        inv = _inventory(self.tmp, ["trusted_device_services"], {
            "trusted_device_services_enabled": True,
            "trusted_device_services_user": [{"name": UNIT, "src": f"ansible/files/trusted-device/systemd/{UNIT}", "state": "started"}],
        })
        _play(self.tmp, inv, "--tags", "services")
        calls = (self.tmp / "home" / "calls.log").read_text(encoding="utf-8").splitlines()
        self.assertTrue([c for c in calls if f"reset-failed {UNIT}" in c], calls)

    def test_check_does_not_reset_anything(self):
        _play(self.tmp, self.inventory(), "--check", "--tags", "services")
        log = self.tmp / "home" / "calls.log"
        self.assertNotIn("reset-failed", log.read_text(encoding="utf-8") if log.exists() else "")


if __name__ == "__main__":
    unittest.main()
