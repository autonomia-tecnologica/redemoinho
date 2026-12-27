"""Role `trusted_device_stack` (stack beszel): estrutura estatica e execucao com `docker` falso."""

from __future__ import annotations

import stat
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ansible as base  # noqa: E402
from desktop_helpers import DEPLOY, ROLES, ROOT, _inventory, _play  # noqa: E402


class DesktopStackStructure(unittest.TestCase):
    """Estatico: o stack do desktop roda como o usuario (sem become), so com tag explicita."""

    STACK = ROLES / "trusted_device_stack"

    def test_never_tag_and_no_become(self):
        text = (self.STACK / "tasks" / "main.yml").read_text(encoding="utf-8")
        main = yaml.safe_load(text)
        self.assertEqual(sorted(main[0]["tags"]), ["trusted_device_stack"])
        self.assertNotIn("become", text)

    def test_catalog_matches_manifest_and_repo_compose(self):
        data = yaml.safe_load((self.STACK / "defaults" / "main.yml").read_text(encoding="utf-8"))
        beszel = data["trusted_device_stack_catalog"]["beszel"]
        self.assertEqual(beszel["compose"], "services/trusted-device/beszel/compose.yaml")
        self.assertTrue((ROOT / beszel["compose"]).is_file())
        self.assertTrue(beszel["env_file"].endswith("/.config/beszel/.env"))
        manifest = yaml.safe_load(DEPLOY.read_text(encoding="utf-8"))
        stack = [s for s in manifest["stacks"] if s["name"] == "beszel"][0]
        self.assertEqual(stack["file"], beszel["compose"])
        self.assertEqual(stack["env_file"], "~/.config/beszel/.env")

    def test_image_has_exact_tag(self):
        compose = yaml.safe_load((ROOT / "services" / "trusted-device" / "beszel" / "compose.yaml").read_text(encoding="utf-8"))
        for name, svc in compose["services"].items():
            self.assertRegex(svc["image"], r":v?\d+\.\d+\.\d+$", name)

    def test_never_reads_env_content(self):
        text = "\n".join(p.read_text(encoding="utf-8") for p in self.STACK.rglob("*.yml"))
        for banned in ("slurp", "include_vars", "lookup('file'", 'lookup("file"', "lineinfile"):
            self.assertNotIn(banned, text)


@unittest.skipUnless(base.HAVE_ANSIBLE, "ansible-playbook nao instalado")
class DesktopStackRun(unittest.TestCase):
    """Execucao com `docker` falso, HOME temporario e conexao local. Nenhum container sobe de verdade."""

    VALOR = "valor-falso-de-teste"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        (self.tmp / "home").mkdir()
        (self.tmp / "bin").mkdir()
        self.log = self.tmp / "docker.log"
        self.stub("docker", f'echo "docker $*" >> "{self.log}"\necho "Container beszel-agent Created" >&2\n')
        self.env = self.tmp / "home" / ".config" / "beszel" / ".env"
        self.compose = ROOT / "services" / "trusted-device" / "beszel" / "compose.yaml"

    def tearDown(self):
        self._tmp.cleanup()

    def stub(self, name: str, body: str) -> None:
        path = self.tmp / "bin" / name
        path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def inventory(self, selected: tuple[str, ...] = ("beszel",)) -> Path:
        return _inventory(self.tmp, ["trusted_device_stack"], {
            "trusted_device_stack_enabled": True,
            "trusted_device_stack_selected": list(selected),
        })

    def write_env(self) -> None:
        self.env.parent.mkdir(parents=True, exist_ok=True)
        self.env.write_text(f"BESZEL_KEY={self.VALOR}\n", encoding="utf-8")

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_syntax_check(self):
        result = _play(self.tmp, self.inventory(), "--syntax-check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_without_tag_runs_when_instance_opted_in(self):
        self.write_env()
        result = _play(self.tmp, self.inventory())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(self.calls()), 1)

    def test_missing_env_fails_and_starts_nothing(self):
        result = _play(self.tmp, self.inventory(), "--tags", "trusted_device_stack")
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("beszel", out)
        self.assertEqual(self.calls(), [])

    def test_empty_selection_fails(self):
        self.write_env()
        result = _play(self.tmp, self.inventory(()), "--tags", "trusted_device_stack")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("vazio", result.stdout + result.stderr)
        self.assertEqual(self.calls(), [])

    def test_unknown_stack_fails(self):
        self.write_env()
        result = _play(self.tmp, self.inventory(("inexistente",)), "--tags", "trusted_device_stack")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("nao existe", result.stdout + result.stderr)
        self.assertEqual(self.calls(), [])

    def test_check_mode_starts_nothing(self):
        self.write_env()
        result = _play(self.tmp, self.inventory(), "--check", "--tags", "trusted_device_stack")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls(), [])

    def test_up_passes_env_path_and_compose_and_never_prints_value(self):
        self.write_env()
        result = _play(self.tmp, self.inventory(), "--tags", "trusted_device_stack")
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, out)
        self.assertEqual(self.calls(), [f"docker compose --env-file {self.env} -f {self.compose} up -d"])
        self.assertNotIn(self.VALOR, out)


if __name__ == "__main__":
    unittest.main()
