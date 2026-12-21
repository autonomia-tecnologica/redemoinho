"""`redemoinho lab` end to end with fake binaries: plan, up, status, down, destroy, ssh, logs.

The lifecycle runs in-process against a topology whose pins match the fake image, with the fakes
first on PATH and HOME/XDG_DATA_HOME inside a temporary directory (never the real ones). Where the
system forbids `socket(AF_UNIX)` (a seccomp sandbox), the hub is replaced by a sleeper process and
`down` exercises the signal fallback instead of QMP; elsewhere the real hub and QMP run.
"""
import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lab_fakes
import lab_commands
import lab_ssh
import lab_qemu
import lab_state
import lab_topology

UNIX = lab_state.unix_sockets_allowed()
REAL_TOPOLOGY = json.loads(lab_topology.TOPOLOGY_FILE.read_text(encoding="utf-8"))


def sleeper_hub(paths, topology, timeout=10.0):
    """Stand-in hub for sandboxes without AF_UNIX: a process naming the state directory."""
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)",
                             str(paths.hub_sock)], start_new_session=True,
                            stdin=subprocess.DEVNULL)
    lab_commands.DETACHED.append(proc)
    paths.hub_pid.write_text(f"{proc.pid}\n", encoding="ascii")
    return proc.pid


class LabBase(unittest.TestCase):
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
        if not UNIX:
            for target, value in (("lab_state.unix_sockets_allowed", lambda: True),
                                  ("lab_commands.start_hub", sleeper_hub)):
                p = mock.patch(target, value)
                p.start()
                self.addCleanup(p.stop)
        self.addCleanup(self.kill_leftovers)

    def kill_leftovers(self):
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                lab_commands.down(self.topology, self.paths, timeout=0, force=True)
            except lab_commands.LabError:
                pass
        while lab_commands.DETACHED:
            proc = lab_commands.DETACHED.pop()
            if proc.poll() is None:
                proc.kill()
            proc.wait(5)

    def run_cmd(self, func, *args, **kwargs):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = func(self.topology, self.paths, *args, **kwargs)
        return code, out.getvalue()


class PlanTest(LabBase):
    def test_plan_writes_nothing_and_lists_everything(self):
        code, out = self.run_cmd(lab_commands.plan, None, "auto")
        self.assertEqual(code, 0)
        self.assertFalse((self.tmp / "data").exists())
        self.assertFalse((self.tmp / "home").exists())
        for text in ("vps", "nas", "desktop", "7 GB", "80 GB", "example.invalid",
                     "127.0.0.1", "hub.sock", "enp3s0", "CIDATA"):
            self.assertIn(text, out)
        self.assertEqual(lab_fakes.read_log(self.env, "curl"), [])

    def test_state_follows_xdg_data_home(self):
        self.assertEqual(self.paths.root, self.tmp / "data" / "redemoinho-lab")
        with self.assertRaises(lab_state.StateError):
            lab_state.Paths.from_env({"XDG_DATA_HOME": "relative/dir", "HOME": "/x"})


