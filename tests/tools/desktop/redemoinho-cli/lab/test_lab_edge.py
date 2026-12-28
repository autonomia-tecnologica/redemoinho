"""Edge of `redemoinho lab` (slice 3) without VMs: PKI, vault, instance of the edge, QEMU edge
forwards, the controller CLI, the edge relay and proxy, and the preparation script of the nodes.

The CA and certificates use the real `openssl` (local, no network); sops and age are the fakes.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import lab_fakes  # noqa: I001 (first: puts the lab on sys.path)
import lab_controller
import lab_edge
import lab_instance
import lab_pki
import lab_qemu
import lab_relay
import lab_reuse
import lab_state
import lab_topology

REAL_TOPOLOGY = json.loads(lab_topology.TOPOLOGY_FILE.read_text(encoding="utf-8"))
ENTRY = Path(lab_topology.__file__).resolve().parent / "redemoinho-lab"


class EdgeBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = lab_fakes.fake_env(self.tmp)
        patcher = mock.patch.dict(os.environ, self.env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        images = lab_topology.parse_pins(lab_fakes.pins_text())
        self.topology = lab_topology.parse_topology(REAL_TOPOLOGY, images)
        self.paths = lab_state.Paths.from_env()
        lab_state.prepare(self.paths, self.topology.names())
        lab_state.write_state(self.paths, {"run_id": "0123456789ab", "edge_port": 41000})
        self.paths.ssh_key.write_text("fake private key\n", encoding="utf-8")
        self.paths.ssh_key.with_suffix(".pub").write_text(
            "ssh-ed25519 " + "A" * 68 + " redemoinho-lab\n", encoding="utf-8")
        self.ports = {"vps": 40001, "nas": 40002, "desktop": 40003}
        lab_instance.ensure(self.topology, self.paths, self.ports)

    def load(self, path):
        return lab_reuse.yaml_min().loads(path.read_text(encoding="utf-8"))

    def openssl(self, *args):
        return subprocess.run(["openssl", *args], capture_output=True, text=True)


@unittest.skipUnless(shutil.which("openssl"), "sem openssl")
class PkiTest(EdgeBase):
    def test_ca_and_server_cert_chain_and_names(self):
        lab_pki.verify_server_cert(self.paths)
        ca = self.openssl("x509", "-in", str(lab_pki.ca_cert(self.paths)), "-noout", "-text").stdout
        self.assertIn("CA:TRUE", ca)
        self.assertIn("Permitted:", ca)
        self.assertIn("DNS:lab.test", ca)
        cert = self.openssl("x509", "-in", str(lab_pki.server_cert(self.paths)), "-noout",
                            "-ext", "subjectAltName,extendedKeyUsage").stdout
        self.assertIn("DNS:lab.test", cert)
        self.assertIn("DNS:*.lab.test", cert)
        self.assertIn("TLS Web Server Authentication", cert)

    def test_keys_are_private_and_born_once(self):
        for path in (lab_pki.ca_key(self.paths), lab_pki.server_key(self.paths),
                     lab_pki.password_file(self.paths, "admin")):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600, path)
        before = lab_pki.server_cert(self.paths).read_bytes()
        self.assertEqual(lab_pki.ensure(self.topology, self.paths, "0123456789ab"), [])
        self.assertEqual(lab_pki.server_cert(self.paths).read_bytes(), before)

    def test_users_digest_is_authelia_pbkdf2(self):
        digest = lab_pki.pbkdf2_digest("segredo-de-teste", salt=b"\x00" * 16, iterations=1000)
        self.assertTrue(digest.startswith("$pbkdf2-sha512$1000$"))
        self.assertNotIn("+", digest.split("$")[3] + digest.split("$")[4])
        text = (lab_pki.users_dir(self.paths) / "users.yml").read_text(encoding="utf-8")
        for user in ("admin", lab_pki.GUEST_USER):
            self.assertIn(f"  {user}:", text)
            self.assertNotIn(lab_pki.password_file(self.paths, user).read_text().strip(), text)
        self.assertIn('["vpn", "admins"]', text)
        self.assertIn('["vpn", "guest"]', text)


@unittest.skipUnless(shutil.which("openssl"), "sem openssl")
class VaultTest(EdgeBase):
    def test_vault_carries_the_edge_keys_by_json_file(self):
        calls = lab_fakes.read_log(self.env, "sops")
        self.assertEqual(len(calls), 1)
        argv = calls[0]
        self.assertEqual(argv[argv.index("--input-type") + 1], "json")
        vault = (self.paths.instance / lab_instance.VAULT).read_text(encoding="utf-8")
        for key in lab_instance.VAULT_KEYS:
            self.assertIn(f"{key}: ENC[fake]", vault)
        self.assertFalse((self.paths.tmp / "vault.plain.json").exists())
        pem = lab_pki.server_key(self.paths).read_text(encoding="utf-8")
        self.assertFalse(any(line in vault for line in pem.splitlines() if len(line) > 20))

    def test_new_certificate_reencrypts_once(self):
        lab_pki.server_cert(self.paths).unlink()
        lab_instance.ensure(self.topology, self.paths, self.ports)
        lab_instance.ensure(self.topology, self.paths, self.ports)
        self.assertEqual(len(lab_fakes.read_log(self.env, "sops")), 2)


@unittest.skipUnless(shutil.which("openssl"), "sem openssl")
class EdgeInstanceTest(EdgeBase):
    def vps_vars(self):
        return self.load(self.paths.instance / "ansible/inventory/host_vars/vps/vars.yml")

    def test_vps_has_the_real_feature_order(self):
        features = self.load(self.paths.instance /
                             "ansible/inventory/host_vars/vps/features.yml")["redemoinho_features"]
        self.assertEqual(features, ["bootstrap", "border_server_sync", "base", "secrets", "border_server_host",
                                    "firewall", "stacks", "tailnet", "ssh_lock"])

    def test_edge_vars_swap_tls_and_never_cloudflare(self):
        data = self.vps_vars()
        self.assertEqual(data["border_server_host_caddy_tls"], "static")
        self.assertEqual(data["ssh_lock_controller_probe"], "connection")
        self.assertEqual(data["stacks_selected"], ["redis", "authelia", "caddy", "headscale"])
        self.assertTrue(data["stacks_compose_overrides"][0].endswith(
            "services/border-server/edge/compose.trust-host.yaml"))
        dests = {item["key"]: item["dest"] for item in data["secrets_files"]}
        self.assertEqual(dests["lab_tls_key"], "/srv/vpn/caddy/tls/server.key")
        self.assertEqual(dests["authelia_users_yml"], "/srv/vpn/authelia/users.yml")
        text = json.dumps(data).lower()
        self.assertNotIn("cloudflare", text)
        self.assertEqual(data["stacks_render_environment"]["VPS_PUBLIC_IP"], "{{ vps_public_ip }}")

    def test_values_follow_the_recorded_tailnet(self):
        values = self.load(self.paths.instance / "redemoinho.yaml")["values"]
        self.assertEqual(values["BORDER_SERVER_TAILNET_IP"], "127.0.0.1")
        self.assertEqual(values["VPS_PUBLIC_IP"], lab_topology.EDGE_PUBLIC_IP)
        self.assertEqual(values["BORDER_SERVER_GUEST_USERS"], [lab_pki.GUEST_USER])
        state = lab_state.read_state(self.paths)
        state["tailnet"] = {"vps": "100.64.0.1", "nas": "100.64.0.3", "desktop": "100.64.0.4"}
        lab_state.write_state(self.paths, state)
        lab_instance.ensure(self.topology, self.paths, self.ports, {"vps": "100.64.0.1"})
        values = self.load(self.paths.instance / "redemoinho.yaml")["values"]
        self.assertEqual((values["BORDER_SERVER_TAILNET_IP"], values["TAILNET_IP_NAS"],
                          values["TAILNET_IP_PC"]), ("100.64.0.1", "100.64.0.3", "100.64.0.4"))
        conn = self.load(self.paths.instance / "ansible/inventory/host_vars/vps/connection.yml")
        self.assertEqual((conn["ansible_host"], conn["ansible_port"]), ("100.64.0.1", 22))
        self.assertIn(f"--socket={self.paths.run / 'tailscaled.sock'}",
                      conn["ansible_ssh_common_args"])
        self.assertIn("nc %h %p", conn["ansible_ssh_common_args"])
        nas = self.load(self.paths.instance / "ansible/inventory/host_vars/nas/connection.yml")
        self.assertEqual(nas["ansible_port"], 40002)
        # VPS known but reached by management: the relay goes to the management port.
        state = lab_state.read_state(self.paths)
        state["nodes"] = {"vps": {"port": 40001}}
        lab_state.write_state(self.paths, state)
        lab_instance.ensure(self.topology, self.paths, self.ports, {})
        conn = self.load(self.paths.instance / "ansible/inventory/host_vars/vps/connection.yml")
        self.assertEqual(conn["ansible_host"], "127.0.0.1")
        self.assertTrue(conn["ansible_ssh_common_args"].endswith(' relay 40001"'))


class QemuEdgeTest(unittest.TestCase):
    def setUp(self):
        images = lab_topology.parse_pins(lab_fakes.pins_text())
        self.topology = lab_topology.parse_topology(REAL_TOPOLOGY, images)

    def test_vps_forwards_443_and_every_node_gets_the_relay(self):
        vps = lab_qemu.inet_netdev(self.topology.node("vps"), 40001, 41000, "/usr/bin/python3")
        self.assertIn("hostfwd=tcp:127.0.0.1:41000-:443", vps)
        self.assertIn(f"guestfwd=tcp:{lab_topology.EDGE_PUBLIC_IP}:443-cmd:/usr/bin/python3 -I ",
                      vps)
        self.assertTrue(vps.endswith(" relay 41000"))
        nas = lab_qemu.inet_netdev(self.topology.node("nas"), 40002, 41000, "/usr/bin/python3")
        self.assertNotIn(":443,", nas.replace("-:443", "X"))
        self.assertNotIn("-:443", nas)
        self.assertIn("guestfwd=", nas)
        self.assertNotIn("guestfwd", lab_qemu.inet_netdev(self.topology.node("nas"), 40002, None))
        for netdev in (vps, nas):
            self.assertNotIn("0.0.0.0", netdev)
        with self.assertRaises(lab_qemu.QemuError):
            lab_qemu.inet_netdev(self.topology.node("vps"), 40001, 40001)


class ControllerTest(unittest.TestCase):
    def test_cli_always_uses_the_lab_socket(self):
        paths = lab_state.Paths(Path("/x/redemoinho-lab"))
        argv = lab_controller.cli(paths, "status", "--json")
        self.assertEqual(argv[1], "--socket=/x/redemoinho-lab/run/tailscaled.sock")
        self.assertTrue(lab_controller.proxy_command(paths).endswith(
            "--socket=/x/redemoinho-lab/run/tailscaled.sock nc %h %p"))


class ViaTailnetTest(EdgeBase):
    def via(self, answers, locked=False):
        state = lab_state.read_state(self.paths)
        state["tailnet"] = {"vps": "100.64.0.2", "nas": "100.64.0.3"}
        state["ssh_lock"] = locked
        lab_state.write_state(self.paths, state)
        with mock.patch.object(lab_controller, "running", return_value={"tailscaled": 1}), \
                mock.patch.object(lab_controller, "reachable",
                                  side_effect=lambda paths, ip: answers[ip]), \
                mock.patch.object(lab_controller.time, "sleep"):
            return lab_controller.via_tailnet(self.topology, self.paths, locked_wait=0)

    def test_silent_node_falls_back_to_management(self):
        self.assertEqual(self.via({"100.64.0.2": True, "100.64.0.3": False}), {"vps": "100.64.0.2"})

    def test_locked_vps_never_falls_back(self):
        self.assertEqual(self.via({"100.64.0.2": False, "100.64.0.3": True}, locked=True),
                         {"vps": "100.64.0.2", "nas": "100.64.0.3"})


class Echo(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen()
        self.port = self.sock.getsockname()[1]

    def run(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            data = conn.recv(1024)
            conn.sendall(b"eco:" + data)
            conn.close()


class RelayTest(unittest.TestCase):
    def setUp(self):
        self.echo = Echo()
        self.echo.start()
        self.addCleanup(self.echo.sock.close)

    def test_proxy_routes_only_the_edge(self):
        routes = lab_relay.proxy_routes("lab.test", "10.0.2.100", 41000)
        self.assertEqual(set(routes), {"vpn.lab.test:443", "auth.lab.test:443", "10.0.2.100:443"})
        self.assertEqual(lab_relay.parse_connect(b"CONNECT vpn.lab.test:443 HTTP/1.1\r\n\r\n"),
                         "vpn.lab.test:443")
        self.assertIsNone(lab_relay.parse_connect(b"GET http://x/ HTTP/1.1\r\n\r\n"))

    def test_proxy_pipes_allowed_and_refuses_the_rest(self):
        routes = {"vpn.lab.test:443": self.echo.port}
        handler = type("H", (lab_relay.ProxyHandler,), {"routes": routes, "log_path": None})
        server = lab_relay.ProxyServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]
        with socket.create_connection(("127.0.0.1", port), timeout=5) as conn:
            conn.sendall(b"CONNECT vpn.lab.test:443 HTTP/1.1\r\nHost: x\r\n\r\n")
            self.assertTrue(conn.recv(64).startswith(b"HTTP/1.1 200"))
            conn.sendall(b"ola")
            self.assertEqual(conn.recv(64), b"eco:ola")
        with socket.create_connection(("127.0.0.1", port), timeout=5) as conn:
            conn.sendall(b"CONNECT example.com:443 HTTP/1.1\r\n\r\n")
            self.assertTrue(conn.recv(64).startswith(b"HTTP/1.1 403"))

    def test_relay_pipes_stdio_to_the_edge_port(self):
        proc = subprocess.run([sys.executable, "-I", str(ENTRY), "relay", str(self.echo.port)],
                              input=b"ping", capture_output=True, timeout=20)
        self.assertEqual(proc.stdout, b"eco:ping")


@unittest.skipUnless(shutil.which("openssl"), "sem openssl")
class PrepareScriptTest(EdgeBase):
    def test_script_trusts_the_ca_and_maps_the_edge_names(self):
        script = lab_edge.prepare_script(self.topology, self.paths, "desktop")
        self.assertIn(lab_pki.ca_cert(self.paths).read_text().strip(), script)
        self.assertIn(f"{lab_topology.EDGE_PUBLIC_IP} vpn.lab.test auth.lab.test", script)
        self.assertIn("update-ca-trust", script)
        self.assertIn("update-ca-certificates", script)
        self.assertNotIn("BEGIN PRIVATE KEY", script)
        self.assertNotIn("pkgs.tailscale.com", script)
        self.assertIn("pkgs.tailscale.com", lab_edge.prepare_script(self.topology, self.paths, "nas"))
        self.assertIn("/etc/cloud/templates/hosts.*.tmpl", script)
        self.assertIn("try-restart tailscaled", script)
        self.assertNotIn("enable --now tailscaled",
                         lab_edge.prepare_script(self.topology, self.paths, "vps"))
        vps = lab_edge.prepare_script(self.topology, self.paths, "vps")
        self.assertIn(lab_edge.LAB_FIREWALL, vps)
        self.assertNotIn("limit rate over 30/minute", vps)
        self.assertIn("udp dport 3478", vps)


if __name__ == "__main__":
    unittest.main()
