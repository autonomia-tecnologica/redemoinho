"""Testes sem root do tails_lib.py: API do Surfshark (fixture), metadados do Tails, linha do QEMU
e recusa de assinatura errada (gpg real, chave descartável em diretório temporário)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import tails_lib as lib  # noqa: E402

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


class TailsMeta(unittest.TestCase):
    def test_iso_do_latest(self):
        meta = json.loads((FIX / "tails-latest.json").read_text())
        url, size, sha, version = lib.latest_iso(meta)
        self.assertEqual(url, "https://download.tails.net/tails/stable/tails-amd64-7.18/tails-amd64-7.18.iso")
        self.assertEqual(size, 1894356992)
        self.assertEqual(len(sha), 64)
        self.assertEqual(version, "7.18")

    def test_url_fora_do_tails_recusa(self):
        meta = json.loads((FIX / "tails-latest.json").read_text())
        meta["installations"][0]["installation-paths"][1]["target-files"][0]["url"] = "https://evil.example/x.iso"
        with self.assertRaises(lib.LibError):
            lib.latest_iso(meta)


@unittest.skipUnless(shutil.which("gpg"), "gpg ausente")
class SignatureCheck(unittest.TestCase):
    """Chave descartável: assinatura boa passa; chave errada, arquivo adulterado ou sem assinatura, não."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="tails-test-"))
        os.chmod(cls.tmp, 0o700)
        cls.home = cls.tmp / "gnupg"
        cls.home.mkdir(mode=0o700)
        cls.gpg = ["gpg", "--homedir", str(cls.home), "--batch", "--yes", "--quiet"]
        cls._run(["--quick-gen-key", "--passphrase", "", "test-signer@invalid", "ed25519", "sign", "never"])
        out = cls._run(["--with-colons", "--list-keys"]).stdout
        cls.fpr = next(l for l in out.splitlines() if l.startswith("fpr:")).split(":")[9]
        cls.other = "0" * 40
        cls.iso = cls.tmp / "image.iso"
        cls.iso.write_bytes(os.urandom(4096))
        cls._run(["--detach-sign", "--output", str(cls.tmp / "image.iso.sig"), str(cls.iso)])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def _run(cls, args):
        return subprocess.run(cls.gpg + args, capture_output=True, text=True, check=True)

    def _status(self, target):
        r = subprocess.run(self.gpg + ["--status-fd", "1", "--verify",
                                       str(self.tmp / "image.iso.sig"), str(target)],
                           capture_output=True, text=True)
        return r.stdout

    def test_assinatura_boa_com_fpr_certa_passa(self):
        self.assertTrue(lib.check_status(self._status(self.iso), self.fpr))

    def test_fpr_pinada_errada_recusa(self):
        self.assertFalse(lib.check_status(self._status(self.iso), self.other))

    def test_arquivo_adulterado_recusa(self):
        tampered = self.tmp / "tampered.iso"
        tampered.write_bytes(self.iso.read_bytes() + b"x")
        self.assertFalse(lib.check_status(self._status(tampered), self.fpr))

    def test_sem_assinatura_recusa(self):
        self.assertFalse(lib.check_status("", self.fpr))


class QemuArgs(unittest.TestCase):
    def setUp(self):
        self.args = lib.qemu_args("/home/u/.cache/tails/tails-amd64-7.18.iso", "/run/user/1000/tails/spice.sock")

    def test_kvm_e_sem_disco(self):
        self.assertIn("-enable-kvm", self.args)
        self.assertFalse(any(a in ("-hda", "-hdb", "-snapshot") for a in self.args))
        drives = [a for a in self.args if a.startswith("file=")]
        self.assertEqual(drives, ["file=/home/u/.cache/tails/tails-amd64-7.18.iso,media=cdrom,readonly=on,format=raw"])

    def test_uma_so_placa_user_sem_redirecionamento(self):
        netdevs = [a for a in self.args if a.startswith("user,") or a.startswith("tap") or a.startswith("bridge")]
        self.assertEqual(netdevs, ["user,id=tailsnet"])
        self.assertFalse(any("hostfwd" in a for a in self.args))

    def test_spice_em_socket_unix(self):
        self.assertIn("unix=on,addr=/run/user/1000/tails/spice.sock,disable-ticketing=on", self.args)

    def test_recusa_caminho_relativo_e_faixa(self):
        with self.assertRaises(lib.LibError):
            lib.qemu_args("relativo.iso", "/s.sock")
        with self.assertRaises(lib.LibError):
            lib.qemu_args("/a.iso", "/s.sock", mem=10**9)


if __name__ == "__main__":
    unittest.main()