class LifecycleTest(LabBase):
    def up(self, only=("nas", "desktop")):
        return self.run_cmd(lab_commands.up, list(only) if only else None, "tcg")

    def test_up_status_down_up_destroy(self):
        code, out = self.up(None)
        self.assertEqual(code, 0, out)
        root = self.paths.root
        for directory in (root, self.paths.run, self.paths.ssh, self.paths.images,
                          self.paths.node_dir("nas"), self.paths.seed_dir("nas")):
            self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700, directory)
        for name in ("vps", "nas", "desktop"):
            self.assertTrue(self.paths.disk(name).is_file())
            self.assertEqual(sorted(p.name for p in self.paths.seed_dir(name).iterdir()),
                             ["meta-data", "network-config", "user-data"])
            self.assertTrue(self.paths.seed_iso(name).is_file())
        self.assertEqual(len(lab_fakes.read_log(self.env, "curl")), 2)

        qemu_calls = lab_fakes.read_log(self.env, "qemu")
        self.assertEqual(len(qemu_calls), 3)
        joined = [" ".join(argv) for argv in qemu_calls]
        nas = next(line for line in joined if "redemoinho-lab-nas" in line)
        self.assertIn("mac=52:54:00:4c:01:02", nas)
        self.assertIn(f"addr.path={self.paths.hub_sock}", nas)
        vps = next(line for line in joined if "redemoinho-lab-vps" in line)
        self.assertNotIn("netdev=lan", vps)
        for line in joined:
            self.assertRegex(line, r"hostfwd=tcp:127\.0\.0\.1:\d+-:22")
            self.assertNotIn("0.0.0.0", line)
            self.assertNotIn("virtfs", line)
            self.assertIn("-accel tcg", line)

        with self.assertRaises(lab_commands.LabError):
            self.up()

        data = lab_commands.status_data(self.topology, self.paths)
        self.assertTrue(data["hub"]["running"])
        for node in data["nodes"]:
            self.assertTrue(node["running"], node)
            self.assertRegex(node["management"], r"^127\.0\.0\.1:\d+$")
        self.assertEqual(data["nodes"][1]["lan_ifname"], "enp3s0")
        code, out = self.run_cmd(lab_commands.status)
        self.assertIn("no ar", out)

        code, out = self.run_cmd(lab_commands.down, timeout=5)
        self.assertEqual(code, 0, out)
        self.assertEqual(lab_state.running(self.paths, self.topology.names()), {})
        if UNIX:
            self.assertIn("desligou (ACPI)", out)
        code, out = self.run_cmd(lab_commands.down)
        self.assertIn("já está desligado", out)
        for name in ("vps", "nas", "desktop"):
            self.assertTrue(self.paths.disk(name).is_file(), "down preserva os discos")

        code, out = self.up(None)
        self.assertEqual(code, 0, out)
        self.assertIn("preservado", out)
        self.assertIn("já baixada", out)
        self.assertEqual(len(lab_fakes.read_log(self.env, "curl")), 2)

        code, out = self.run_cmd(lab_commands.destroy, True, False)
        self.assertEqual(code, 0, out)
        self.assertFalse(root.exists())
        self.assertEqual(lab_state.running(self.paths, self.topology.names()), {})

    def test_only_selected_nodes_start(self):
        code, out = self.up(("nas",))
        self.assertEqual(code, 0, out)
        alive = lab_state.running(self.paths, self.topology.names())
        self.assertEqual(sorted(alive), ["hub", "nas"])
        self.assertFalse(self.paths.disk("vps").exists())

    def test_destroy_keep_images_and_confirmation(self):
        self.up(("nas",))
        with mock.patch("sys.stdin", io.StringIO("")):
            with self.assertRaises(lab_commands.LabError):
                self.run_cmd(lab_commands.destroy, False, False)
        self.assertTrue(self.paths.root.exists())
        self.run_cmd(lab_commands.destroy, True, True)
        self.assertTrue((self.paths.images / "debian-test.qcow2").is_file())
        self.assertFalse(self.paths.node_dir("nas").exists())
        self.assertFalse(self.paths.ssh.exists())
        self.assertTrue(self.paths.marker.is_file())

    def test_destroy_refuses_foreign_directory(self):
        self.paths.root.mkdir(parents=True)
        (self.paths.root / "data.txt").write_text("not the lab")
        with self.assertRaises(lab_state.StateError):
            self.run_cmd(lab_commands.destroy, True, False)
        with self.assertRaises(lab_state.StateError):
            self.up(("nas",))
        self.assertTrue((self.paths.root / "data.txt").exists())

    def test_wrong_checksum_removes_image_and_starts_nothing(self):
        os.environ["FAKE_IMAGE"] = "tampered\n"
        with self.assertRaises(Exception) as ctx:
            self.up(("nas",))
        self.assertIn("checksum", str(ctx.exception))
        self.assertFalse((self.paths.images / "debian-test.qcow2").exists())
        self.assertEqual(lab_fakes.read_log(self.env, "qemu"), [])
        self.assertEqual(lab_state.running(self.paths, self.topology.names()), {})

    def test_failed_qemu_leaves_nothing_running(self):
        os.environ["FAKE_QEMU_FAIL"] = "1"
        with self.assertRaises(lab_qemu.QemuError):
            self.up(("nas",))
        self.assertEqual(lab_state.running(self.paths, self.topology.names()), {})

    def test_missing_tool_is_reported(self):
        os.environ["PATH"] = str(self.tmp / "empty")
        with self.assertRaises(lab_commands.LabError) as ctx:
            self.up(("nas",))
        self.assertIn("qemu-system-x86_64", str(ctx.exception))
        self.assertFalse(self.paths.root.exists())

    def test_logs_and_ssh_argv(self):
        self.up(("nas",))
        self.paths.serial_log("nas").write_text("linha 1\nlinha 2\n")
        code, out = self.run_cmd(lab_commands.logs, "nas", 1)
        self.assertEqual(out.strip(), "linha 2")
        argv = lab_commands.ssh_argv(self.paths, 2222, "admin", ["uptime"])
        self.assertEqual(argv[:3], ["ssh", "-F", "/dev/null"])
        self.assertIn("admin@127.0.0.1", argv)
        self.assertIn(f"UserKnownHostsFile={self.paths.known_hosts}", argv)
        self.assertIn("IdentitiesOnly=yes", argv)
        self.assertEqual(argv[-1], "uptime")
        with self.assertRaises(lab_ssh.SshError):
            lab_commands.ssh(self.topology, self.paths, "vps", [])
        # By tailnet: the controller's `tailscale nc` (lab socket only) and port 22 of the node.
        argv = lab_commands.ssh_argv(self.paths, 2222, "admin", ["uptime"], "100.64.0.7")
        self.assertIn("admin@100.64.0.7", argv)
        proxy = next(a for a in argv if a.startswith("ProxyCommand="))
        self.assertIn(f"--socket={self.paths.run / 'tailscaled.sock'}", proxy)
        self.assertTrue(proxy.endswith(" nc %h %p"))
        self.assertEqual(argv[argv.index("-p") + 1], "22")


