"""Cada máquina declara os roles que recebe (ansible/playbooks/group_vars/all.yml)."""
import re
import unittest
from pathlib import Path

import yaml

ANSIBLE = Path(__file__).resolve().parents[2] / "ansible"


class MachineRoles(unittest.TestCase):
    def test_every_declared_role_exists_once(self):
        data = yaml.safe_load((ANSIBLE / "playbooks" / "group_vars" / "all.yml").read_text(encoding="utf-8"))
        model = yaml.safe_load((ANSIBLE.parent / "access" / "model.yaml").read_text(encoding="utf-8"))
        self.assertEqual(set(), set(data["role_features"]) - set(model["roles"]))
        for machine, roles in data["role_features"].items():
            with self.subTest(machine=machine):
                self.assertEqual(len(roles), len(set(roles)))
                self.assertEqual([], [r for r in roles if not (ANSIBLE / "roles" / r / "tasks" / "main.yml").is_file()])

    def test_doc_table_lists_the_same_roles(self):
        """docs/ansible/ansible.md e o mapa de quem le: role novo entra la na mesma ordem."""
        data = yaml.safe_load((ANSIBLE / "playbooks" / "group_vars" / "all.yml").read_text(encoding="utf-8"))
        lines = (ANSIBLE.parent / "docs" / "ansible" / "ansible.md").read_text(encoding="utf-8").splitlines()
        for role, roles in data["role_features"].items():
            with self.subTest(role=role):
                row = next(line for line in lines if line.startswith("|") and f"(`{role}`)" in line)
                self.assertEqual(re.findall(r"`(\w+)`", row.split("|")[3]), roles)


if __name__ == "__main__":
    unittest.main()
