"""Testes sem root do lançador: catálogo do Surfshark, linha do QEMU e presença do QMP.

Dividido por responsabilidade; o modelo, o catálogo, a entrada e o QMP têm os seus próprios
arquivos. Todo teste usa o `redemoinho_vm_lib.py` público e roda sem root e sem rede.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
TOOL = REPO / "tools" / "desktop" / "redemoinho-cli" / "vm"
sys.path.insert(0, str(TOOL))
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
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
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
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
        out = subprocess.run(
            [sys.executable, "-I", lib_path, "qemu-args", "--sock", self.SOCK,
             "--disk", self.DISK, "--shared", self.shared],
            capture_output=True, check=True).stdout.decode()
        argv = out.split("\0")
        self.assertIn(f"local,path={self.shared},mount_tag=hostshare,"
                      "security_model=mapped-xattr", argv)
        self.assertEqual(argv[argv.index("-boot") + 1], "order=c")

    def test_cli_qemu_args_recusa_shared_inexistente(self):
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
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
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
        out = subprocess.run(
            [sys.executable, "-I", lib_path, "qemu-args", "--sock", self.SOCK,
             "--disk", "/home/u/disk.qcow2", "--mount", f"{self.a}:larp-amd"],
            capture_output=True, check=True).stdout.decode()
        argv = out.split("\0")
        self.assertIn(f"local,path={self.a},mount_tag=larp-amd,security_model=none", argv)

    def test_cli_no_stat_aceita_pasta_nao_visivel(self):
        missing = str(Path(self.tmp.name) / "nao-existe")
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
        out = subprocess.run(
            [sys.executable, "-I", lib_path, "qemu-args", "--sock", self.SOCK,
             "--disk", "/home/u/disk.qcow2", "--mount", f"{missing}:data", "--no-stat"],
            capture_output=True, check=True).stdout.decode()
        argv = out.split("\0")
        self.assertIn(f"local,path={missing},mount_tag=data,security_model=none", argv)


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
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
        out = subprocess.run(
            [sys.executable, "-I", lib_path, "qemu-args", "--sock", self.SOCK,
             "--qmp", self.QMP, "--iso", self.ISO],
            capture_output=True, check=True).stdout.decode()
        argv = out.split("\0")
        self.assertIn(f"unix:{self.QMP},server=on,wait=off", argv)

    def test_cli_qemu_args_headless(self):
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
        out = subprocess.run(
            [sys.executable, "-I", lib_path, "qemu-args", "--sock", self.SOCK,
             "--iso", self.ISO, "--headless"],
            capture_output=True, check=True).stdout.decode()
        argv = out.split("\0")
        self.assertEqual(argv[argv.index("-display") + 1], "none")



if __name__ == "__main__":
    unittest.main()
