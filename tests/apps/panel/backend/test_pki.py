"""Testes da CA local do painel.

A maior parte roda o script como a pessoa roda, num `HOME` temporário e com a
passphrase vinda do stdin (o processo não tem terminal de controle, então o
`getpass` cai no stdin). O `openssl` confere a cadeia por fora, e o teste de
validade chama a função pura com um instante futuro para não esperar 180 dias.
"""

from __future__ import annotations

import datetime as dt
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.x509.oid import ExtendedKeyUsageOID

HERE = Path(__file__).resolve().parent
TOOL = HERE.parents[3] / "apps" / "panel" / "backend"
SCRIPT = TOOL / "admin.py"
PASSPHRASE = "correct horse battery staple"
OPENSSL = shutil.which("openssl")

sys.path.insert(0, str(TOOL))
import pki  # noqa: E402
from csr import load_csr  # noqa: E402


class CliTestCase(unittest.TestCase):
    """Cada teste tem HOME, pasta de trabalho e instância de CA próprios."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.work = self.root / "work"
        self.home.mkdir()
        self.work.mkdir()
        self.config = self.home / ".config" / "painel"

    def environment(self, home: Path | None = None) -> dict[str, str]:
        env = os.environ.copy()
        env["HOME"] = str(home or self.home)
        env.pop("XDG_CONFIG_HOME", None)
        return env

    def run_cli(
        self,
        *args: object,
        passphrase: str = PASSPHRASE,
        input_text: str | None = None,
        home: Path | None = None,
    ) -> subprocess.CompletedProcess[str]:
        if input_text is None:
            input_text = f"{passphrase}\n{passphrase}\n"
        return subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, args)],
            cwd=str(self.work),
            env=self.environment(home),
            input=input_text,
            text=True,
            capture_output=True,
            start_new_session=True,
            timeout=60,
        )

    def init_ca(self, home: Path | None = None) -> subprocess.CompletedProcess[str]:
        return self.run_cli("init", home=home)

    def make_csr(self, cn: str = "celular") -> Path:
        csr = self.work / "device.csr"
        key = self.work / "device.key"
        subprocess.run(
            [
                "openssl", "req", "-new", "-newkey", "ec",
                "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                "-keyout", str(key), "-subj", f"/CN={cn}", "-out", str(csr),
            ],
            check=True,
            capture_output=True,
        )
        return csr

    def sign(self, csr: Path, *extra: object, home: Path | None = None, **kwargs):
        return self.run_cli("sign", csr, *extra, home=home, **kwargs)

    def issued(self, home: Path | None = None) -> list[Path]:
        root = (home or self.home) / ".config" / "painel" / "issued"
        return sorted(root.glob("*.pem"))

    def ca_cert(self, home: Path | None = None) -> Path:
        return (home or self.home) / ".config" / "painel" / "ca.pem"


class InitTest(CliTestCase):
    def test_init_creates_protected_layout_and_encrypted_key(self):
        result = self.init_ca()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(stat.S_IMODE(self.config.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.config.joinpath("issued").stat().st_mode), 0o700)
        key = self.config / "ca.key"
        self.assertEqual(stat.S_IMODE(key.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.config.joinpath("ca.pem").stat().st_mode), 0o644)
        key_pem = key.read_text(encoding="utf-8")
        self.assertIn("BEGIN ENCRYPTED PRIVATE KEY", key_pem)
        self.assertNotIn("BEGIN PRIVATE KEY", key_pem)

        ca = pki.load_certificate(self.config / "ca.pem")
        self.assertEqual(ca.public_key().curve.name, "secp256r1")
        self.assertEqual(ca.subject, ca.issuer)
        self.assertTrue(ca.extensions.get_extension_for_class(
            x509.BasicConstraints).value.ca)
        self.assertGreater((ca.not_valid_after_utc - ca.not_valid_before_utc).days, 3000)

    def test_init_never_prints_private_key(self):
        outputs = [self.init_ca()]
        outputs.append(self.run_cli("sign", self.make_csr()))

        for result in outputs:
            combined = result.stdout + result.stderr
            self.assertNotIn("PRIVATE KEY", combined)
            self.assertNotIn(Path(self.config / "ca.key").read_text(encoding="utf-8"), combined)

    def test_init_refuses_existing_ca(self):
        self.assertEqual(self.init_ca().returncode, 0)
        again = self.init_ca()

        self.assertEqual(again.returncode, 1)
        self.assertIn("já existe CA", again.stderr)

    def test_commands_do_not_create_config_dir_without_init(self):
        result = self.run_cli("sign", self.work / "missing.csr", input_text="")

        self.assertEqual(result.returncode, 1)
        self.assertFalse(self.config.exists())

    def test_verify_without_ca_does_not_create_dir(self):
        result = self.run_cli("verify", self.work / "missing.pem", input_text="")

        self.assertEqual(result.returncode, 1)
        self.assertIn("CA ausente", result.stderr)
        self.assertFalse(self.config.exists())


class SignTest(CliTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.assertEqual(self.init_ca().returncode, 0)
        self.csr = self.make_csr()

    def test_sign_emits_180_day_client_certificate(self):
        result = self.sign(self.csr)

        self.assertEqual(result.returncode, 0, result.stderr)
        files = self.issued()
        self.assertEqual(len(files), 1)
        certificate = pki.load_certificate(files[0])
        ca = pki.load_certificate(self.ca_cert())
        self.assertEqual(certificate.issuer, ca.subject)
        self.assertEqual(certificate.subject.rfc4514_string(), "CN=celular")
        self.assertEqual(
            certificate.public_key().public_numbers(),
            load_csr(self.csr).public_key().public_numbers(),
        )
        span = certificate.not_valid_after_utc - certificate.not_valid_before_utc
        self.assertAlmostEqual(span.total_seconds(), 180 * 86400, delta=3600)
        eku = certificate.extensions.get_extension_for_class(
            x509.ExtendedKeyUsage).value
        self.assertIn(
            ExtendedKeyUsageOID.CLIENT_AUTH,
            eku,
        )
        self.assertIn(pki.serial_hex(certificate.serial_number), result.stdout)

    @unittest.skipUnless(OPENSSL, "openssl ausente")
    def test_openssl_verifies_the_chain(self):
        self.assertEqual(self.sign(self.csr).returncode, 0)
        certificate = self.issued()[0]

        result = subprocess.run(
            [OPENSSL, "verify", "-CAfile", str(self.ca_cert()), str(certificate)],
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("OK", result.stdout)

    def test_sign_rejects_tampered_csr_signature(self):
        der = load_csr(self.csr).public_bytes(
            serialization.Encoding.DER
        )
        tampered = bytearray(der)
        tampered[-1] ^= 0x01
        path = self.work / "tampered.csr"
        path.write_bytes(bytes(tampered))

        result = self.sign(path)

        self.assertEqual(result.returncode, 1)
        self.assertIn("assinatura do CSR", result.stderr)
        self.assertEqual(self.issued(), [])

    def test_sign_rejects_wrong_passphrase_without_touching_key(self):
        before = (self.config / "ca.key").read_bytes()

        result = self.sign(self.csr, passphrase="errada")

        self.assertEqual(result.returncode, 1)
        self.assertIn("passphrase inválida", result.stderr)
        self.assertEqual((self.config / "ca.key").read_bytes(), before)
        self.assertEqual(self.issued(), [])

    def make_csr_named(self, name: str, cn: str, san: str | None = None) -> Path:
        csr = self.work / name
        key = self.work / f"{name}.key"
        command = [
            "openssl", "req", "-new", "-newkey", "ec",
            "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
            "-keyout", str(key), "-subj", f"/CN={cn}", "-out", str(csr),
        ]
        if san:
            command += ["-addext", f"subjectAltName={san}"]
        subprocess.run(command, check=True, capture_output=True)
        return csr

    def test_sign_refuses_admin_cn_without_admin_flag(self):
        admin_csr = self.make_csr_named("admin.csr", "painel-admin")

        result = self.sign(admin_csr)

        self.assertEqual(result.returncode, 1)
        self.assertIn("--admin", result.stderr)
        self.assertEqual(self.issued(), [])

    def test_sign_admin_cn_with_admin_flag_is_signed(self):
        admin_csr = self.make_csr_named("admin.csr", "painel-admin")

        result = self.sign(admin_csr, "--admin")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.issued()), 1)

    def test_sign_prints_subject_and_san_before_signing(self):
        csr = self.make_csr_named("device.csr", "celular-a17", san="DNS:celular.test")

        result = self.sign(csr)

        self.assertEqual(result.returncode, 0, result.stderr)
        out = result.stdout
        self.assertIn("subject:    CN=celular-a17", out)
        self.assertIn("SAN:        DNS:celular.test", out)
        self.assertLess(out.index("SAN:"), out.index("certificado emitido"))

    def test_sign_refuses_an_existing_out_file(self):
        out = self.work / "cert.pem"
        out.write_text("não sobrescreve", encoding="utf-8")

        result = self.sign(self.csr, "--out", out)

        self.assertEqual(result.returncode, 1)
        self.assertIn("já existe", result.stderr)
        self.assertEqual(out.read_text(encoding="utf-8"), "não sobrescreve")


class HostCertificateTest(CliTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.assertEqual(self.init_ca().returncode, 0)

    def test_server_certificate_has_san_and_server_auth(self):
        result = self.run_cli("server", "painel.test")

        self.assertEqual(result.returncode, 0, result.stderr)
        certificate = pki.load_certificate(self.config / "server.pem")
        san = certificate.extensions.get_extension_for_class(
            x509.SubjectAlternativeName).value
        self.assertEqual(san.get_values_for_type(x509.DNSName), ["painel.test"])
        eku = certificate.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
        self.assertIn(ExtendedKeyUsageOID.SERVER_AUTH, eku)
        self.assertNotIn(ExtendedKeyUsageOID.CLIENT_AUTH, eku)
        self.assertEqual(stat.S_IMODE((self.config / "server.key").stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((self.config / "server.pem").stat().st_mode), 0o644)

    def test_server_certificate_for_ip_uses_ip_san(self):
        result = self.run_cli("server", "127.0.0.1")

        self.assertEqual(result.returncode, 0, result.stderr)
        certificate = pki.load_certificate(self.config / "server.pem")
        san = certificate.extensions.get_extension_for_class(
            x509.SubjectAlternativeName).value
        self.assertEqual([str(item) for item in san.get_values_for_type(x509.IPAddress)],
                         ["127.0.0.1"])

    def test_server_is_not_regenerated_without_force(self):
        self.assertEqual(self.run_cli("server", "painel.test").returncode, 0)
        before = (self.config / "server.pem").read_bytes()

        again = self.run_cli("server", "painel.test")

        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("já existe", again.stdout)
        self.assertEqual((self.config / "server.pem").read_bytes(), before)

    def test_admin_certificate_has_admin_cn_and_client_auth(self):
        result = self.run_cli("admin")

        self.assertEqual(result.returncode, 0, result.stderr)
        certificate = pki.load_certificate(self.config / "admin.pem")
        self.assertEqual(certificate.subject.rfc4514_string(), "CN=painel-admin")
        eku = certificate.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
        self.assertIn(ExtendedKeyUsageOID.CLIENT_AUTH, eku)


class RevokeTest(CliTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.assertEqual(self.init_ca().returncode, 0)
        self.csr = self.make_csr()
        self.assertEqual(self.sign(self.csr).returncode, 0)
        self.certificate = self.issued()[0]

    def test_revoke_blocks_verify_and_re_enrollment(self):
        certificate = pki.load_certificate(self.certificate)
        serial = pki.serial_hex(certificate.serial_number)

        revoked = self.run_cli("revoke", serial)
        self.assertEqual(revoked.returncode, 0, revoked.stderr)
        self.assertIn(serial, revoked.stdout)

        verify = self.run_cli("verify", self.certificate, input_text="")
        self.assertEqual(verify.returncode, 1)
        self.assertIn("revogado", verify.stderr)

        again = self.sign(self.csr)
        self.assertEqual(again.returncode, 1)
        self.assertIn("aparelho revogado", again.stderr)

    def test_revoke_unknown_serial_fails(self):
        result = self.run_cli("revoke", "ABCDEF")

        self.assertEqual(result.returncode, 1)
        self.assertIn("não foi emitida", result.stderr)

    def test_revoke_twice_fails(self):
        serial = pki.serial_hex(
            pki.load_certificate(self.certificate).serial_number
        )
        self.assertEqual(self.run_cli("revoke", serial).returncode, 0)

        result = self.run_cli("revoke", serial)

        self.assertEqual(result.returncode, 1)
        self.assertIn("já está revogada", result.stderr)


class VerifyTest(CliTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.assertEqual(self.init_ca().returncode, 0)
        self.csr = self.make_csr()
        self.assertEqual(self.sign(self.csr).returncode, 0)
        self.certificate = self.issued()[0]

    def test_verify_accepts_valid_certificate(self):
        result = self.run_cli("verify", self.certificate, input_text="")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("OK", result.stdout)
        self.assertIn("celular", result.stdout)

    def test_verify_rejects_certificate_from_another_ca(self):
        other_home = self.root / "other"
        other_home.mkdir()
        self.assertEqual(self.init_ca(other_home).returncode, 0)
        self.assertEqual(self.sign(self.csr, home=other_home).returncode, 0)
        foreign = self.issued(other_home)[0]

        result = self.run_cli("verify", foreign, input_text="")

        self.assertEqual(result.returncode, 1)
        self.assertIn("cadeia inválida", result.stderr)

    def test_verify_rejects_expired_certificate(self):
        certificate = pki.load_certificate(self.certificate)
        future = certificate.not_valid_after_utc + dt.timedelta(seconds=1)

        with self.assertRaises(pki.EnrollError) as caught:
            pki.verify_certificate(self.config, self.certificate, now=future)

        self.assertIn("expirado", str(caught.exception))

    def test_verify_rejects_not_yet_valid_certificate(self):
        certificate = pki.load_certificate(self.certificate)
        past = certificate.not_valid_before_utc - dt.timedelta(seconds=1)

        with self.assertRaises(pki.EnrollError) as caught:
            pki.verify_certificate(self.config, self.certificate, now=past)

        self.assertIn("ainda não é válido", str(caught.exception))

    def test_verify_rejects_corrupted_certificate(self):
        data = bytearray(self.certificate.read_bytes())
        data[-5] ^= 0xFF
        broken = self.work / "broken.pem"
        broken.write_bytes(bytes(data))

        result = self.run_cli("verify", broken, input_text="")

        self.assertEqual(result.returncode, 1)
        self.assertIn("inválido", result.stderr)


class HelpersTest(unittest.TestCase):
    def test_parse_serial_accepts_hex_and_prefix(self):
        self.assertEqual(pki.parse_serial("00ff"), 255)
        self.assertEqual(pki.parse_serial("0xFF"), 255)

    def test_parse_serial_rejects_non_hex(self):
        for value in ("xyz", "", "0x", "-1"):
            with self.subTest(value=value):
                with self.assertRaises(pki.EnrollError):
                    pki.parse_serial(value)


if __name__ == "__main__":
    unittest.main()
