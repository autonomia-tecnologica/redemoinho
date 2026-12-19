"""House of `redemoinho lab` (slice 4): panel CA, NAS manifest, TLS swap point and AdGuard; no VM.

The panel CA test runs the real `admin.py` and `prepare-deploy.sh` (the passphrase by stdin, without a
terminal) against a temporary lab state and a HOME that already holds a "person's" panel folder: the
CA, the admin certificate and the deploy package must land in the lab, and the person's folder must
stay untouched.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import lab_fakes
import lab_house
import lab_instance
from test_lab_instance import InstanceBase

RENDER = lab_fakes.REPO / "tools" / "desktop" / "redemoinho-cli" / "deploy" / "desktop" / "render.py"
HAVE_CRYPTO = importlib.util.find_spec("cryptography") is not None
HAVE_OPENSSL = shutil.which("openssl") is not None


class CaDirGuard(InstanceBase):
    def test_lab_ca_dir_is_inside_the_state(self):
        ca = lab_house.panel_ca_dir(self.paths)
        self.assertEqual(lab_house.check_ca_dir(self.paths, ca), Path(os.path.realpath(ca)))
        self.assertTrue(str(ca).startswith(str(self.paths.root)))

    def test_person_panel_dir_is_refused_even_through_a_link(self):
        person = Path(os.environ["HOME"]) / ".config" / "painel"
        person.mkdir(parents=True)
        with self.assertRaises(lab_house.HouseError):
            lab_house.check_ca_dir(self.paths, person)
        link = self.paths.keys / "painel-link"
        link.symlink_to(person)
        with self.assertRaises(lab_house.HouseError):
            lab_house.check_ca_dir(self.paths, link)

    def test_xdg_panel_dir_of_the_person_is_refused(self):
        xdg = self.paths.root / "xdg-pessoa"
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(xdg)}):
            with self.assertRaises(lab_house.HouseError):
                lab_house.check_ca_dir(self.paths, xdg / "painel")

    def test_outside_the_state_is_refused(self):
        with self.assertRaises(lab_house.HouseError):
            lab_house.check_ca_dir(self.paths, self.tmp / "outra" / "painel")

    def test_panel_env_points_every_path_into_the_lab(self):
        base = {"PATH": "/usr/bin", "HOME": str(self.tmp / "home"), "PANEL_CA_DIR": "/poison",
                "PANEL_STAGE_DIR": "/poison", "REDEMOINHO_PANEL_CONFIG": "/poison",
                "XDG_CONFIG_HOME": "/poison"}
        env = lab_house.panel_env(self.paths, base)
        for key in ("PANEL_CA_DIR", "PANEL_STAGE_DIR", "REDEMOINHO_PANEL_CONFIG", "XDG_CONFIG_HOME"):
            self.assertTrue(env[key].startswith(str(self.paths.root)), key)
        self.assertNotIn("/poison", json.dumps(env))

    def test_admin_always_passes_the_lab_ca_dir_and_the_passphrase_by_stdin(self):
        done = subprocess.CompletedProcess([], 0, "ok\n", "")
        with mock.patch.object(lab_house.subprocess, "run", return_value=done) as run:
            lab_house.admin(self.paths, ["revoke", "ABC"])
        argv = run.call_args.args[0]
        self.assertEqual(argv[argv.index("--ca-dir") + 1],
                         str(os.path.realpath(lab_house.panel_ca_dir(self.paths))))
        secret = lab_house.passphrase(self.paths)
        self.assertNotIn(secret, " ".join(argv))
        self.assertEqual(run.call_args.kwargs["input"], secret + "\n")
        self.assertTrue(run.call_args.kwargs["start_new_session"])
        self.assertNotIn(secret, json.dumps(run.call_args.kwargs["env"]))


@unittest.skipUnless(HAVE_CRYPTO and HAVE_OPENSSL, "precisa de cryptography e openssl")
class PanelCaReal(InstanceBase):
    def test_ensure_panel_builds_ca_admin_and_package_in_the_lab_only(self):
        person = Path(os.environ["HOME"]) / ".config" / "painel"
        person.mkdir(parents=True)
        (person / "marca").write_text("da pessoa\n", encoding="utf-8")
        changes = lab_house.ensure_panel(self.topology, self.paths)
        ca = lab_house.panel_ca_dir(self.paths)
        for name in ("ca.pem", "ca.key", "admin.pem", "admin.key", "revoked.txt"):
            self.assertTrue((ca / name).is_file(), name)
        for name in lab_house.PANEL_FILES:
            self.assertTrue((lab_house.stage_dir(self.paths) / name).is_file(), name)
        self.assertEqual(sorted(p.name for p in person.iterdir()), ["marca"])
        self.assertIn("CA do painel do lab", changes)
        config = json.loads((self.paths.instance / lab_house.PANEL_CONFIG).read_text())
        self.assertEqual(config, {"api_url": "https://painel.lab.test"})
        # Second call: nothing new (admin.py admin keeps the certificate; the package is the same).
        self.assertEqual(lab_house.ensure_panel(self.topology, self.paths), [])
        cert, key = lab_house.agent_certificate(self.paths, "nas")
        subject = subprocess.run(["openssl", "x509", "-in", str(cert), "-noout", "-subject"],
                                 capture_output=True, text=True, check=True).stdout
        self.assertIn("painel-agent-nas", subject)
        self.assertEqual(key.stat().st_mode & 0o777, 0o600)


class NasHouse(InstanceBase):
    def test_static_tls_names_match_the_render(self):
        spec = importlib.util.spec_from_file_location("lab_test_render", RENDER)
        render = importlib.util.module_from_spec(spec)
        sys.modules["lab_test_render"] = render
        spec.loader.exec_module(render)
        self.assertEqual(lab_house.STATIC_TLS, render.STATIC_TLS_FILES)

    def test_nas_vars_turn_on_the_panel_and_the_static_tls(self):
        nas = self.load(self.paths.instance / "ansible/inventory/host_vars/nas/vars.yml")
        self.assertEqual(nas["nas_caddy_tls"], "static")
        self.assertIs(nas["panel_enabled"], True)
        self.assertEqual(nas["panel_src_dir"], "/srv/redemoinho/apps/panel/backend")
        self.assertTrue(nas["panel_deploy_dir"].startswith(str(self.paths.instance)))

    def test_manifest_runs_the_house_stacks_and_the_caddy_sync(self):
        manifest = self.load(self.paths.instance / lab_instance.NAS_MANIFEST)
        self.assertEqual([s["name"] for s in manifest["stacks"]], ["adguard", "caddy"])
        self.assertEqual({u["name"] for u in manifest["units"]},
                         {"caddy-sync.service", "caddy-sync.timer"})
        for entry in manifest["units"] + manifest["dropins"]:
            self.assertTrue((lab_fakes.REPO / entry["source"]).is_file(), entry["source"])
        text = json.dumps(manifest).lower()
        for word in lab_instance.NAS_EXCLUDED:
            self.assertNotIn(word, text)
        values = self.load(self.paths.instance / "redemoinho.yaml")["values"]
        self.assertEqual(values["APPS_ROOT"], lab_house.APPS_ROOT)

    def test_adguard_rewrites_stand_in_for_the_public_dns(self):
        ips = {"nas": "100.64.0.3", "vps": "100.64.0.2"}
        text = lab_house.adguard_config(self.topology, ips)
        self.assertIn("    - 10.77.0.10\n    - 100.64.0.3\n", text)
        self.assertIn("address: 127.0.0.1:3000", text)
        rows = dict(lab_house.dns_rewrites(self.topology, ips))
        self.assertEqual(rows["*.lab.test"], "100.64.0.3")
        self.assertEqual(rows["apps.lab.test"], "100.64.0.2")
        self.assertEqual(rows["vpn.lab.test"], "10.0.2.100")
        before_join = lab_house.adguard_config(self.topology, {})
        self.assertNotIn("100.64.", before_join)

    def test_prepare_goes_by_stdin_and_brings_the_static_certificate(self):
        script = lab_house.prepare_script(self.topology, self.paths)
        self.assertIn("tls-server.crt", script)
        self.assertIn("download.docker.com", script)
        self.assertNotIn("CLOUDFLARE", script)
        calls = []

        def fake_run(topology, paths, node, text, **kwargs):
            calls.append((node, text))
            return subprocess.CompletedProcess([], 0, "changed: algo\n", "")

        with mock.patch.object(lab_house, "ensure_panel", return_value=[]), \
                mock.patch.object(lab_house.lab_ssh, "run", side_effect=fake_run):
            self.assertEqual(lab_house.prepare(self.topology, self.paths), ["algo"])
        self.assertEqual(calls[0][0], "nas")


if __name__ == "__main__":
    unittest.main()
