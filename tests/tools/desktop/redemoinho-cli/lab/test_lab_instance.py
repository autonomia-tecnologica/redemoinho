"""Synthetic instance and `apply` of `redemoinho lab` with fake binaries; no VM, no Ansible, no network.

The deploy is the real `redemoinho deploy` entry, run as a child with the lab environment and a
fake `ansible-playbook` that records argv, environment and the extra-vars. The checkout it sees has a
poisoned `instance/` (values that must never reach the lab), so the tests prove that the AT_WS_CONFIG,
the absolute `deploy.root` and the lab inventory win and that nothing of the real instance is read.
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lab_fakes
import lab_apply
import lab_instance
import lab_reuse
import lab_state
import lab_topology

REAL_TOPOLOGY = json.loads(lab_topology.TOPOLOGY_FILE.read_text(encoding="utf-8"))
POISON = "real-instance.invalid"


class InstanceBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = lab_fakes.fake_env(self.tmp)
        self.env["ANSIBLE_INVENTORY"] = "/poison/inventory"
        self.env["SOPS_AGE_KEY_FILE"] = "/poison/age.txt"
        self.env["AT_WS_CONFIG"] = "/poison/config.yaml"
        patcher = mock.patch.dict(os.environ, self.env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        images = lab_topology.parse_pins(lab_fakes.pins_text())
        self.topology = lab_topology.parse_topology(REAL_TOPOLOGY, images)
        self.paths = lab_state.Paths.from_env()
        lab_state.prepare(self.paths, self.topology.names())
        self.paths.ssh_key.write_text("fake private key\n", encoding="utf-8")
        self.paths.ssh_key.with_suffix(".pub").write_text(
            "ssh-ed25519 " + "A" * 68 + " redemoinho-lab\n", encoding="utf-8")
        self.ports = {"vps": 40001, "nas": 40002, "desktop": 40003}
        self.created = lab_instance.ensure(self.topology, self.paths, self.ports)

    def load(self, path):
        return lab_reuse.yaml_min().loads(path.read_text(encoding="utf-8"))


class InstanceTest(InstanceBase):
    def test_layout_mirrors_the_real_instance(self):
        inst = self.paths.instance
        for rel in ("redemoinho.yaml", "ansible/inventory/hosts.yml",
                    "ansible/inventory/group_vars/all.yml",
                    "ansible/inventory/host_vars/vps/features.yml",
                    "ansible/inventory/host_vars/vps/vars.yml",
                    "ansible/inventory/host_vars/nas/vars.yml",
                    "hosts/desktop/ansible/inventory/host_vars/desktop/vars.yml",
                    "hosts/nas/deploy.yaml", "dotfiles/secrets.enc.yaml",
                    "dotfiles/pkg/pkglist.txt"):
            self.assertTrue((inst / rel).is_file(), rel)
        marker = self.load(inst / "ansible/inventory/group_vars/all.yml")
        self.assertEqual(marker["redemoinho_instance_marker"], lab_instance.MARKER_VALUE)

    def test_state_is_private(self):
        for path in [self.paths.instance, self.paths.config_dir, self.paths.keys,
                     *self.paths.instance.rglob("*")]:
            mode = path.stat().st_mode & 0o777
            self.assertEqual(mode, 0o700 if path.is_dir() else 0o600, path)

    def test_config_is_absolute_and_every_host_uses_ssh(self):
        config = self.load(self.paths.config_file)
        deploy = config["deploy"]
        self.assertEqual(deploy["root"], str(self.paths.instance))
        self.assertEqual(set(deploy["hosts"]), {"vps", "nas", "desktop"})
        for name, spec in deploy["hosts"].items():
            self.assertIs(spec["ssh"], True, name)
            self.assertTrue(spec["inventory"].startswith(str(self.paths.instance) + "/"), name)

    def test_check_config_refuses_local_or_outside(self):
        config = lab_instance.deploy_config(self.paths)
        config["deploy"]["hosts"]["desktop"]["ssh"] = False
        with self.assertRaises(lab_instance.InstanceError):
            lab_instance.check_config(self.paths, config)
        config = lab_instance.deploy_config(self.paths)
        config["deploy"]["root"] = "instance"
        with self.assertRaises(lab_instance.InstanceError):
            lab_instance.check_config(self.paths, config)

    def test_paths_never_leave_the_lab_or_the_checkout(self):
        repo = str(lab_instance.REPO)
        for path in self.paths.instance.rglob("*.yml"):
            for value in _strings(self.load(path)):
                if value.startswith("/") and not value.startswith(("/srv/", "/etc/", "/home/", "/var/")):
                    # The public base package list is read from the checkout, wherever it is.
                    self.assertTrue(value.startswith((str(self.paths.root) + "/", repo + "/")),
                                    (path, value))
                self.assertFalse(value.startswith(repo + "/instance"), (path, value))
        nas = self.load(self.paths.instance / "ansible/inventory/host_vars/nas/vars.yml")
        self.assertEqual(nas["local_server_values_file"], str(self.paths.instance / "redemoinho.yaml"))
        self.assertTrue(nas["api_ca_dir"].startswith(str(self.paths.root)))

    def test_nas_manifest_has_no_nas_hardware(self):
        text = (self.paths.instance / "hosts/nas/deploy.yaml").read_text(encoding="utf-8").lower()
        for word in lab_instance.NAS_EXCLUDED:
            self.assertNotIn(word, text)
        manifest = self.load(self.paths.instance / "hosts/nas/deploy.yaml")
        self.assertNotIn("sudoers", manifest)
        self.assertEqual([repo["name"] for repo in manifest["repos"]], ["core"])
        self.assertNotIn("CHANGEME", text.upper())

    def test_values_are_synthetic(self):
        values = self.load(self.paths.instance / "redemoinho.yaml")["values"]
        self.assertEqual(values["DOMAIN"], "lab.test")
        self.assertEqual(values["BORDER_SERVER_TAILNET_IP"], "127.0.0.1")
        self.assertEqual(self.load(self.paths.instance / "redemoinho.yaml")["extensions"], [])

    def test_vault_once_by_file_and_lab_key(self):
        self.assertTrue(self.created)
        calls = lab_fakes.read_log(self.env, "sops")
        self.assertEqual(len(calls), 1)
        argv = calls[0]
        self.assertIn("--encrypt", argv)
        self.assertIn("age1" + "q" * 58, argv)
        self.assertFalse(any(arg.startswith(lab_instance.PROBE_KEY + ":") for arg in argv))
        self.assertFalse((self.paths.tmp / "vault.plain.json").exists())
        vault = (self.paths.instance / "dotfiles/secrets.enc.yaml").read_text(encoding="utf-8")
        self.assertIn("ENC[fake]", vault)
        again = lab_instance.ensure(self.topology, self.paths, self.ports)
        self.assertFalse(again)
        self.assertEqual(len(lab_fakes.read_log(self.env, "sops")), 1)
        self.assertEqual(lab_instance.sops_env(self.paths)["SOPS_AGE_KEY_FILE"],
                         str(self.paths.age_key))

    def test_vault_left_in_clear_is_removed(self):
        (self.paths.instance / "dotfiles/secrets.enc.yaml").unlink()
        sops = Path(self.env["PATH"].split(":")[0]) / "sops"
        sops.write_text("#!/usr/bin/env python3\nimport shutil, sys\na = sys.argv[1:]\n"
                        "shutil.copy(a[-1], a[a.index('--output') + 1])\n", encoding="utf-8")
        with self.assertRaises(lab_instance.InstanceError):
            lab_instance.ensure(self.topology, self.paths, self.ports)
        self.assertFalse((self.paths.instance / "dotfiles/secrets.enc.yaml").exists())

    def test_connection_follows_the_ports(self):
        conn = self.load(self.paths.instance / "ansible/inventory/host_vars/vps/connection.yml")
        self.assertEqual(conn, {"ansible_host": "127.0.0.1", "ansible_port": 40001,
                                "ansible_user": "admin"})
        lab_instance.write_connections(self.topology, self.paths, {"vps": 40999})
        conn = self.load(self.paths.instance / "ansible/inventory/host_vars/vps/connection.yml")
        self.assertEqual(conn["ansible_port"], 40999)
        desk = self.paths.instance / "hosts/desktop/ansible/inventory/host_vars/desktop"
        self.assertEqual(self.load(desk / "connection.yml")["ansible_port"], 40003)


class DeployResolutionTest(InstanceBase):
    """The real `redemoinho deploy` child, under the lab environment, against a poisoned checkout."""

    def setUp(self):
        super().setUp()
        self.checkout = self.tmp / "checkout"
        for rel in ("ansible/playbooks/site.yml", "ansible/playbooks/nas.yml"):
            (self.checkout / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.checkout / rel).write_text("- hosts: all\n", encoding="utf-8")
        (self.checkout / "ansible/ansible.cfg").write_text("[defaults]\n", encoding="utf-8")
        poison = self.checkout / "instance"
        (poison / "ansible/inventory").mkdir(parents=True)
        (poison / "hosts/desktop/ansible/inventory").mkdir(parents=True)
        (poison / "hosts/nas").mkdir(parents=True)
        (poison / "hosts/nas/deploy.yaml").write_text("version: 1\nrepos: []\n", encoding="utf-8")
        (poison / "redemoinho.yaml").write_text(
            f"values:\n  DOMAIN: {POISON}\nextensions:\n  - path: extras/x\n    targets: [nas]\n",
            encoding="utf-8")

    def deploy(self, node, *extra):
        env = lab_apply.deploy_env(self.paths)
        env["REDEMOINHO_ROOT"] = str(self.checkout)
        env["SSH_AUTH_SOCK"] = str(self.tmp / "agent.sock")
        result = subprocess.run(lab_apply.deploy_argv(node, extra), env=env, capture_output=True,
                                text=True, cwd=str(self.tmp))
        self.assertTrue((Path(self.env["FAKE_STATE"]) / "ansible-runs.jsonl").is_file(), result.stdout[-600:] + result.stderr[-900:])
        runs = (Path(self.env["FAKE_STATE"]) / "ansible-runs.jsonl").read_text().splitlines()
        return result, json.loads(runs[-1])

    def test_every_host_resolves_inside_the_lab(self):
        for node in ("vps", "nas", "desktop"):
            result, run = self.deploy(node)
            self.assertEqual(result.returncode, 0, result.stderr)
            argv = run["argv"]
            inventory = Path(argv[argv.index("-i") + 1])
            self.assertTrue(str(inventory).startswith(str(self.paths.instance) + "/"), node)
            self.assertEqual(argv[argv.index("--limit") + 1], node)
            self.assertNotIn("--ask-become-pass", argv)
            self.assertNotIn(str(self.checkout / "instance"), json.dumps(run))
            self.assertEqual(run["env"]["AT_WS_CONFIG"], str(self.paths.config_file))
            self.assertNotIn("ANSIBLE_INVENTORY", run["env"])
            self.assertEqual(run["env"]["SOPS_AGE_KEY_FILE"], str(self.paths.age_key))
            self.assertEqual(run["env"]["ANSIBLE_COLLECTIONS_PATH"], str(self.paths.collections))
            self.assertEqual(lab_apply.parse_recap(node, result.stdout.splitlines())["failed"], 0)

    def test_vps_house_values_come_from_the_lab(self):
        _, run = self.deploy("vps", "--tags", "bootstrap")
        extra = run["extra"][0]
        self.assertEqual(extra["border_server_domain"], "lab.test")
        self.assertEqual(extra["ansible_host"], "127.0.0.1")
        self.assertNotIn(POISON, json.dumps(run))
        self.assertEqual(run["argv"][run["argv"].index("--tags") + 1], "bootstrap")


class ApplyTest(InstanceBase):
    def test_recap_parsing(self):
        lines = ["PLAY RECAP ****", "localhost : ok=1 changed=0 unreachable=0 failed=0",
                 "nas                        : ok=30   changed=2    unreachable=0    failed=0"]
        self.assertEqual(lab_apply.parse_recap("nas", lines),
                         {"ok": 30, "changed": 2, "unreachable": 0, "failed": 0})
        self.assertIsNone(lab_apply.parse_recap("vps", lines))

    def test_passes_and_order(self):
        self.assertEqual(lab_apply.select_nodes(self.topology, None), ["vps", "nas", "desktop"])
        self.assertEqual([s for s, _ in lab_apply.PASSES["vps"]], ["bootstrap", "roles"])
        self.assertEqual([s for s, _ in lab_apply.PASSES["nas"]], ["roles"])
        with self.assertRaises(lab_topology.TopologyError):
            lab_apply.select_nodes(self.topology, "router")

    def test_env_scrubs_the_person(self):
        env = lab_apply.deploy_env(self.paths, {"ANSIBLE_CONFIG": "/x", "SOPS_AGE_KEY": "k",
                                                "SSH_AUTH_SOCK": "/person", "AT_HARNESS_DIR": "/h",
                                                "PATH": "/bin"})
        self.assertNotIn("ANSIBLE_CONFIG", env)
        self.assertNotIn("SOPS_AGE_KEY", env)
        self.assertNotIn("AT_HARNESS_DIR", env)
        self.assertEqual(env["SSH_AUTH_SOCK"], str(self.paths.agent_sock))
        self.assertEqual(env["PATH"], "/bin")
        self.assertIn(f"UserKnownHostsFile={self.paths.known_hosts}", env["ANSIBLE_SSH_ARGS"])
        self.assertIn("-F /dev/null", env["ANSIBLE_SSH_ARGS"])
        for key in ("ANSIBLE_HOME", "ANSIBLE_LOCAL_TEMP", "TMPDIR", "WS_STATE"):
            self.assertTrue(env[key].startswith(str(self.paths.root)), key)

    def test_collections_pin_from_requirements(self):
        pins = lab_apply.pinned_collections()
        self.assertIn("community.sops", pins)
        status = dict((n, (w, h)) for n, w, h in lab_apply.collections_status(self.paths))
        self.assertIsNone(status["community.sops"][1])
        target = self.paths.collections / "ansible_collections/community/sops"
        target.mkdir(parents=True)
        (target / "MANIFEST.json").write_text(json.dumps(
            {"collection_info": {"version": pins["community.sops"]}}), encoding="utf-8")
        lab_apply.ensure_collections(self.paths, {})  # present: no ansible-galaxy call

    def test_apply_refuses_node_down(self):
        with self.assertRaises(lab_apply.ApplyError):
            lab_apply.apply(self.topology, self.paths, "nas")


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


if __name__ == "__main__":
    unittest.main()
