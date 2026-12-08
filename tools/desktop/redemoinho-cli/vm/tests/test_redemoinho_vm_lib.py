"""Testes sem root do redemoinho_vm_lib.py: API do Surfshark (fixture), linha do QEMU e QMP (servidor falso)."""
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import redemoinho_vm_lib as lib  # noqa: E402

FIX = HERE / "fixtures"


class SurfsharkPick(unittest.TestCase):
    def setUp(self):
        self.clusters = json.loads((FIX / "surfshark-clusters-sample.json").read_text())

    def test_escolhe_generico_do_pais_pedido(self):
        endpoint, pub = lib.pick_server(self.clusters, "br")
        self.assertTrue(endpoint.endswith(":51820"))
        br = [c for c in self.clusters if c["countryCode"] == "BR" and c["type"] == "generic"]
        self.assertEqual(endpoint, f"{br[0]['connectionName']}:51820")
        self.assertEqual(pub, br[0]["pubKey"])

    def test_ignora_servidor_static(self):
        endpoint, _ = lib.pick_server(self.clusters, "BR")
        self.assertNotIn("x-static", endpoint)

    def test_pais_sem_servidor_recusa(self):
        with self.assertRaises(lib.LibError):
            lib.pick_server(self.clusters, "zz")

    def test_pais_com_lixo_recusa(self):
        with self.assertRaises(lib.LibError):
            lib.pick_server(self.clusters, "br; rm -rf")

    def test_chave_malformada_nao_entra(self):
        bad = [{"connectionName": "a.prod.surfshark.com", "countryCode": "BR",
                "type": "generic", "load": 1, "pubKey": "curta"}]
        with self.assertRaises(lib.LibError):
            lib.pick_server(bad, "BR")


class QemuArgs(unittest.TestCase):
    ISO = "/home/u/isos/qualquer.iso"
    SOCK = "/run/user/1000/redemoinho-vm/spice.sock"

    def setUp(self):
        self.args = lib.qemu_args(self.ISO, self.SOCK)

    def test_nome_da_vm(self):
        self.assertEqual(self.args[self.args.index("-name") + 1], "redemoinho-vm")

    def test_kvm_e_sem_disco(self):
        self.assertIn("-enable-kvm", self.args)
        self.assertFalse(any(a in ("-hda", "-hdb", "-snapshot") for a in self.args))
        drives = [a for a in self.args if a.startswith("file=")]
        self.assertEqual(drives, [f"file={self.ISO},media=cdrom,readonly=on,format=raw"])

    def test_uma_so_placa_user_sem_redirecionamento(self):
        netdevs = [a for a in self.args if a.startswith("user,") or a.startswith("tap") or a.startswith("bridge")]
        self.assertEqual(netdevs, ["user,id=vpnnet"])
        self.assertFalse(any("hostfwd" in a for a in self.args))

    def test_spice_em_socket_unix_com_gl_na_janela(self):
        self.assertIn(f"unix=on,addr={self.SOCK},disable-ticketing=on,gl=on", self.args)

    def test_gpu_virtio_gl_na_janela(self):
        self.assertIn("virtio-vga-gl", self.args)
        self.assertNotIn("virtio-vga", self.args)

    def test_qemu_guest_agent_no_mesmo_runtime(self):
        qga = "/run/user/1000/redemoinho-vm/qga.sock"
        self.assertIn(f"socket,id=qga,path={qga},server=on,wait=off", self.args)
        self.assertIn("virtserialport,chardev=qga,name=org.qemu.guest_agent.0", self.args)
        self.assertIn("spicevmc,id=vdagent,name=vdagent", self.args)

    def test_controlador_e_tablet(self):
        self.assertIn("qemu-xhci,id=xhci", self.args)
        self.assertIn("usb-tablet,bus=xhci.0", self.args)

    def test_recusa_caminho_relativo_e_faixa(self):
        with self.assertRaises(lib.LibError):
            lib.qemu_args("relativo.iso", "/s.sock")
        with self.assertRaises(lib.LibError):
            lib.qemu_args("/a.iso", "/s.sock", mem=10**9)

    def test_recusa_virgula_no_caminho(self):
        with self.assertRaises(lib.LibError):
            lib.qemu_args("/home/u/a,if=virtio.iso", self.SOCK)
        with self.assertRaises(lib.LibError):
            lib.qemu_args(self.ISO, "/run/user/1000/a,b.sock")

    def test_headless_sem_display_local_mantem_spice(self):
        args = lib.qemu_args(self.ISO, self.SOCK, headless=True)
        self.assertEqual(args[args.index("-display") + 1], "none")
        self.assertIn(f"unix=on,addr={self.SOCK},disable-ticketing=on", args)
        self.assertIn("virtio-vga", args)
        self.assertNotIn("virtio-vga-gl", args)
        self.assertFalse(any("gl=on" in a for a in args))
        self.assertFalse(any(a in ("-vnc", "-daemonize") for a in args))

    def test_sem_headless_tem_display_padrao(self):
        self.assertNotIn("-display", self.args)


class QemuDisco(unittest.TestCase):
    ISO = "/home/u/isos/eos.iso"
    DISK = "/home/u/.local/share/redemoinho-vm/eos.qcow2"
    SOCK = "/run/user/1000/redemoinho-vm/spice.sock"

    def drives(self, args):
        return [args[i + 1] for i, a in enumerate(args) if a == "-drive"]

    def boot(self, args):
        return args[args.index("-boot") + 1]

    def test_so_disco_boot_pelo_disco_sem_cdrom(self):
        args = lib.qemu_args(None, self.SOCK, disk=self.DISK)
        self.assertEqual(self.drives(args), [f"file={self.DISK},if=virtio,format=qcow2"])
        self.assertEqual(self.boot(args), "order=c")

    def test_iso_e_disco_boot_pelo_cd_primeiro(self):
        args = lib.qemu_args(self.ISO, self.SOCK, disk=self.DISK)
        self.assertEqual(self.drives(args), [
            f"file={self.ISO},media=cdrom,readonly=on,format=raw",
            f"file={self.DISK},if=virtio,format=qcow2",
        ])
        self.assertEqual(self.boot(args), "order=dc")

    def test_so_iso_boot_pelo_cd_sem_disco(self):
        args = lib.qemu_args(self.ISO, self.SOCK)
        self.assertEqual(self.boot(args), "order=d")
        self.assertFalse(any("virtio,format=qcow2" in d for d in self.drives(args)))

    def test_disco_sem_iso_e_sem_disco_recusa(self):
        with self.assertRaises(lib.LibError):
            lib.qemu_args(None, self.SOCK)

    def test_controlador_e_tablet_com_disco(self):
        args = lib.qemu_args(None, self.SOCK, disk=self.DISK)
        self.assertIn("qemu-xhci,id=xhci", args)
        self.assertIn("usb-tablet,bus=xhci.0", args)
        self.assertIn("-no-reboot", args)
        self.assertFalse(any(a in ("-hda", "-hdb", "-snapshot") for a in args))

    def test_recusa_virgula_e_relativo_no_disco(self):
        with self.assertRaises(lib.LibError):
            lib.qemu_args(None, self.SOCK, disk="/home/u/a,if=ide.qcow2")
        with self.assertRaises(lib.LibError):
            lib.qemu_args(None, self.SOCK, disk="relativo.qcow2")

    def test_cli_qemu_args_separa_por_nul(self):
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        out = subprocess.run(
            [sys.executable, "-I", lib_path, "qemu-args", "--sock", self.SOCK, "--disk", self.DISK],
            capture_output=True, check=True).stdout.decode()
        argv = out.split("\0")
        self.assertEqual(argv[-1], "")
        self.assertIn(f"file={self.DISK},if=virtio,format=qcow2", argv)
        self.assertEqual(argv[argv.index("-boot") + 1], "order=c")