class ReuseTest(unittest.TestCase):
    def test_qmp_comes_from_redemoinho_vm(self):
        lib = lab_qemu.vm_lib()
        self.assertTrue(str(lab_qemu.vm_lib.__module__).startswith("lab_reuse"))
        self.assertEqual(Path(lib.__file__).name, "redemoinho_vm_lib.py")
        self.assertIn("system_powerdown", lib.QMP_COMMANDS)

    def test_checksum_comes_from_emulation_lib(self):
        import lab_images
        with tempfile.TemporaryDirectory() as tmp:
            image = lab_topology.Image("x", "x.qcow2", "https://example.invalid/x.qcow2",
                                       lab_fakes.IMAGE_SHA)
            Path(tmp, "x.qcow2").write_bytes(lab_fakes.IMAGE_BYTES)
            with mock.patch.object(lab_images.emulation_lib(), "verify",
                                   wraps=lab_images.emulation_lib().verify) as spy:
                ok, message = lab_images.verify(Path(tmp), image)
            self.assertTrue(ok, message)
            spy.assert_called_once()

    def test_accel(self):
        missing = Path("/nonexistent/kvm")
        self.assertEqual(lab_qemu.pick_accel("auto", missing), "tcg")
        with self.assertRaises(lab_qemu.QemuError):
            lab_qemu.pick_accel("kvm", missing)
        with self.assertRaises(lab_qemu.QemuError):
            lab_qemu.pick_accel("hvf", missing)


class EntryTest(unittest.TestCase):
    """The executable that `commands.json` points at."""

    def run_entry(self, *args):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, XDG_DATA_HOME=str(Path(tmp) / "data"), HOME=str(Path(tmp) / "h"))
            result = subprocess.run([str(lab_fakes.ENTRY), *args], capture_output=True, text=True,
                                    env=env, cwd=tmp, timeout=60)
            self.assertFalse((Path(tmp) / "data").exists(), "plan/status/down não escrevem")
            return result

    def test_executable(self):
        self.assertTrue(os.access(lab_fakes.ENTRY, os.X_OK))

    def test_plan_status_down_destroy_on_empty_state(self):
        self.assertEqual(self.run_entry("plan").returncode, 0)
        status = self.run_entry("status", "--json")
        self.assertEqual(json.loads(status.stdout)["exists"], False)
        self.assertIn("já está desligado", self.run_entry("down").stdout)
        self.assertIn("nada a apagar", self.run_entry("destroy").stdout)

    def test_unknown_node_is_an_error(self):
        result = self.run_entry("plan", "--only", "router")
        self.assertEqual(result.returncode, 1)
        self.assertIn("nó desconhecido", result.stderr)


if __name__ == "__main__":
    unittest.main()
