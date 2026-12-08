"""Testes sem root do modelo da VM: nome, caminho, hardware, vm.json e pastas extras.

O modelo valida antes de gravar; estes testes cobrem a API de `redemoinho_vm_lib.py` e a
linha de comando que lê e escreve o JSON.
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
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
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
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
        vm = json.dumps({"name": "eos", "disk": self.DISK, "mounts": [
            {"host": self.a, "tag": "larp-amd", "ro": False},
            {"host": self.b, "tag": "data", "ro": True},
        ]})
        out = subprocess.run([sys.executable, "-I", lib_path, "config-mounts"],
                             input=vm.encode(), capture_output=True, check=True).stdout.decode()
        self.assertEqual(out.split(), [f"{self.a}:larp-amd", f"{self.b}:data:ro"])



if __name__ == "__main__":
    unittest.main()
