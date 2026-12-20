"""cloud-init seed: user-data, meta-data, network-config v2 and the CIDATA ISO."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

import lab_fakes
import lab_seed
import lab_topology

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

PUBKEY = "ssh-ed25519 " + "A" * 68 + " redemoinho-lab"


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.topology = lab_topology.load()
        self.nas = self.topology.node("nas")
        self.files = lab_seed.render(self.topology, self.nas, PUBKEY, "0123456789ab")

    def test_exactly_the_three_nocloud_files(self):
        self.assertEqual(sorted(self.files), sorted(lab_seed.SEED_FILES))

    def test_user_data_has_lab_key_no_password_no_root(self):
        text = self.files["user-data"]
        self.assertTrue(text.startswith("#cloud-config\n"))
        self.assertIn("disable_root: true", text)
        self.assertIn("ssh_pwauth: false", text)
        self.assertIn("lock_passwd: true", text)
        self.assertIn(PUBKEY, text)
        self.assertNotIn("passwd:", text.replace("lock_passwd", ""))
        self.assertIn("hostname: nas", text)

    @unittest.skipIf(yaml is None, "python-yaml ausente")
    def test_texts_are_valid_yaml(self):
        data = yaml.safe_load(self.files["user-data"])
        self.assertEqual(data["users"][0]["name"], "admin")
        self.assertEqual(data["users"][0]["ssh_authorized_keys"], [PUBKEY])
        net = yaml.safe_load(self.files["network-config"])
        self.assertEqual(net["version"], 2)
        lan = net["ethernets"]["enp3s0"]
        self.assertEqual(lan["match"]["macaddress"], self.nas.lan.mac)
        self.assertEqual(lan["set-name"], "enp3s0")
        self.assertEqual(lan["addresses"], ["10.77.0.10/24"])
        self.assertEqual(net["ethernets"]["wan0"]["match"]["macaddress"], self.nas.inet_mac)
        meta = yaml.safe_load(self.files["meta-data"])
        self.assertEqual(meta["instance-id"], "redemoinho-lab-0123456789ab-nas")

    def test_vps_network_has_no_lan(self):
        vps = lab_seed.network_config(self.topology, self.topology.node("vps"))
        self.assertNotIn("10.77.0.", vps)
        self.assertIn("wan0", vps)

    def test_refuses_bad_key_and_run_id(self):
        with self.assertRaises(lab_seed.SeedError):
            lab_seed.user_data(self.topology, self.nas, "ssh-rsa AAAA x\nruncmd: [x]")
        with self.assertRaises(lab_seed.SeedError):
            lab_seed.meta_data(self.nas, "../x")


class IsoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.seed = self.tmp / "seed"
        self.seed.mkdir()
        topology = lab_topology.load()
        lab_seed.write_seed(self.seed, lab_seed.render(topology, topology.node("nas"), PUBKEY,
                                                       "0123456789ab"))
        self.env = lab_fakes.fake_env(self.tmp)
        self.old_env = dict(os.environ)
        self.addCleanup(self.restore)

    def restore(self):
        os.environ.clear()
        os.environ.update(self.old_env)

    def test_argv_grafts_each_name_with_cidata(self):
        argv = lab_seed.xorriso_argv(self.seed, self.tmp / "seed.iso")
        self.assertEqual(argv[argv.index("-volid") + 1], "CIDATA")
        for name in lab_seed.SEED_FILES:
            self.assertIn(f"{name}={self.seed / name}", argv)

    def test_fake_xorriso_iso_is_checked(self):
        os.environ.update(self.env)
        iso = self.tmp / "seed.iso"
        lab_seed.build_iso(self.seed, iso)
        self.assertEqual(lab_seed.volume_id(iso), "CIDATA")
        self.assertEqual(oct(iso.stat().st_mode & 0o777), "0o600")

    def test_wrong_label_is_refused(self):
        os.environ.update(self.env)
        os.environ["FAKE_LABEL"] = "OTHER"
        with self.assertRaises(lab_seed.SeedError):
            lab_seed.build_iso(self.seed, self.tmp / "seed.iso")

    def test_missing_file_and_stray_file_are_refused(self):
        (self.seed / "meta-data").unlink()
        with self.assertRaises(lab_seed.SeedError):
            lab_seed.build_iso(self.seed, self.tmp / "seed.iso")
        (self.seed / "stray").write_text("x")
        with self.assertRaises(lab_seed.SeedError):
            lab_seed.write_seed(self.seed, {n: "" for n in lab_seed.SEED_FILES})

    @unittest.skipIf(shutil.which("xorriso") is None, "xorriso ausente")
    def test_real_xorriso_writes_cidata(self):
        iso = self.tmp / "real.iso"
        lab_seed.build_iso(self.seed, iso)
        self.assertEqual(lab_seed.volume_id(iso), "CIDATA")


if __name__ == "__main__":
    unittest.main()
