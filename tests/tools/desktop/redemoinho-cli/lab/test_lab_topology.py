"""Topology and image pins of `redemoinho lab`: closed form, real files and refusals."""
import copy
import json
import unittest

import lab_fakes  # noqa: F401  (puts the tool on sys.path)
import lab_topology as topo

REAL = json.loads(topo.TOPOLOGY_FILE.read_text(encoding="utf-8"))


class RealTopologyTest(unittest.TestCase):
    def setUp(self):
        self.topology = topo.load()

    def test_three_nodes_with_the_designed_resources(self):
        self.assertEqual(self.topology.names(), ["vps", "nas", "desktop"])
        sizes = {n.name: (n.mem_mb, n.cpus, n.disk_gb) for n in self.topology.nodes}
        self.assertEqual(sizes, {"vps": (1024, 2, 20), "nas": (2048, 2, 30),
                                 "desktop": (4096, 4, 30)})
        self.assertEqual(self.topology.domain, "lab.test")

    def test_vps_has_only_the_internet_nic(self):
        self.assertIsNone(self.topology.node("vps").lan)

    def test_nas_lan_nic_matches_enp3s0_by_mac(self):
        lan = self.topology.node("nas").lan
        self.assertEqual(lan.ifname, "enp3s0")
        self.assertRegex(lan.mac, topo.MAC)

    def test_macs_are_unique_and_lan_macs_listed(self):
        macs = [n.inet_mac for n in self.topology.nodes] + self.topology.lan_macs()
        self.assertEqual(len(macs), len(set(macs)))
        self.assertEqual(len(self.topology.lan_macs()), 2)

    def test_pins_are_dated_https_with_sha256(self):
        images = topo.parse_pins(topo.PINS_FILE.read_text(encoding="utf-8"))
        self.assertEqual(set(images), {"debian-13", "arch"})
        for image in images.values():
            self.assertTrue(image.url.startswith("https://"))
            self.assertRegex(image.filename, r"\d{8}")
            self.assertEqual(len(image.sha256), 64)
        self.assertIn("debian-13-genericcloud", images["debian-13"].filename)
        self.assertEqual(self.topology.node("nas").image, "debian-13")

    def test_select(self):
        self.assertEqual([n.name for n in topo.select(self.topology, ["desktop", "nas", "nas"])],
                         ["desktop", "nas"])
        with self.assertRaises(topo.TopologyError):
            topo.select(self.topology, ["router"])


class RefusalTest(unittest.TestCase):
    def setUp(self):
        self.images = topo.parse_pins(lab_fakes.pins_text())

    def broken(self, mutate):
        data = copy.deepcopy(REAL)
        mutate(data)
        with self.assertRaises(topo.TopologyError):
            topo.parse_topology(data, self.images)

    def test_valid_copy_passes(self):
        topo.parse_topology(copy.deepcopy(REAL), self.images)

    def test_refusals(self):
        cases = {
            "schema": lambda d: d.update(schema=2),
            "nome": lambda d: d["nodes"].update({"Bad Name": d["nodes"]["vps"]}),
            "mac fora do OUI do QEMU": lambda d: d["nodes"]["vps"].update(inet_mac="00:11:22:33:44:55"),
            "mac repetido": lambda d: d["nodes"]["desktop"]["lan"].update(
                mac=d["nodes"]["nas"]["lan"]["mac"]),
            "ip fora da LAN": lambda d: d["nodes"]["nas"]["lan"].update(ip="192.168.1.10"),
            "ip repetido": lambda d: d["nodes"]["desktop"]["lan"].update(ip="10.77.0.10"),
            "broadcast": lambda d: d["nodes"]["nas"]["lan"].update(ip="10.77.0.255"),
            "LAN pública": lambda d: d["lan"].update(cidr="8.8.8.0/24"),
            "imagem sem pin": lambda d: d["nodes"]["vps"].update(image="ubuntu"),
            "RAM": lambda d: d["nodes"]["vps"].update(mem_mb=10),
            "ifname": lambda d: d["nodes"]["nas"]["lan"].update(ifname="eth0;rm"),
        }
        for what, mutate in cases.items():
            with self.subTest(what):
                self.broken(mutate)

    def test_pin_refusals(self):
        sha = "a" * 64
        bad = [
            f"x file.qcow2 http://example.invalid/file.qcow2 sha256:{sha}",
            f"x file.qcow2 https://example.invalid/other.qcow2 sha256:{sha}",
            "x file.qcow2 https://example.invalid/file.qcow2 sha256:abc",
            f"x file.qcow2 https://example.invalid/file.qcow2 sha256:{sha} extra",
        ]
        for line in bad:
            with self.subTest(line), self.assertRaises(topo.TopologyError):
                topo.parse_pins(line)


if __name__ == "__main__":
    unittest.main()
