"""Freio: servidor não clona repo nem executa git; o desktop é a única fonte de clone.

O deploy publica o artefato do que está commitado no checkout. `checkout` não pode estar
nas features de VPS/NAS, e nenhum role de servidor pode chamar `ansible.builtin.git` ou um
`argv` com git (clone, pull, fetch, reset, log). Os roles `trusted_device_*` ficam de fora: o
desktop clona ferramenta de terceiro (oh-my-zsh) e é a fonte. O teste lê a instância; no
clone público sem `instance/`, a parte da instância é pulada.
"""
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
INSTANCE = ROOT / "instance"
ROLES = ROOT / "ansible" / "roles"
def tasks(tree):
    """Toda tarefa do arquivo, entrando em block/always/rescue."""
    for task in tree or []:
        if not isinstance(task, dict):
            continue
        yield task
        for key in ("block", "always", "rescue"):
            yield from tasks(task.get(key))


def git_task(task) -> bool:
    """A tarefa chama git (módulo ou comando com argv)."""
    if "ansible.builtin.git" in task:
        return True
    for module in ("ansible.builtin.command", "ansible.builtin.shell", "command", "shell"):
        body = task.get(module)
        if isinstance(body, dict):
            argv = body.get("argv")
            if isinstance(argv, list) and argv and argv[0] == "git":
                return True
            if isinstance(argv, str) and argv.strip().startswith("git "):
                return True
        elif isinstance(body, str) and body.strip().startswith("git "):
            return True
    return False


class ServersDoNotCloneRepos(unittest.TestCase):
    def features(self, host):
        path = INSTANCE / "ansible" / "inventory" / "host_vars" / host / "features.yml"
        if not path.is_file():
            return None
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return data.get("redemoinho_features") or []

    def test_server_features_have_no_checkout(self):
        if not INSTANCE.is_dir():
            self.skipTest("instância ausente")
        for host in ("vps", "nas"):
            features = self.features(host)
            if features is None:
                continue
            with self.subTest(host=host):
                self.assertNotIn(
                    "checkout", features,
                    f"{host}: servidor não clona repo; o deploy envia o artefato; "
                    "o checkout é só do desktop",
                )

    def test_vps_syncs_from_the_desktop(self):
        if not INSTANCE.is_dir():
            self.skipTest("instância ausente")
        features = self.features("vps")
        if features is None:
            self.skipTest("features da vps ausentes")
        self.assertIn("border_server_sync", features)

    def test_server_roles_never_run_git(self):
        """Role de servidor só copia artefato; git é do desktop e do backup.

        O build do artefato é exceção declarada: a tarefa de git roda no controlador
        (`delegate_to: localhost`), nunca na máquina de destino.
        """
        for role in sorted(ROLES.iterdir()):
            if not role.is_dir() or role.name.startswith("trusted_device"):
                continue
            for path in sorted(role.rglob("*.yml")):
                tree = yaml.safe_load(path.read_text(encoding="utf-8"))
                for task in tasks(tree):
                    if not git_task(task):
                        continue
                    with self.subTest(role=role.name, file=str(path.relative_to(ROOT)),
                                      task=task.get("name")):
                        self.assertEqual(
                            task.get("delegate_to"), "localhost",
                            f"{path}: git só no controlador, nunca na máquina de destino",
                        )

    def test_host_scripts_never_run_git(self):
        """Script que roda na máquina (payload de bin/) também não fala com git."""
        for path in sorted((ROOT / "ansible" / "files").rglob("*.sh")):
            text = path.read_text(encoding="utf-8")
            with self.subTest(file=str(path.relative_to(ROOT))):
                self.assertIsNone(
                    re.search(r"(?m)^\s*(?:sudo\s+)?git\s+(?:clone|fetch|pull|reset|checkout|log)\b", text),
                    f"{path}: git em script de host",
                )


if __name__ == "__main__":
    unittest.main()
