"""`redemoinho_deploy.plan`: merge the host manifest with the extensions the instance declares."""
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli"
sys.path[:0] = [str(ROOT), str(ROOT / "deploy")]

from redemoinho_deploy import plan as deploy_plan  # noqa: E402


CONF = """\
values:
  DOMAIN: example.test
extensions:
  - path: extras/media
    targets: [nas]
"""

MANIFEST = """\
version: 1
ssh: nas
repos:
  - name: extras
    local: extras
    path: /srv/redemoinho-extras
stacks:
  - name: core
    repo: extras
    file: core/compose.yaml
    project: core
"""

FRAGMENT = """\
units:
  - name: media-watch.service
    repo: extras
    source: media/watch.service
    dest: /etc/systemd/system/media-watch.service
stacks:
  - name: media
    repo: extras
    file: media/compose.yaml
    project: media
"""


class PlanTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.checkout = Path(self._tmp.name).resolve()
        self.instance = self.checkout / "instance"
        (self.instance / "hosts" / "nas").mkdir(parents=True)
        (self.instance / "redemoinho.yaml").write_text(CONF, encoding="utf-8")
        (self.instance / "hosts" / "nas" / "deploy.yaml").write_text(MANIFEST, encoding="utf-8")
        (self.checkout / "extras" / "media" / "deploy").mkdir(parents=True)
        (self.checkout / "extras" / "media" / "services.yaml").write_text(
            "services: []\n", encoding="utf-8")
        (self.checkout / "extras" / "media" / "icons").mkdir()
        (self.checkout / "extras" / "media" / "icons" / "jellyfin.svg").write_text(
            "<svg/>\n", encoding="utf-8")
        (self.checkout / "extras" / "media" / "deploy" / "nas.yaml").write_text(
            FRAGMENT, encoding="utf-8")

    def merge(self, host="nas"):
        return deploy_plan.merge_host(
            self.checkout, self.instance, host,
            self.instance / "hosts" / host / "deploy.yaml",
        )

    def test_extensions_are_read_in_order(self):
        self.assertEqual(deploy_plan.extensions(self.instance), [
            {"path": "extras/media", "targets": ["nas"]},
        ])

    def test_catalog_is_found(self):
        self.assertEqual(deploy_plan.catalogs(self.checkout, self.instance), [
            self.checkout / "extras" / "media" / "services.yaml",
        ])

    def test_icons_dir_is_found(self):
        self.assertEqual(deploy_plan.icon_dirs(self.checkout, self.instance), [
            self.checkout / "extras" / "media" / "icons",
        ])

    def test_merge_appends_units_and_stacks(self):
        merged, catalogs = self.merge()
        self.assertEqual([item["name"] for item in merged["stacks"]], ["core", "media"])
        self.assertEqual([item["name"] for item in merged["units"]], ["media-watch.service"])
        self.assertEqual(catalogs, [self.checkout / "extras" / "media" / "services.yaml"])

    def test_merge_appends_obsolete_and_credentials(self):
        """O fragmento declara o caminho que o app abandonou e a credencial injetada; o host mantém os seus."""
        (self.instance / "hosts" / "nas" / "deploy.yaml").write_text(
            MANIFEST + "obsolete:\n  - path: /etc/antigo\n    requires: /etc/novo\n", encoding="utf-8")
        (self.checkout / "extras" / "media" / "deploy" / "nas.yaml").write_text(
            FRAGMENT
            + "obsolete:\n  - name: plugin\n    path: /srv/app/plugin\n    requires: /srv/app/state.py\n"
            + "credentials:\n  - name: app-admin\n    user: admin\n    caddy_file: app-basic\n"
            + "    caddy_format: basic\n",
            encoding="utf-8",
        )
        merged, _ = self.merge()
        self.assertEqual([item["path"] for item in merged["obsolete"]], ["/etc/antigo", "/srv/app/plugin"])
        self.assertEqual([item["name"] for item in merged["credentials"]], ["app-admin"])

    def test_obsolete_from_fragment_needs_a_name(self):
        (self.checkout / "extras" / "media" / "deploy" / "nas.yaml").write_text(
            "obsolete:\n  - path: /srv/app/plugin\n    requires: /srv/app/state.py\n", encoding="utf-8")
        with self.assertRaisesRegex(deploy_plan.PlanError, "obsolete: cada entrada precisa de `name`"):
            self.merge()

    def test_duplicate_name_is_an_error(self):
        (self.checkout / "extras" / "media" / "deploy" / "nas.yaml").write_text(
            "stacks:\n  - name: core\n    repo: extras\n    file: media/compose.yaml\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(deploy_plan.PlanError, "já existe.*core"):
            self.merge()

    def test_identical_manual_copy_is_migrated_without_duplicating(self):
        (self.checkout / "extras" / "media" / "deploy" / "nas.yaml").write_text(
            "stacks:\n"
            "  - name: core\n"
            "    repo: extras\n"
            "    file: core/compose.yaml\n"
            "    project: core\n",
            encoding="utf-8",
        )
        merged, _ = self.merge()
        self.assertEqual([item["name"] for item in merged["stacks"]], ["core"])

    def test_missing_fragment_is_an_error(self):
        (self.checkout / "extras" / "media" / "deploy" / "nas.yaml").unlink()
        with self.assertRaisesRegex(deploy_plan.PlanError, "falta deploy/nas.yaml"):
            self.merge()

    def test_missing_extension_directory_is_an_error(self):
        (self.instance / "redemoinho.yaml").write_text(
            "extensions:\n  - path: extras/nao-existe\n    targets: [nas]\n", encoding="utf-8")
        with self.assertRaisesRegex(deploy_plan.PlanError, "pasta ausente"):
            self.merge()

    def test_path_escape_is_an_error(self):
        (self.instance / "redemoinho.yaml").write_text(
            "extensions:\n  - path: ../fora\n    targets: [nas]\n", encoding="utf-8")
        with self.assertRaisesRegex(deploy_plan.PlanError, "escapa do checkout"):
            self.merge()

    def test_extension_for_another_host_is_ignored(self):
        self.assertEqual(self.merge("vps"), (None, []))

    def test_entry_repo_must_exist_in_manifest(self):
        (self.checkout / "extras" / "media" / "deploy" / "nas.yaml").write_text(
            "stacks:\n  - name: media\n    repo: outro\n    file: media/compose.yaml\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(deploy_plan.PlanError, "não está em `repos`"):
            self.merge()

    def test_manifest_is_written_outside_the_repo_and_private(self):
        merged, _ = self.merge()
        path = deploy_plan.write_manifest(merged)
        self.addCleanup(path.unlink, missing_ok=True)
        self.assertNotIn(self.checkout, path.parents)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertIn("media-watch.service", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
