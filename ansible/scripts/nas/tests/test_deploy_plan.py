"""Schema comum e plano (`--plan`) do deploy; sem ssh, root ou Docker."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
NAS = ROOT / "ansible" / "scripts" / "nas"
NAS_FILES = ROOT / "ansible" / "files" / "nas"
HOST_PATHS = {
    "nas": NAS_FILES,
    "vps": ROOT / "ansible" / "files" / "vps",
    "desktop": ROOT / "ansible" / "files" / "desktop",
}
sys.path.insert(0, str(ROOT / "tools" / "deploy-kit"))
sys.path.insert(0, str(NAS))

import deploy  # noqa: E402
from deploy_kit.manifest import ManifestError, load_manifest  # noqa: E402
from deploy_kit.plan import declared_plan  # noqa: E402
from test_deploy import make_env, seed_healthy  # noqa: E402


class CommonSchemaTests(unittest.TestCase):
    def test_all_host_manifests_load_with_common_schema(self) -> None:
        expected = {
            "nas": ("ssh", "none", 15, 0),
            "vps": ("ssh", "apt", 1, 14),
            "desktop": ("local", "pacman", 2, 10),
        }
        for host, (transport, manager, stacks, packages) in expected.items():
            with self.subTest(host=host):
                name = "deploy.example.yaml" if host == "nas" else "deploy.yaml"
                manifest = load_manifest(HOST_PATHS[host] / name, base=ROOT)
                self.assertEqual(manifest.transport, transport)
                self.assertEqual(manifest.package_manager, manager)
                self.assertEqual(len(manifest.stacks), stacks)
                self.assertEqual(len(manifest.packages), packages)
                self.assertTrue(manifest.repos)
                self.assertIsInstance(manifest.units, tuple)
                self.assertIsInstance(manifest.dropins, tuple)
                self.assertIsInstance(manifest.files, tuple)
                self.assertIsInstance(manifest.symlinks, tuple)

    def test_secrets_are_only_paths(self) -> None:
        desktop = load_manifest(HOST_PATHS["desktop"] / "deploy.yaml", base=ROOT)
        beszel = next(stack for stack in desktop.stacks if stack.name == "beszel")
        self.assertTrue(beszel.env_file.endswith("/.config/beszel/.env"))
        nas = load_manifest(HOST_PATHS["nas"] / "deploy.example.yaml", base=ROOT)
        self.assertTrue(nas.repo("core").ssh_key.startswith("/"))
        for host in ("vps", "desktop"):
            text = (HOST_PATHS[host] / "deploy.yaml").read_text(encoding="utf-8")
            self.assertNotIn("cloudflare_dns01_token=", text)
            self.assertNotIn("BESZEL_KEY=", text)

    def test_manifest_rejects_unknown_package_manager(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deploy.yaml"
            path.write_text(
                "version: 1\nrepos:\n  - {name: core, local: ., path: /srv/core}\n"
                "package_manager: brew\n",
                encoding="utf-8",
            )
            with self.assertRaises(ManifestError):
                load_manifest(path, base=Path(tmp))


class DeclaredPlanTests(unittest.TestCase):
    def test_declared_plan_lists_every_section_without_transport(self) -> None:
        manifest = load_manifest(HOST_PATHS["desktop"] / "deploy.yaml", base=ROOT)
        report = declared_plan(manifest)
        self.assertTrue(report.ok())
        self.assertTrue(report.offline)
        self.assertEqual(report.mode, "plan")
        sections = {item.section for item in report.items}
        self.assertEqual(
            sections,
            {"clones", "units", "files", "stacks", "packages"},
        )
        json.dumps(report.as_dict())

    def test_cli_plan_offline_is_json(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = deploy.main(["--plan", "--json", "--offline"])
        self.assertEqual(code, 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["mode"], "plan")
        self.assertTrue(data["offline"])
        self.assertTrue(data["ok"])
        self.assertGreater(data["counts"]["ok"], 0)


class RemotePlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = __import__("tempfile").TemporaryDirectory()
        self.env = make_env(Path(self.tmp.name))
        seed_healthy(self.env)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_plan_reads_state_and_reports_drift_without_writing(self) -> None:
        healthy = self.env.dev().plan()
        self.assertTrue(healthy.ok(), healthy.items)
        self.assertEqual(healthy.mode, "plan")
        self.assertEqual(self.env.fake.writes, [])

        self.env.fake.files["/etc/systemd/system/demo.service"] = b"mudou\n"
        drift = self.env.dev().plan()
        self.assertFalse(drift.ok())
        self.assertGreaterEqual(drift.counts()["drift"], 1)
        self.assertEqual(self.env.fake.writes, [])


if __name__ == "__main__":
    unittest.main()
