"""Firewall do NAS (ansible/files/local-server/etc/nftables.conf, tabela `inet nas`): a 9092 do Authelia so aceita a
VPS na tailnet e o loopback (arch-328, sec-208). Estrutura estatica, `nft -c` e um laboratorio com
`unshare -rn` que carrega o ruleset de verdade e testa conexoes da VPS, de outro no da tailnet, do IPv6 da
tailnet, da LAN e de um container. O role grava o IP da VPS no arquivo de valores e recusa valor que nao
seja IPv4. Pula o que precisa de unshare, nft, ip, nsenter ou ansible quando faltam."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

from test_ansible import ANSIBLE, HAVE_ANSIBLE, ROLES, ROOT
from test_nas import HAVE_GIT, Lab

RULESET = ANSIBLE / "files" / "local-server" / "etc" / "nftables.conf"
LAB = Path(__file__).resolve().parent / "nas_nft_lab.py"
AUTHELIA = ROOT / "services" / "local-server" / "authelia" / "compose.yaml"
LAB_VALUES = "define lan_net = 192.0.2.0/24\ndefine nut_client = 192.0.2.10\ndefine border_server_tailnet_ip = 100.64.0.1\n"


def userns_lab() -> bool:
    if not all(shutil.which(t) for t in ("unshare", "nft", "ip", "nsenter")):
        return False
    return subprocess.run(["unshare", "-rn", "true"], capture_output=True, check=False).returncode == 0


def input_rules() -> list[str]:
    text = RULESET.read_text(encoding="utf-8")
    body = text.split("chain input {", 1)[1].split("chain prerouting", 1)[0]
    return [line.strip() for line in body.splitlines() if line.strip() and not line.strip().startswith("#")]


class Static(unittest.TestCase):
    def test_9092_accepts_only_the_vps_and_drops_the_rest_before_the_broad_accepts(self):
        rules = input_rules()
        port = [r for r in rules if "9092" in r]
        self.assertEqual(port, ['tcp dport 9092 iifname "tailscale0" ip saddr $border_server_tailnet_ip accept',
                                "tcp dport 9092 drop"])
        drop = rules.index("tcp dport 9092 drop")
        for broad in ('iifname "tailscale0" accept', 'iifname "docker0" accept', 'iifname "br-*" accept'):
            self.assertLess(drop, rules.index(broad), broad)
        self.assertLess(rules.index('iif "lo" accept'), drop)

    def test_authelia_is_host_network_without_published_port(self):
        """Host network e bind no IPv4 da tailnet: o Docker nao publica a 9092 (sem DNAT/FORWARD que
        contornaria a cadeia input da tabela `inet nas`)."""
        service = yaml.safe_load(AUTHELIA.read_text(encoding="utf-8"))["services"]["authelia"]
        self.assertEqual(service["network_mode"], "host")
        self.assertNotIn("ports", service)
        self.assertTrue(service["environment"]["AUTHELIA_SERVER_ADDRESS"].startswith("tcp://${TAILNET_IP_NAS"))


@unittest.skipUnless(userns_lab(), "precisa de unshare -rn, nft, ip e nsenter")
class Loaded(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        tmp = Path(self._tmp.name)
        (tmp / "lan.nft").write_text(LAB_VALUES, encoding="utf-8")
        self.ruleset = tmp / "nftables.conf"
        self.ruleset.write_text(RULESET.read_text(encoding="utf-8").replace(
            "/etc/nftables-lan.nft", str(tmp / "lan.nft")), encoding="utf-8")

    def test_nft_check(self):
        result = subprocess.run(["unshare", "-rn", "nft", "-c", "-f", str(self.ruleset)],
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_lab_only_vps_and_loopback_reach_9092(self):
        result = subprocess.run(["unshare", "-rn", sys.executable, "-I", str(LAB), str(self.ruleset)],
                                capture_output=True, text=True, check=False, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        seen = json.loads(result.stdout.strip().splitlines()[-1])
        reach = {who: ports["9092"] for who, ports in seen.items()}
        self.assertEqual(reach, {"vps": "open", "loopback": "open", "nas_itself": "open",
                                 "tailnet_node": "dropped", "tailnet_ipv6": "dropped",
                                 "lan": "dropped", "container": "dropped"})
        # The rest of the tailnet policy did not change: 443 still answers the tailnet.
        self.assertEqual(seen["tailnet_node"]["443"], "open")
        self.assertEqual(seen["lan"]["443"], "dropped")


@unittest.skipUnless(HAVE_ANSIBLE and HAVE_GIT, "precisa de ansible-playbook e git")
class Values(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.lab = Lab(Path(self._tmp.name))
        (self.lab.tmp / "etc").mkdir()

    def values(self, vps: str) -> None:
        self.lab.publish("instance", "redemoinho.yaml", yaml.safe_dump({"values": {
            "LAN_NET": "192.0.2.0/24", "NUT_CLIENT": "192.0.2.10", "BORDER_SERVER_TAILNET_IP": vps}}))

    def test_values_file_carries_the_vps_address(self):
        tasks = yaml.safe_load((ROLES / "local_server" / "tasks" / "values_files.yml").read_text(encoding="utf-8"))
        task = next(t for t in tasks if t.get("ansible.builtin.copy", {}).get("dest", "").endswith("nftables-lan.nft"))
        self.assertIn("define border_server_tailnet_ip = {{ local_server_values.BORDER_SERVER_TAILNET_IP }}\n", task["ansible.builtin.copy"]["content"])

    def test_refuses_a_vps_address_that_is_not_ipv4(self):
        """A value with nft syntax would open the port to anyone: the role stops before writing the file."""
        self.values("100.64.0.1 accept; tcp dport 22")
        result = self.lab.run("--tags", "firewall")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("BORDER_SERVER_TAILNET_IP", result.stdout + result.stderr)
        self.assertFalse((self.lab.tmp / "etc" / "nftables-lan.nft").exists())

if __name__ == "__main__":
    unittest.main()
