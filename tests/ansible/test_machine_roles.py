"""Cada máquina declara os roles que recebe (ansible/playbooks/group_vars/all.yml)."""
import unittest
from pathlib import Path

import yaml

ANSIBLE = Path(__file__).resolve().parents[2] / "ansible"


class MachineRoles(unittest.TestCase):
    def test_every_declared_role_exists_once(self):
        data = yaml.safe_load((ANSIBLE / "playbooks" / "group_vars" / "all.yml").read_text(encoding="utf-8"))
        for machine, roles in data["machine_roles"].items():
            with self.subTest(machine=machine):
                self.assertEqual(len(roles), len(set(roles)))
                self.assertEqual([], [r for r in roles if not (ANSIBLE / "roles" / r / "tasks" / "main.yml").is_file()])


if __name__ == "__main__":
    unittest.main()