class QemuShared(unittest.TestCase):
    ISO = "/home/u/isos/eos.iso"
    DISK = "/home/u/.local/share/redemoinho-vm/eos.qcow2"
    SOCK = "/run/user/1000/redemoinho-vm/spice.sock"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.shared = str(Path(self.tmp.name) / "shared")
        Path(self.shared).mkdir()

    def virtfs(self, args):
        return args[args.index("-virtfs") + 1]

    def test_virtfs_com_tag_e_caminho(self):
        args = lib.qemu_args(self.ISO, self.SOCK, disk=self.DISK, shared=self.shared)
        self.assertEqual(self.virtfs(args),
                         f"local,path={self.shared},mount_tag=hostshare,"
                         "security_model=mapped-xattr")
        # depois dos drives: ISO primeiro, disco, depois a pasta 9p
        self.assertLess(args.index("-drive"), args.index("-virtfs"))

    def test_sem_shared_sem_virtfs(self):
        self.assertNotIn("-virtfs", lib.qemu_args(self.ISO, self.SOCK))

    def test_shared_recusa_caminho_ruim(self):
        file_path = Path(self.tmp.name) / "arquivo"
        file_path.write_text("x", encoding="utf-8")
        relative = "shared"
        cases = (
            file_path,
            Path(self.tmp.name) / "nao-existe",
            Path(self.tmp.name) / ".." / Path(self.tmp.name).name / "shared",
            str(Path(self.tmp.name) / "shared,copia"),
            relative,
            None,
        )
        for bad in cases:
            if bad is None:
                self.assertNotIn("-virtfs", lib.qemu_args(self.ISO, self.SOCK, shared=None))
                continue
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.qemu_args(self.ISO, self.SOCK, shared=str(bad))

    def test_virgula_e_ponto_ponto_recusam_antes_do_disco(self):
        with self.assertRaises(lib.LibError):
            lib.qemu_args(self.ISO, self.SOCK, shared="/tmp/a,b")
        with self.assertRaises(lib.LibError):
            lib.qemu_args(self.ISO, self.SOCK, shared="/tmp/../shared")

    def test_cli_qemu_args_com_shared(self):
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        out = subprocess.run(
            [sys.executable, "-I", lib_path, "qemu-args", "--sock", self.SOCK,
             "--disk", self.DISK, "--shared", self.shared],
            capture_output=True, check=True).stdout.decode()
        argv = out.split("\0")
        self.assertIn(f"local,path={self.shared},mount_tag=hostshare,"
                      "security_model=mapped-xattr", argv)
        self.assertEqual(argv[argv.index("-boot") + 1], "order=c")

    def test_cli_qemu_args_recusa_shared_inexistente(self):
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        proc = subprocess.run(
            [sys.executable, "-I", lib_path, "qemu-args", "--sock", self.SOCK,
             "--disk", self.DISK, "--shared", str(Path(self.tmp.name) / "sumiu")],
            capture_output=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn(b"redemoinho_vm_lib:", proc.stderr)


class QemuMounts(unittest.TestCase):
    ISO = "/home/u/isos/eos.iso"
    SOCK = "/run/user/1000/redemoinho-vm/spice.sock"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a = str(Path(self.tmp.name) / "larp-amd")
        self.b = str(Path(self.tmp.name) / "data")
        Path(self.a).mkdir()
        Path(self.b).mkdir()

    def virtfs(self, args):
        return [args[i + 1] for i, a in enumerate(args) if a == "-virtfs"]

    def test_uma_tag_por_pasta(self):
        args = lib.qemu_args(self.ISO, self.SOCK, mounts=[f"{self.a}:larp-amd",
                                                          f"{self.b}:data:ro"])
        self.assertEqual(self.virtfs(args), [
            f"local,path={self.a},mount_tag=larp-amd,security_model=none",
            f"local,path={self.b},mount_tag=data,security_model=none,readonly=on",
        ])

    def test_tag_padrao_e_depois_da_shared(self):
        shared = str(Path(self.tmp.name) / "shared")
        Path(shared).mkdir()
        args = lib.qemu_args(self.ISO, self.SOCK, shared=shared, mounts=[self.a])
        self.assertEqual(self.virtfs(args), [
            f"local,path={shared},mount_tag=hostshare,security_model=mapped-xattr",
            f"local,path={self.a},mount_tag=larp-amd,security_model=none",
        ])

    def test_sem_mounts_sem_virtfs(self):
        self.assertNotIn("-virtfs", lib.qemu_args(self.ISO, self.SOCK))

    def test_mounts_ruins_recusam(self):
        file_path = Path(self.tmp.name) / "arquivo"
        file_path.write_text("x", encoding="utf-8")
        for bad in (
            "relativo",
            str(Path(self.tmp.name) / "nao-existe"),
            str(Path(self.tmp.name) / ".." / Path(self.tmp.name).name / "data"),
            f"{self.a},copia",
            f"{self.a}:hostshare",
            f"{self.a}:Tag!",
            f"{self.a}:x:rw",
            f"{self.a}:x:ro:extra",
            str(file_path),
        ):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.qemu_args(self.ISO, self.SOCK, mounts=[bad])

    def test_no_stat_pula_o_isdir_do_root(self):
        missing = str(Path(self.tmp.name) / "nao-existe")
        args = lib.qemu_args(self.ISO, self.SOCK, mounts=[f"{missing}:data"], stat=False)
        self.assertIn(f"local,path={missing},mount_tag=data,security_model=none", args)
        with self.assertRaises(lib.LibError):
            lib.qemu_args(self.ISO, self.SOCK, mounts=[f"{missing}:data"])

    def test_cli_qemu_args_com_mount(self):
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        out = subprocess.run(
            [sys.executable, "-I", lib_path, "qemu-args", "--sock", self.SOCK,
             "--disk", "/home/u/disk.qcow2", "--mount", f"{self.a}:larp-amd"],
            capture_output=True, check=True).stdout.decode()
        argv = out.split("\0")
        self.assertIn(f"local,path={self.a},mount_tag=larp-amd,security_model=none", argv)

    def test_cli_no_stat_aceita_pasta_nao_visivel(self):
        missing = str(Path(self.tmp.name) / "nao-existe")
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        out = subprocess.run(
            [sys.executable, "-I", lib_path, "qemu-args", "--sock", self.SOCK,
             "--disk", "/home/u/disk.qcow2", "--mount", f"{missing}:data", "--no-stat"],
            capture_output=True, check=True).stdout.decode()
        argv = out.split("\0")
        self.assertIn(f"local,path={missing},mount_tag=data,security_model=none", argv)


class Nomes(unittest.TestCase):
    def test_nomes_validos(self):
        for n in ("eos", "eos-2", "a", "x" * 32):
            lib.check_name(n)

    def test_nomes_invalidos(self):
        for n in ("", "x" * 33, "EOS", "a b", "../x", "a/b", "a,b", "a.b", "ç", None):
            with self.assertRaises(lib.LibError, msg=repr(n)):
                lib.check_name(n)


class Base(unittest.TestCase):
    def test_ida_e_volta(self):
        self.assertEqual(lib.base_dir(lib.base_json("/CAMINHO/DO/DISCO-DE-MIDIA/VMs")), "/CAMINHO/DO/DISCO-DE-MIDIA/VMs")

    def test_recusa_relativo_virgula_e_lixo(self):
        for bad in ("VMs", "/a,b"):
            with self.assertRaises(lib.LibError, msg=bad):
                lib.base_json(bad)
        with self.assertRaises(lib.LibError):
            lib.base_dir("nao e json")
        with self.assertRaises(lib.LibError):
            lib.base_dir(json.dumps({"base": "relativo"}))


class Hardware(unittest.TestCase):
    def test_ram_em_g_e_m(self):
        self.assertEqual(lib.parse_ram("8G"), 8192)
        self.assertEqual(lib.parse_ram("1G"), 1024)
        self.assertEqual(lib.parse_ram("32G"), 32768)
        self.assertEqual(lib.parse_ram("1024M"), 1024)
        self.assertEqual(lib.parse_ram("6144M"), 6144)
        self.assertEqual(lib.parse_ram("32768M"), 32768)

    def test_ram_fora_da_faixa_recusa(self):
        for bad in ("0G", "33G", "1023M", "32769M", "64G", "512M"):
            with self.assertRaises(lib.LibError, msg=bad):
                lib.parse_ram(bad)

    def test_ram_formato_fechado_recusa(self):
        for bad in ("", "8", "8g", "8GB", "08G", "-8G", "1.5G", "8 G", "G", "8192", "8T", None):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.parse_ram(bad)

    def test_cpus_validas(self):
        self.assertEqual(lib.parse_cpus("1"), 1)
        self.assertEqual(lib.parse_cpus("4"), 4)
        self.assertEqual(lib.parse_cpus("16"), 16)

    def test_cpus_invalidas_recusa(self):
        for bad in ("", "0", "17", "04", "-1", "2.5", "a", "100", None):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.parse_cpus(bad)

    def test_padrao_sem_valor(self):
        self.assertEqual(lib.hw(), (8192, 4))
        self.assertEqual(lib.hw("6G", None), (6144, 4))
        self.assertEqual(lib.hw(None, "8"), (8192, 8))

    def test_check_recusa_bool_e_tipo_errado(self):
        with self.assertRaises(lib.LibError):
            lib.check_mem(True)
        with self.assertRaises(lib.LibError):
            lib.check_cpus("4")
        with self.assertRaises(lib.LibError):
            lib.check_mem(None)

    def test_faixa_do_qemu_chega_a_32g(self):
        sock = "/run/user/1000/redemoinho-vm/spice.sock"
        args = lib.qemu_args("/home/u/a.iso", sock, mem=32768, cpus=16)
        self.assertEqual(args[args.index("-m") + 1], "32768")
        self.assertEqual(args[args.index("-smp") + 1], "16")
        with self.assertRaises(lib.LibError):
            lib.qemu_args("/home/u/a.iso", sock, mem=32769)
        with self.assertRaises(lib.LibError):
            lib.qemu_args("/home/u/a.iso", sock, mem=65536)
        with self.assertRaises(lib.LibError):
            lib.qemu_args("/home/u/a.iso", sock, cpus=17)


class Config(unittest.TestCase):
    DISK = "/home/u/.local/share/redemoinho-vm/eos.qcow2"

    def test_ida_e_volta(self):
        text = lib.config_json("eos", self.DISK, 6144, 2)
        self.assertEqual(lib.config_vm(text), (self.DISK, 6144, 2))
        self.assertEqual(json.loads(text), {"name": "eos", "disk": self.DISK,
                                            "ram_mb": 6144, "cpus": 2})

    def test_padrao_grava_8g_e_4(self):
        text = lib.config_json("eos", self.DISK)
        self.assertEqual(lib.config_vm(text), (self.DISK, 8192, 4))

    def test_vm_json_antigo_usa_padrao(self):
        old = json.dumps({"name": "eos", "disk": self.DISK})
        self.assertEqual(lib.config_vm(old), (self.DISK, 8192, 4))
        only_ram = json.dumps({"name": "eos", "disk": self.DISK, "ram_mb": 4096})
        self.assertEqual(lib.config_vm(only_ram), (self.DISK, 4096, 4))

    def test_nome_invalido_nao_grava(self):
        with self.assertRaises(lib.LibError):
            lib.config_json("../eos", self.DISK)

    def test_hw_fora_da_faixa_nao_grava(self):
        with self.assertRaises(lib.LibError):
            lib.config_json("eos", self.DISK, 512, 4)
        with self.assertRaises(lib.LibError):
            lib.config_json("eos", self.DISK, 8192, 0)

    def test_config_ruim_recusa(self):
        with self.assertRaises(lib.LibError):
            lib.config_vm("nao e json")
        with self.assertRaises(lib.LibError):
            lib.config_vm(json.dumps({"name": "eos", "disk": "relativo.qcow2"}))
        with self.assertRaises(lib.LibError):
            lib.config_vm(json.dumps({"name": "eos"}))
        with self.assertRaises(lib.LibError):
            lib.config_vm(json.dumps(["lista"]))
        with self.assertRaises(lib.LibError):
            lib.config_json("eos", "/home/u/a,b.qcow2")

    def test_ram_ou_cpus_ruins_recusam(self):
        for extra in ({"ram_mb": 99999}, {"ram_mb": "8192"}, {"ram_mb": True},
                      {"cpus": 0}, {"cpus": 17}, {"cpus": "4"}):
            text = json.dumps({"name": "eos", "disk": self.DISK, **extra})
            with self.assertRaises(lib.LibError, msg=repr(extra)):
                lib.config_vm(text)

    def test_cli_hw_e_config_vm(self):
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        out = subprocess.run([sys.executable, "-I", lib_path, "hw", "--ram", "6G", "--cpus", "2"],
                             capture_output=True, check=True).stdout.decode()
        self.assertEqual(out.split(), ["6144", "2"])
        out = subprocess.run([sys.executable, "-I", lib_path, "hw"],
                             capture_output=True, check=True).stdout.decode()
        self.assertEqual(out.split(), ["8192", "4"])
        bad = subprocess.run([sys.executable, "-I", lib_path, "hw", "--ram", "512M"],
                             capture_output=True)
        self.assertEqual(bad.returncode, 1)
        self.assertIn(b"redemoinho_vm_lib:", bad.stderr)
        vm = json.dumps({"name": "eos", "disk": self.DISK, "ram_mb": 4096, "cpus": 3})
        out = subprocess.run([sys.executable, "-I", lib_path, "config-vm"], input=vm.encode(),
                             capture_output=True, check=True).stdout.decode()
        self.assertEqual(out.split(), [self.DISK, "4096", "3"])


class ConfigMounts(unittest.TestCase):
    DISK = "/home/u/.local/share/redemoinho-vm/eos.qcow2"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a = str(Path(self.tmp.name) / "larp-amd")
        self.b = str(Path(self.tmp.name) / "data")
        Path(self.a).mkdir()
        Path(self.b).mkdir()

    def test_ida_e_volta_com_pastas_extras(self):
        text = lib.config_json("eos", self.DISK, mounts=[f"{self.a}:larp-amd",
                                                         f"{self.b}:data:ro"])
        data = json.loads(text)
        self.assertEqual(data["mounts"], [
            {"host": self.a, "tag": "larp-amd", "ro": False},
            {"host": self.b, "tag": "data", "ro": True},
        ])
        self.assertEqual(lib.config_mounts(text), [(self.a, "larp-amd", False),
                                                   (self.b, "data", True)])
        self.assertEqual(lib.config_vm(text), (self.DISK, 8192, 4))

    def test_tag_padrao_e_o_nome_da_pasta(self):
        text = lib.config_json("eos", self.DISK, mounts=[self.a])
        self.assertEqual(lib.config_mounts(text), [(self.a, "larp-amd", False)])

    def test_vm_json_antigo_sem_mounts(self):
        old = json.dumps({"name": "eos", "disk": self.DISK})
        self.assertEqual(lib.config_mounts(old), [])

    def test_mounts_ruins_recusam(self):
        text = json.dumps({"name": "eos", "disk": self.DISK, "mounts": [
            {"host": "relativo", "tag": "x", "ro": False},
        ]})
        with self.assertRaises(lib.LibError):
            lib.config_mounts(text)
        text = json.dumps({"name": "eos", "disk": self.DISK, "mounts": [
            {"host": self.a, "tag": "hostshare", "ro": False},
        ]})
        with self.assertRaises(lib.LibError):
            lib.config_mounts(text)

    def test_tag_repetida_recusa(self):
        with self.assertRaises(lib.LibError):
            lib.config_json("eos", self.DISK, mounts=[f"{self.a}:x", f"{self.b}:x"])

    def test_cli_config_mounts(self):
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        vm = json.dumps({"name": "eos", "disk": self.DISK, "mounts": [
            {"host": self.a, "tag": "larp-amd", "ro": False},
            {"host": self.b, "tag": "data", "ro": True},
        ]})
        out = subprocess.run([sys.executable, "-I", lib_path, "config-mounts"],
                             input=vm.encode(), capture_output=True, check=True).stdout.decode()
        self.assertEqual(out.split(), [f"{self.a}:larp-amd", f"{self.b}:data:ro"])


class Ponteiro(unittest.TestCase):
    def events(self, message):
        return message["arguments"]["events"]

    def test_move_so_eixos_absolutos(self):
        message = lib.pointer_message("move", 0, 0)
        self.assertEqual(message["execute"], "input-send-event")
        self.assertEqual(self.events(message), [
            {"type": "abs", "data": {"axis": "x", "value": 0}},
            {"type": "abs", "data": {"axis": "y", "value": 0}},
        ])

    def test_click_em_tres_mensagens_com_hold(self):
        messages, pauses = lib.pointer_plan("click", 10, 20)
        self.assertEqual(len(messages), 3)
        self.assertEqual(self.events(messages[0]), [
            {"type": "abs", "data": {"axis": "x", "value": 171}},
            {"type": "abs", "data": {"axis": "y", "value": 607}},
        ])
        self.assertEqual(self.events(messages[1]), [
            {"type": "btn", "data": {"down": True, "button": "left"}},
        ])
        self.assertEqual(self.events(messages[2]), [
            {"type": "btn", "data": {"down": False, "button": "left"}},
        ])
        # o up (índice 2) só sai depois do hold; a posição e o down não esperam
        self.assertEqual(pauses, {2: lib.CLICK_HOLD_MS})
        self.assertGreater(lib.CLICK_HOLD_MS, 0)
        last = self.events(lib.pointer_message("move", 1919, 1079))
        self.assertEqual([e["data"]["value"] for e in last], [32767, 32767])

    def test_botao_direito_e_meio(self):
        for button in ("right", "middle"):
            messages, _ = lib.pointer_plan("click", 10, 10, button=button)
            self.assertEqual(self.events(messages[1]), [
                {"type": "btn", "data": {"down": True, "button": button}},
            ])
            self.assertFalse(self.events(messages[2])[0]["data"]["down"])

    def test_conversao_arredonda_e_aceita_texto(self):
        events = self.events(lib.pointer_message("move", 960, 540, "1920x1080"))
        self.assertEqual([e["data"]["value"] for e in events], [16392, 16399])
        events = self.events(lib.pointer_message("move", "640", "360", "1280x720"))
        self.assertEqual([e["data"]["value"] for e in events], [16396, 16406])
        events = self.events(lib.pointer_message("move", 0, 0, "16384x16384"))
        self.assertEqual([e["data"]["value"] for e in events], [0, 0])

    def test_coordenada_fora_ou_ruim_recusa(self):
        for x, y in ((-1, 0), (1920, 0), (0, 1080), (0, -1)):
            with self.assertRaises(lib.LibError, msg=f"{x},{y}"):
                lib.pointer_message("click", x, y)
        for bad in ("abc", "10.5", "", None, True):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.pointer_message("move", bad, 0)

    def test_output_fechado(self):
        for bad in ("1920", "1920x", "x1080", "0x1080", "1920x0", "1920X1080",
                    "1920 x 1080", "16385x1080", "", None):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.pointer_message("move", 0, 0, bad)
        self.assertEqual(lib.parse_output("1280x720"), (1280, 720))
        self.assertEqual(lib.parse_output("16384x16384"), (16384, 16384))

    def test_acao_e_botao_fechados(self):
        with self.assertRaises(lib.LibError):
            lib.pointer_message("tap", 0, 0)
        for bad in ("wheel-up", "", None, "LEFT", "right; quit"):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.pointer_message("click", 0, 0, button=bad)


class Teclado(unittest.TestCase):
    def keys(self, message):
        return [k["data"] for k in message["arguments"]["keys"]]

    def test_teclas_simples_viram_qcode(self):
        cases = {
            "enter": "ret", "return": "ret", "tab": "tab", "esc": "esc",
            "backspace": "backspace", "space": "spc", "up": "up", "down": "down",
            "left": "left", "right": "right", "home": "home", "end": "end",
            "f1": "f1", "f12": "f12", "a": "a", "z": "z", "0": "0", "9": "9",
        }
        for name, qcode in cases.items():
            message = lib.key_message(name)
            self.assertEqual(message["execute"], "send-key")
            self.assertEqual(self.keys(message), [qcode], msg=name)
            self.assertEqual(message["arguments"]["hold-time"], lib.KEY_HOLD_MS)

    def test_modificadores_no_comeco(self):
        self.assertEqual(self.keys(lib.key_message("ctrl+shift+t")), ["ctrl", "shift", "t"])
        self.assertEqual(self.keys(lib.key_message("Ctrl+Alt+Esc")), ["ctrl", "alt", "esc"])
        self.assertEqual(self.keys(lib.key_message("super+return")), ["meta_l", "ret"])

    def test_tecla_fora_da_lista_recusa(self):
        for bad in ("", "ctrl", "ctrl+ctrl+c", "ctrl+", "+c", "a+b", "ctrl+c+d",
                    "f13", "delete", "super", "ç", "enter ", None):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.key_message(bad)

    def test_type_letras_numeros_e_espaco(self):
        messages = lib.type_messages("aZ 09")
        self.assertEqual([self.keys(m) for m in messages],
                         [["a"], ["shift", "z"], ["spc"], ["0"], ["9"]])
        self.assertTrue(all(m["execute"] == "send-key" for m in messages))
        self.assertTrue(all(m["arguments"]["hold-time"] == lib.TYPE_HOLD_MS
                            for m in messages))

    def test_type_pontuacao(self):
        cases = {
            "!": ["shift", "1"], "?": ["shift", "slash"], "@": ["shift", "2"],
            "-": ["minus"], "[": ["bracket_left"], "_": ["shift", "minus"],
            "{": ["shift", "bracket_left"], '"': ["shift", "apostrophe"],
            "\\": ["backslash"], ":": ["shift", "semicolon"],
        }
        for ch, qcodes in cases.items():
            self.assertEqual(self.keys(lib.type_messages(ch)[0]), qcodes, msg=ch)

    def test_type_cobre_todo_o_ascii_imprimivel(self):
        text = "".join(chr(c) for c in range(0x20, 0x7f))
        self.assertEqual(len(lib.type_messages(text)), len(text))

    def test_type_layout_us_continua_o_padrao(self):
        self.assertEqual(lib.type_messages("Oi! /'\"|~^_`"),
                         lib.type_messages("Oi! /'\"|~^_`", "us"))
        self.assertEqual(self.keys(lib.type_messages("/")[0]), ["slash"])
        self.assertEqual(self.keys(lib.type_messages("'")[0]), ["apostrophe"])
        self.assertEqual(self.keys(lib.type_messages("|")[0]), ["shift", "backslash"])
        self.assertEqual(self.keys(lib.type_messages("^")[0]), ["shift", "6"])
        self.assertEqual(self.keys(lib.type_messages("~")[0]), ["shift", "grave_accent"])

    def expected_br(self):
        """Tabela ABNT2 esperada: posição física do qcode, não o nome US da tecla."""
        table = {ch: ((ch,),) for ch in "abcdefghijklmnopqrstuvwxyz0123456789"}
        table.update({ch: (("shift", ch.lower()),) for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"})
        table.update({
            " ": (("spc",),), "-": (("minus",),), "=": (("equal",),),
            ",": (("comma",),), ".": (("dot",),), "/": (("ro",),),
            ";": (("slash",),), "[": (("bracket_right",),), "]": (("backslash",),),
            "\\": (("less",),), "'": (("grave_accent",),),
            '"': (("shift", "grave_accent"),), "_": (("shift", "minus"),),
            "+": (("shift", "equal"),), "!": (("shift", "1"),),
            "@": (("shift", "2"),), "#": (("shift", "3"),), "$": (("shift", "4"),),
            "%": (("shift", "5"),), "&": (("shift", "7"),), "*": (("shift", "8"),),
            "(": (("shift", "9"),), ")": (("shift", "0"),),
            ":": (("shift", "slash"),), "<": (("shift", "comma"),),
            ">": (("shift", "dot"),), "?": (("shift", "ro"),),
            "{": (("shift", "bracket_right"),), "}": (("shift", "backslash"),),
            "|": (("shift", "less"),),
            # tecla morta + espaço que a fecha: duas mensagens.
            "^": (("shift", "apostrophe"), ("spc",)),
            "`": (("shift", "bracket_left"), ("spc",)),
            "~": (("apostrophe",), ("spc",)),
        })
        return table

    def groups(self, messages):
        return tuple(tuple(k["data"] for k in m["arguments"]["keys"]) for m in messages)

    def test_type_layout_br_cobre_todo_ascii_imprimivel(self):
        expected = self.expected_br()
        self.assertEqual(set(expected), {chr(c) for c in range(0x20, 0x7f)})
        for code in range(0x20, 0x7f):
            ch = chr(code)
            self.assertEqual(self.groups(lib.type_messages(ch, "br")), expected[ch],
                             msg=f"0x{code:02x} {ch!r}")

    def test_type_layout_br_pontuacao_do_item(self):
        cases = {
            "/": (("ro",),), "'": (("grave_accent",),),
            '"': (("shift", "grave_accent"),), "|": (("shift", "less"),),
            "~": (("apostrophe",), ("spc",)),
            "^": (("shift", "apostrophe"), ("spc",)),
            "_": (("shift", "minus"),),
        }
        for ch, groups in cases.items():
            self.assertEqual(self.groups(lib.type_messages(ch, "br")), groups, msg=ch)

    def test_type_layout_br_sao_qcodes_fechados(self):
        self.assertIn("ro", lib.QCODES)
        self.assertIn("less", lib.QCODES)

    def test_type_layout_invalido_recusa(self):
        for bad in ("abnt2", "BR", "", None, 1):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.type_messages("a", bad)

    def test_type_recusa_fora_do_ascii(self):
        for bad in ("", "á", "ç", "Ação", "\n", "\t", "ok\x00", "€"):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.type_messages(bad)
        with self.assertRaises(lib.LibError):
            lib.type_messages(None)

    def test_type_erro_nao_repete_o_caractere(self):
        with self.assertRaises(lib.LibError) as cm:
            lib.type_messages("abcá")
        self.assertIn("posição 4", str(cm.exception))
        self.assertNotIn("á", str(cm.exception))


class QemuQmp(unittest.TestCase):
    ISO = "/home/u/isos/eos.iso"
    SOCK = "/run/user/1000/redemoinho-vm/spice.sock"
    QMP = "/run/user/1000/redemoinho-vm/qmp.sock"

    def test_linha_qmp_quando_pedida(self):
        args = lib.qemu_args(self.ISO, self.SOCK, qmp=self.QMP)
        i = args.index("-qmp")
        self.assertEqual(args[i + 1], f"unix:{self.QMP},server=on,wait=off")

    def test_sem_qmp_sem_linha(self):
        args = lib.qemu_args(self.ISO, self.SOCK)
        self.assertNotIn("-qmp", args)

    def test_recusa_qmp_com_virgula_ou_relativo(self):
        with self.assertRaises(lib.LibError):
            lib.qemu_args(self.ISO, self.SOCK, qmp="/run/x,y.sock")
        with self.assertRaises(lib.LibError):
            lib.qemu_args(self.ISO, self.SOCK, qmp="qmp.sock")

    def test_recusa_socket_longo_demais(self):
        longo = "/" + "x" * 110 + "/q.sock"
        with self.assertRaises(lib.LibError):
            lib.qemu_args(self.ISO, self.SOCK, qmp=longo)
        with self.assertRaises(lib.LibError):
            lib.qemu_args(self.ISO, "/" + "y" * 110 + "/s.sock")
        ok = "/" + "z" * 100 + ".sock"  # 105 bytes: cabe
        self.assertIn(f"unix:{ok},server=on,wait=off", lib.qemu_args(self.ISO, self.SOCK, qmp=ok))

    def test_cli_qemu_args_com_qmp(self):
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        out = subprocess.run(
            [sys.executable, "-I", lib_path, "qemu-args", "--sock", self.SOCK,
             "--qmp", self.QMP, "--iso", self.ISO],
            capture_output=True, check=True).stdout.decode()
        argv = out.split("\0")
        self.assertIn(f"unix:{self.QMP},server=on,wait=off", argv)

    def test_cli_qemu_args_headless(self):
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        out = subprocess.run(
            [sys.executable, "-I", lib_path, "qemu-args", "--sock", self.SOCK,
             "--iso", self.ISO, "--headless"],
            capture_output=True, check=True).stdout.decode()
        argv = out.split("\0")
        self.assertEqual(argv[argv.index("-display") + 1], "none")


class QmpFalso:
    """Servidor QMP de mentira num socket unix: greeting, capabilities e respostas por comando.

    Aceita mais de uma conexão (cada `qmp_send`/CLI abre a sua) e guarda tudo o que recebeu.
    """

    def __init__(self, path, reply):
        # dict com a resposta a cada comando, ou lista de respostas (uma por comando, na ordem)
        self.path = path
        self.reply = reply
        self.seen = []  # nome de cada comando recebido
        self.seen_full = []  # a mensagem JSON inteira (para conferir os argumentos)
        self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.srv.bind(path)
        self.srv.listen(1)
        self.srv.settimeout(0.2)
        self._closed = False
        self.th = threading.Thread(target=self._serve, daemon=True)
        self.th.start()

    def _reply_for(self, index):
        if isinstance(self.reply, list):
            return self.reply[index] if index < len(self.reply) else {"return": {}}
        return self.reply

    def _serve(self):
        while not self._closed:
            try:
                conn, _ = self.srv.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            with conn:
                f = conn.makefile("rwb")
                f.write(b'{"QMP": {"version": {}, "capabilities": []}}\n')
                f.flush()
                f.readline()  # qmp_capabilities
                f.write(b'{"return": {}}\n')
                f.flush()
                while True:
                    line = f.readline()
                    if not line:
                        break
                    message = json.loads(line)
                    self.seen.append(message["execute"])
                    self.seen_full.append(message)
                    # evento antes da resposta: deve ser pulado
                    f.write(b'{"event": "SHUTDOWN", "data": {}}\n')
                    f.write((json.dumps(self._reply_for(len(self.seen) - 1)) + "\n").encode())
                    f.flush()

    def close(self):
        self._closed = True
        self.th.join(2)
        self.srv.close()


class Qmp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="qmp")  # caminho curto: limite de 107 bytes do socket
        self.path = str(Path(self.dir) / "q.sock")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_lista_fechada(self):
        self.assertEqual(json.loads(lib.qmp_request("system_powerdown")), {"execute": "system_powerdown"})
        self.assertEqual(json.loads(lib.qmp_request("quit")), {"execute": "quit"})
        for bad in ("stop", "cont", "system_powerdown; quit", "", "human-monitor-command"):
            with self.assertRaises(lib.LibError, msg=bad):
                lib.qmp_request(bad)

    def test_estruturados_nao_passam_pelo_qmp_request(self):
        for cmd in ("input-send-event", "send-key"):
            self.assertIn(cmd, lib.QMP_COMMANDS)
            with self.assertRaises(lib.LibError, msg=cmd):
                lib.qmp_request(cmd)

    def test_screendump_com_filename(self):
        request = json.loads(lib.qmp_request("screendump", "/run/user/1000/redemoinho-vm/x.ppm"))
        self.assertEqual(request, {"execute": "screendump",
                                   "arguments": {"filename": "/run/user/1000/redemoinho-vm/x.ppm"}})

    def test_screendump_sem_filename_ou_com_caminho_ruim_recusa(self):
        for bad in (None, "relativo.ppm", "/a/b.png", "/a/../b.ppm", "/a,b.ppm"):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.qmp_request("screendump", bad)

    def test_argumento_so_vale_para_screendump(self):
        for cmd in ("system_powerdown", "quit"):
            with self.assertRaises(lib.LibError, msg=cmd):
                lib.qmp_request(cmd, "/run/user/1000/redemoinho-vm/x.ppm")

    def test_screendump_pelo_qmp_falso(self):
        fake = QmpFalso(self.path, {"return": {}})
        try:
            reply = lib.qmp_run(self.path, "screendump", "/run/user/1000/redemoinho-vm/x.ppm", timeout=5)
        finally:
            fake.close()
        self.assertEqual(reply, {"return": {}})
        self.assertEqual(fake.seen, ["screendump"])
        self.assertEqual(fake.seen_full[0]["arguments"], {"filename": "/run/user/1000/redemoinho-vm/x.ppm"})

    def test_manda_comando_e_pula_evento(self):
        fake = QmpFalso(self.path, {"return": {}})
        try:
            reply = lib.qmp_run(self.path, "system_powerdown", timeout=5)
        finally:
            fake.close()
        self.assertEqual(reply, {"return": {}})
        self.assertEqual(fake.seen, ["system_powerdown"])

    def test_erro_do_qmp_vira_liberror(self):
        fake = QmpFalso(self.path, {"error": {"class": "GenericError", "desc": "nope"}})
        try:
            with self.assertRaises(lib.LibError) as cm:
                lib.qmp_run(self.path, "quit", timeout=5)
        finally:
            fake.close()
        self.assertIn("nope", str(cm.exception))

    def test_socket_ausente_vira_liberror(self):
        with self.assertRaises(lib.LibError):
            lib.qmp_run(self.path, "quit", timeout=2)
        with self.assertRaises(lib.LibError):
            lib.qmp_send(self.path, [lib.key_message("a")], timeout=2)

    def test_pointer_e_key_pelo_qmp_falso(self):
        fake = QmpFalso(self.path, {"return": {}})
        messages, pauses = lib.pointer_plan("click", 100, 200, "1280x720", "right")
        try:
            with mock.patch.object(lib.time, "sleep") as sleep:
                replies = lib.qmp_send(self.path, messages + [
                    lib.key_message("ctrl+c"),
                    lib.key_message("super+return"),
                ], timeout=5, pauses=pauses)
        finally:
            fake.close()
        self.assertEqual(replies, [{"return": {}}] * 5)
        self.assertEqual(fake.seen, ["input-send-event"] * 3 + ["send-key", "send-key"])
        # o up (terceira mensagem) espera o hold; as outras não esperam
        sleep.assert_called_once_with(lib.CLICK_HOLD_MS)
        click_down = fake.seen_full[1]["arguments"]["events"]
        self.assertEqual(click_down,
                         [{"type": "btn", "data": {"down": True, "button": "right"}}])
        click_up = fake.seen_full[2]["arguments"]["events"]
        self.assertEqual(click_up,
                         [{"type": "btn", "data": {"down": False, "button": "right"}}])
        self.assertEqual([k["data"] for k in fake.seen_full[3]["arguments"]["keys"]],
                         ["ctrl", "c"])
        self.assertEqual([k["data"] for k in fake.seen_full[4]["arguments"]["keys"]],
                         ["meta_l", "ret"])

    def test_type_pelo_qmp_falso_uma_mensagem_por_char(self):
        fake = QmpFalso(self.path, {"return": {}})
        try:
            lib.qmp_send(self.path, lib.type_messages("Oi!"), timeout=5)
        finally:
            fake.close()
        self.assertEqual(fake.seen, ["send-key", "send-key", "send-key"])
        sent = [[k["data"] for k in m["arguments"]["keys"]] for m in fake.seen_full]
        self.assertEqual(sent, [["shift", "o"], ["i"], ["shift", "1"]])
        self.assertTrue(all(m["arguments"]["hold-time"] == lib.TYPE_HOLD_MS
                            for m in fake.seen_full))

    def test_cli_type_layout_br_pelo_qmp_falso(self):
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        fake = QmpFalso(self.path, {"return": {}})
        try:
            r = subprocess.run([sys.executable, "-I", lib_path, "type", "--sock", self.path,
                                "--layout", "br", "--text", "/'\"|~^_"],
                               capture_output=True)
        finally:
            fake.close()
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        sent = [[k["data"] for k in m["arguments"]["keys"]] for m in fake.seen_full]
        self.assertEqual(sent, [
            ["ro"], ["grave_accent"], ["shift", "grave_accent"], ["shift", "less"],
            ["apostrophe"], ["spc"], ["shift", "apostrophe"], ["spc"], ["shift", "minus"],
        ])

    def test_cli_type_layout_invalido_e_recusado(self):
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        r = subprocess.run([sys.executable, "-I", lib_path, "type", "--sock", self.path,
                            "--layout", "xx", "--text", "a"], capture_output=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn(b"--layout", r.stderr)

    def test_erro_no_meio_da_sequencia_para(self):
        fake = QmpFalso(self.path, [{"return": {}},
                                    {"error": {"class": "GenericError", "desc": "nope"}}])
        try:
            with self.assertRaises(lib.LibError) as cm:
                lib.qmp_send(self.path, [lib.key_message("a"), lib.key_message("b"),
                                         lib.key_message("c")], timeout=5)
        finally:
            fake.close()
        self.assertIn("nope", str(cm.exception))
        self.assertEqual(fake.seen, ["send-key", "send-key"])

    def test_cli_interacao_no_qmp_falso(self):
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        fake = QmpFalso(self.path, {"return": {}})
        try:
            cmds = (
                ["pointer", "--sock", self.path, "--action", "click",
                 "--x", "960", "--y", "540", "--output", "1920x1080"],
                ["key", "--sock", self.path, "--key", "ctrl+shift+t"],
                ["type", "--sock", self.path, "--text", "abc"],
            )
            for args in cmds:
                r = subprocess.run([sys.executable, "-I", lib_path, *args], capture_output=True)
                self.assertEqual(r.returncode, 0, msg=r.stderr)
        finally:
            fake.close()
        self.assertEqual(fake.seen, ["input-send-event"] * 3 + ["send-key"] * 4)

    def test_cli_type_stdin_le_o_pipe_sem_echo(self):
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        empty = subprocess.run([sys.executable, "-I", lib_path, "type", "--sock", self.path,
                                "--stdin"], input=b"", capture_output=True)
        self.assertEqual(empty.returncode, 1)
        self.assertIn(b"texto vazio", empty.stderr)
        bad = subprocess.run([sys.executable, "-I", lib_path, "type", "--sock", self.path,
                              "--stdin"], input="ação".encode(), capture_output=True)
        self.assertEqual(bad.returncode, 1)
        self.assertIn("posição".encode(), bad.stderr)
        self.assertNotIn("á".encode(), bad.stderr)
        both = subprocess.run([sys.executable, "-I", lib_path, "type", "--sock", self.path,
                               "--stdin", "--text", "x"], input=b"a", capture_output=True)
        self.assertEqual(both.returncode, 1)
        self.assertIn("não os dois".encode(), both.stderr)

    def test_cli_type_stdin_pelo_qmp_falso(self):
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        fake = QmpFalso(self.path, {"return": {}})
        try:
            r = subprocess.run([sys.executable, "-I", lib_path, "type", "--sock", self.path,
                                "--stdin"], input=b"Oi\n", capture_output=True)
        finally:
            fake.close()
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        self.assertEqual(fake.seen, ["send-key", "send-key"])

    def test_cli_recusa_argumentos_de_interacao(self):
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        cases = (
            ["pointer", "--sock", self.path, "--action", "click", "--x", "1920", "--y", "0"],
            ["pointer", "--sock", self.path, "--action", "click", "--x", "0", "--y", "0",
             "--button", "wheel"],
            ["pointer", "--sock", self.path, "--action", "tap", "--x", "0", "--y", "0"],
            ["key", "--sock", self.path, "--key", "nope"],
            ["key", "--sock", self.path, "--key", "ctrl"],
            ["type", "--sock", self.path, "--text", "á"],
        )
        for args in cases:
            r = subprocess.run([sys.executable, "-I", lib_path, *args], capture_output=True)
            self.assertEqual(r.returncode, 1, msg=args)
            self.assertIn(b"redemoinho_vm_lib:", r.stderr, msg=args)

    def test_cli_recusa_comando_fora_da_lista(self):
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        r = subprocess.run([sys.executable, "-I", lib_path, "qmp", "--sock", self.path,
                            "--cmd", "stop"], capture_output=True)
        self.assertEqual(r.returncode, 2)

    def test_cli_screendump_exige_filename(self):
        lib_path = str(HERE.parent / "redemoinho_vm_lib.py")
        r = subprocess.run([sys.executable, "-I", lib_path, "qmp", "--sock", self.path,
                            "--cmd", "screendump"], capture_output=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn(b"redemoinho_vm_lib:", r.stderr)
        r = subprocess.run([sys.executable, "-I", lib_path, "qmp", "--sock", self.path,
                            "--cmd", "screendump", "--filename", "/tmp/x.png"],
                           capture_output=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn(b".ppm", r.stderr)


class Catalogo(unittest.TestCase):
    """Catálogo do quickget: leitura estática, releases e URLs; nada de rede."""

    SCRIPT = """
function os_info() {
    local SIMPLE_NAME=""
    SIMPLE_NAME="${1}"
    case ${SIMPLE_NAME} in
        archlinux)        INFO="Arch Linux|-|https://archlinux.org/|Lightweight and flexible.";;
        crunchbang++)     INFO="Crunchbangplusplus|-|https://www.crunchbangplusplus.org/|The classic.";;
        tails)            INFO="Tails|-|https://tails.net/|Portable operating system.";;
    esac
    echo "${INFO}"
}
"""

    def test_lista_os_nome_e_homepage(self):
        entries = lib.catalog_os(self.SCRIPT)
        self.assertEqual([e[0] for e in entries], ["archlinux", "crunchbang++", "tails"])
        self.assertEqual(entries[0][1], "Arch Linux")
        self.assertEqual(entries[2][2], "https://tails.net/")

    def test_script_sem_os_info_recusa(self):
        with self.assertRaises(lib.LibError):
            lib.catalog_os("function outra() { :; }\n")

    def test_details_com_releases_edicoes_e_archs(self):
        text = """Tails
 - Homepage: https://tails.net/
 - Releases: stable
 - Archs: amd64
"""
        fields = lib.catalog_details(text)
        self.assertEqual(fields["releases"], ["stable"])
        self.assertEqual(fields["archs"], ["amd64"])

    def test_details_continua_lista_quebrada(self):
        text = """AlmaLinux
 - Releases: 9 8
 - Editions: boot minimal dvd
   live
 - Archs: x86_64 aarch64
ERROR! You must specify a release.
"""
        fields = lib.catalog_details(text)
        self.assertEqual(fields["editions"], ["boot", "minimal", "dvd", "live"])
        self.assertEqual(fields["archs"], ["x86_64", "aarch64"])

    def test_urls_uma_por_linha(self):
        text = "archlinux-latest:                    https://exemplo/arch.iso\n"
        self.assertEqual(lib.catalog_urls(text), ["https://exemplo/arch.iso"])

    def test_urls_recusa_sem_url(self):
        with self.assertRaises(lib.LibError):
            lib.catalog_urls("sem url\n")

    def test_tails_escolhe_o_iso_e_o_sha256(self):
        text = json.dumps({"installations": [{"installation-paths": [
            {"type": "img", "target-files": [{"url": "https://x/tails.img", "sha256": "a" * 64}]},
            {"type": "iso", "target-files": [{"url": "https://x/tails.iso", "sha256": "b" * 64}]},
        ]}]})
        self.assertEqual(lib.tails_iso(text), ("https://x/tails.iso", "b" * 64))

    def test_tails_sem_iso_recusa(self):
        text = json.dumps({"installations": [{"installation-paths": [
            {"type": "img", "target-files": [{"url": "https://x/tails.img", "sha256": "a" * 64}]},
        ]}]})
        with self.assertRaises(lib.LibError):
            lib.tails_iso(text)

    def test_nomes_e_valores_do_catalogo_sao_fechados(self):
        self.assertEqual(lib.check_catalog_os("tails"), "tails")
        self.assertEqual(lib.check_catalog_value("2026.12.01", "release"), "2026.12.01")
        for bad in ("--force", "a b", "a;rm", ""):
            with self.assertRaises(lib.LibError):
                lib.check_catalog_os(bad)
            with self.assertRaises(lib.LibError):
                lib.check_catalog_value(bad, "release")

    def test_tag_de_snapshot_fechada(self):
        self.assertEqual(lib.check_snapshot_tag("antes-do-teste"), "antes-do-teste")
        for bad in ("", "Antes", "a b", "../x", "a" * 33):
            with self.assertRaises(lib.LibError):
                lib.check_snapshot_tag(bad)

    def test_qemu_ephemeral_usa_snapshot(self):
        args = lib.qemu_args("/home/u/a.iso", "/run/user/1000/redemoinho-vm/spice.sock",
                             ephemeral=True)
        self.assertIn("-snapshot", args)
        args = lib.qemu_args("/home/u/a.iso", "/run/user/1000/redemoinho-vm/spice.sock")
        self.assertNotIn("-snapshot", args)


if __name__ == "__main__":
    unittest.main()
