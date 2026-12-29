"""Testes do APK do Redemoinho, sem Android SDK.

Cobre o manifesto (permissões, gate biométrico, enrollment), o contrato do cliente (só a API do
Redemoinho), o tema/ícone gerados e as peças puras de Java que o APK usa: o CSR PKCS#10, o envelope
AES-GCM e o handshake mTLS. As sondas em `tests/apps/redemoinho/java/` compilam com o `javac` do JDK,
fora do APK, e conversam com o `openssl` e com o Python.

Rodar da raiz da worktree:
    python3 -m unittest discover -s tests/apps/shared -p 'test_*.py'
"""

from __future__ import annotations

import base64
import datetime as dt
import ipaddress
import json
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
APPS = ROOT / "apps"
APP = APPS / "redemoinho"
SOURCE = APP / "android/src/stream/redemoinho/app"
PROBES = ROOT / "tests/apps/redemoinho/java"
PACKAGE = "stream.redemoinho.app"
ANDROID = "{http://schemas.android.com/apk/res/android}"

try:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
    HAVE_CRYPTO = True
except ImportError:  # pragma: no cover - dependência declarada em deps/arch/core.txt
    HAVE_CRYPTO = False

JAVAC = shutil.which("javac")
JAVA = shutil.which("java")
OPENSSL = shutil.which("openssl")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def cache_dir() -> Path:
    """Nada em /tmp: a compilação de teste mora no cache do usuário e é apagada no fim."""
    path = Path.home() / ".cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def java_sources() -> list[Path]:
    return sorted(SOURCE.glob("*.java"))


class ManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = APP / "android/AndroidManifest.xml"
        cls.root = ET.parse(cls.path).getroot()

    def test_package_and_permissions(self):
        self.assertEqual(self.root.get("package"), PACKAGE)
        permissions = {
            item.get(ANDROID + "name") for item in self.root.findall("uses-permission")
        }
        self.assertIn("android.permission.INTERNET", permissions)
        self.assertIn("android.permission.USE_BIOMETRIC", permissions)

    def test_launcher_activity_and_enrollment(self):
        activities = {a.get(ANDROID + "name"): a for a in self.root.iter("activity")}
        main = activities[f"{PACKAGE}.MainActivity"]
        self.assertEqual(main.get(ANDROID + "exported"), "true")
        enroll = activities[f"{PACKAGE}.EnrollActivity"]
        self.assertEqual(enroll.get(ANDROID + "exported"), "false")

    def test_watch_service_and_boot_receiver_are_declared(self):
        permissions = {
            item.get(ANDROID + "name") for item in self.root.findall("uses-permission")
        }
        self.assertIn("android.permission.RECEIVE_BOOT_COMPLETED", permissions)
        self.assertIn("android.permission.POST_NOTIFICATIONS", permissions)
        services = {s.get(ANDROID + "name"): s for s in self.root.iter("service")}
        watch = services[f"{PACKAGE}.WatchJob"]
        self.assertEqual(watch.get(ANDROID + "exported"), "false")
        self.assertEqual(watch.get(ANDROID + "permission"),
                         "android.permission.BIND_JOB_SERVICE")
        receivers = {r.get(ANDROID + "name"): r for r in self.root.iter("receiver")}
        boot = receivers[f"{PACKAGE}.BootReceiver"]
        actions = {a.get(ANDROID + "name") for a in boot.iter("action")}
        self.assertEqual(actions, {"android.intent.action.BOOT_COMPLETED"})

    def test_no_backup_and_generated_theme(self):
        app = self.root.find("application")
        self.assertEqual(app.get(ANDROID + "allowBackup"), "false")
        self.assertEqual(app.get(ANDROID + "theme"), "@style/RedemoinhoTheme")
        style = read(APP / "android/res/values/styles.xml")
        self.assertIn('<style name="RedemoinhoTheme"', style)
        self.assertIn("@color/luna_bg", style)
        self.assertNotIn("DayNight", style)

    def test_biometric_permission_has_no_fallback_credential(self):
        # O gate é biométrico; a tela de bloqueio não pede senha nem PIN do aparelho.
        sources = read(SOURCE / "Gate.java")
        self.assertIn("BIOMETRIC_STRONG", sources)
        self.assertNotIn("DEVICE_CREDENTIAL", sources)


class SourceTests(unittest.TestCase):
    def test_every_source_is_java_in_the_package(self):
        sources = java_sources()
        self.assertGreaterEqual(len(sources), 10)
        for path in sources:
            with self.subTest(name=path.name):
                text = read(path)
                self.assertIn(f"package {PACKAGE};", text)
                self.assertNotIn("androidx.", text)
                self.assertNotIn("android.support.", text)

    def test_keystore_key_requires_biometric_prompt(self):
        identity = read(SOURCE / "Identity.java")
        self.assertIn("AndroidKeyStore", identity)
        self.assertIn("setUserAuthenticationRequired(true)", identity)
        self.assertIn("AUTH_BIOMETRIC_STRONG", identity)
        self.assertIn('ECGenParameterSpec("secp256r1")', identity)
        gate = read(SOURCE / "Gate.java")
        self.assertIn("BiometricPrompt", gate)
        self.assertIn("CryptoObject", gate)

    def test_client_uses_mtls_with_system_trust(self):
        tls = read(SOURCE / "Tls.java")
        self.assertIn("X509ExtendedKeyManager", tls)
        self.assertIn("SSLContext", tls)
        api = read(SOURCE / "Api.java")
        self.assertIn("setSSLSocketFactory", api)
        # O TLS do servidor é o do Caddy (Let's Encrypt): confiança do sistema.
        self.assertNotIn("R.raw.ca", api)

    def test_app_only_talks_to_the_api_api(self):
        text = read(SOURCE / "Api.java")
        paths = set(re.findall(r'"(/api[^"]*)"', text))
        self.assertEqual(paths, {"/api/status", "/api/netmap", "/api/alerts?limit=",
                                 "/api/enroll", "/api/enroll/"})
        for path in java_sources():
            with self.subTest(name=path.name):
                body = read(path)
                self.assertNotIn("http://", body)
                self.assertNotIn("https://", body)  # as URLs vêm do Config.java gerado

    def test_enrollment_payload_is_sealed(self):
        envelope = read(SOURCE / "Envelope.java")
        self.assertIn('"AES/GCM/NoPadding"', envelope)
        self.assertIn("GCMParameterSpec", envelope)
        vault = read(SOURCE / "Vault.java")
        self.assertIn("Envelope.seal", vault)
        self.assertIn("Envelope.open", vault)
        self.assertIn('getSharedPreferences("redemoinho"', vault)

    def test_strings_are_pt_br_without_em_dash(self):
        text = read(APP / "android/res/values/strings.xml")
        self.assertNotIn("\u2014", text)
        root = ET.fromstring(text)
        names = {item.get("name") for item in root.findall("string")}
        for name in ("tab_home", "tab_alerts", "tab_apps",
                     "gate_title", "gate_enroll_title", "enroll_title", "nas_down",
                     "alerts_channel", "alerts_public",
                     "entry_no_cert_title", "entry_pending_title",
                     "entry_approved_title", "entry_ready_title",
                     "entry_no_biometric_title", "entry_no_hardware_title"):
            with self.subTest(name=name):
                self.assertIn(name, names)
        tabs = [ET.fromstring(text).find(f"string[@name='{name}']").text
                for name in ("tab_home", "tab_alerts", "tab_apps")]
        self.assertEqual(tabs, ["Início", "Alertas", "Apps"])

    def test_watch_reads_only_the_api_api_with_the_device_key(self):
        # Exceção ao gate (ARCH.md, Decisões): o vigia só lê a API com o certificado do aparelho.
        watch = read(SOURCE / "WatchJob.java")
        self.assertIn("Identity.DEVICE_ALIAS", watch)
        self.assertIn("Tls.context(", watch)
        self.assertIn(".alerts(Config.ALERT_LIMIT)", watch)
        for word in ("Gate", "BiometricPrompt", "WebView", "Session", "ntfy", "Authelia"):
            with self.subTest(word=word):
                self.assertNotIn(word, watch)
        notifier = read(SOURCE / "AlertNotifier.java")
        self.assertIn("VISIBILITY_PRIVATE", notifier)
        self.assertIn("setPublicVersion", notifier)
        store = read(SOURCE / "AlertStore.java")
        self.assertIn('"redemoinho-alerts"', store)
        self.assertNotIn("Vault", store)
        main = read(SOURCE / "MainActivity.java")
        self.assertIn("WatchJob.schedule(this)", main)

    def test_alerts_tab_reads_severity_and_state(self):
        tab = read(SOURCE / "AlertsTab.java")
        self.assertNotIn('optInt("level"', tab)
        self.assertIn('optString("severity"', tab)
        self.assertIn('optString("state"', tab)
        self.assertIn("AlertLevel.colorRole(", tab)

    def test_entry_does_not_prompt_before_the_state_is_clear(self):
        main = read(SOURCE / "MainActivity.java")
        self.assertIn("applyEntryState(false)", main)
        self.assertNotIn("askBiometrics", main)
        self.assertIn("EntryState.state(", main)
        state = read(SOURCE / "EntryState.java")
        self.assertIn("APPROVED_NEEDS_BIOMETRIC", state)
        self.assertIn("NO_HARDWARE", state)

    def test_apps_tab_stays_inside_the_configured_host(self):
        web = read(SOURCE / "WebTab.java")
        self.assertIn("uri.getHost()", web)
        self.assertIn("host.equals", web)
        self.assertNotIn("CookieManager", web)
        self.assertNotIn("authHost", web)
        self.assertNotIn("setHttpAuthUsernamePassword", web)
        self.assertNotIn("getPassword", web)
        main = read(SOURCE / "MainActivity.java")
        self.assertIn("Config.APPS_URL", main)
        self.assertNotIn("OPENCODE", main)


class BuildScriptTests(unittest.TestCase):
    def test_build_follows_the_suite_mold(self):
        text = read(APP / "build.py")
        self.assertIn("MIN_SDK = 29", text)
        self.assertIn("TARGET_SDK = 35", text)
        self.assertIn("from android_theme import copy as copy_theme", text)
        self.assertIn("copy_theme(res, src)", text)
        self.assertIn("brand_foreground(", text)
        self.assertIn("--min-sdk-version", text)
        self.assertIn("apksigner", text)
        self.assertNotIn("--ca", text)  # sem certificado do Redemoinho no APK
        self.assertNotIn("ca_file", text)
        self.assertIn("cache_dir()", text)  # build fora de /tmp

    def test_config_declares_the_api_and_single_artifact(self):
        config = json.loads(read(APP / "config.example.json"))
        self.assertEqual(config["app_name"], "Redemoinho")
        self.assertEqual(config["output"], "dist/redemoinho.apk")
        self.assertEqual(config["icon_svg"], "brand/redemoinho.svg")
        self.assertTrue((ROOT / config["icon_svg"]).is_file())
        self.assertTrue(config["api_url"].startswith("https://"))
        self.assertIn("api.", config["api_url"])
        self.assertTrue(config["apps_url"].startswith("https://apps."))
        self.assertNotIn("opencode_url", config)
        self.assertNotIn("auth_url", config)
        self.assertTrue(config["keystore_dir"].startswith("~/.config/"))

    def test_there_is_no_gradle_or_androidx_project(self):
        self.assertFalse((APP / "build.gradle").exists())
        self.assertFalse((APP / "gradle").exists())
        self.assertEqual(list(APP.glob("**/*.gradle")), [])


@unittest.skipIf(not (JAVAC and JAVA), "javac/java ausentes")
class JavaProbeTests(unittest.TestCase):
    """Compila as peças puras do app e roda sondas fora do Android."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="redemoinho-test-", dir=cache_dir())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def compile(self, name: str, files: list[Path]) -> Path:
        out = Path(self.tmp.name) / name
        out.mkdir(parents=True, exist_ok=True)
        subprocess.run([JAVAC, "-encoding", "UTF-8", "-d", str(out)] + [str(f) for f in files],
                       check=True, capture_output=True, text=True)
        return out

    def run_java(self, out: Path, main: str, *args: str) -> str:
        result = subprocess.run([JAVA, "-cp", str(out), f"{PACKAGE}.{main}", *args],
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_csr_is_pkcs10_and_the_api_ca_signs_it(self):
        out = self.compile("csr", [SOURCE / "Pem.java", SOURCE / "Csr.java",
                                   PROBES / "CsrProbe.java"])
        output = self.run_java(out, "CsrProbe")
        self.assertIn("-----BEGIN CERTIFICATE REQUEST-----", output)
        self.assertIn("SPKI:", output)
        if not HAVE_CRYPTO:
            self.skipTest("cryptography ausente")
        pem = output.split("SPKI:")[0].strip() + "\n"
        spki = output.split("SPKI:")[1].strip()
        csr = x509.load_pem_x509_csr(pem.encode())
        self.assertTrue(csr.is_signature_valid)
        self.assertEqual(csr.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value,
                         "celular-de-teste")
        encoded = csr.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        self.assertEqual(base64.b64encode(encoded).decode(), spki)

        csr_path = Path(self.tmp.name) / "celular.csr"
        csr_path.write_text(pem, encoding="utf-8")
        sys.path.insert(0, str(ROOT / "apps/redemoinho/backend"))
        import pki  # noqa: E402
        ca_dir = Path(self.tmp.name) / "ca"
        pki.init_ca(ca_dir, "senha-de-teste")
        certificate, _ = pki.sign_csr(ca_dir, csr_path, "senha-de-teste", days=1)
        self.assertEqual(
            certificate.public_key().public_bytes(
                serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo),
            encoded)

    @unittest.skipIf(not OPENSSL, "openssl ausente")
    def test_openssl_verifies_the_csr_itself(self):
        out = self.compile("csr2", [SOURCE / "Pem.java", SOURCE / "Csr.java",
                                    PROBES / "CsrProbe.java"])
        pem = self.run_java(out, "CsrProbe").split("SPKI:")[0].strip() + "\n"
        path = Path(self.tmp.name) / "probe.csr"
        path.write_text(pem, encoding="utf-8")
        verify = subprocess.run([OPENSSL, "req", "-in", str(path), "-verify", "-noout"],
                                capture_output=True, text=True)
        self.assertEqual(verify.returncode, 0, verify.stderr)
        subject = subprocess.run([OPENSSL, "req", "-in", str(path), "-subject", "-noout"],
                                 capture_output=True, text=True)
        self.assertIn("celular-de-teste", subject.stdout)

    def test_entry_state_machine_covers_each_step(self):
        out = self.compile("entry", [SOURCE / "EntryState.java",
                                     PROBES / "EntryStateProbe.java"])
        lines = dict(line.split(":", 1) for line in self.run_java(out, "EntryStateProbe")
                     .splitlines() if ":" in line)
        self.assertEqual(lines["CHECKING"], "CHECKING/NONE/false/false")
        self.assertEqual(lines["NO_CERT"], "NO_CERTIFICATE/ENROLL/false/true")
        self.assertEqual(lines["REQUESTING"], "REQUESTING/NONE/false/true")
        self.assertEqual(lines["PENDING"], "PENDING/CHECK/false/true")
        self.assertEqual(lines["REQUEST_ERROR"], "REQUEST_ERROR/RETRY/false/true")
        self.assertEqual(lines["REVOKED"], "REVOKED/REENROLL/false/true")
        self.assertEqual(lines["EXPIRED"], "EXPIRED/RENEW/false/true")
        self.assertEqual(lines["NEED_BIO"], "APPROVED_NEEDS_BIOMETRIC/ACTIVATE_BIOMETRIC/false/false")
        self.assertEqual(lines["NO_BIO"], "NO_BIOMETRIC/OPEN_SETTINGS/false/false")
        self.assertEqual(lines["NO_HARDWARE"], "NO_HARDWARE/ALERTS_ONLY/false/false")
        self.assertEqual(lines["READY"], "READY/OPEN_APP/true/false")
        self.assertEqual(lines["EXPIRING"], "EXPIRING/RENEW/true/false")

    @unittest.skipIf(not OPENSSL, "openssl ausente")
    def test_the_keystore_self_signed_certificate_is_not_enrollment(self):
        work = Path(self.tmp.name) / "issued"
        work.mkdir()

        def openssl(*args):
            subprocess.run([OPENSSL, *args], cwd=work, check=True, capture_output=True)

        new_key = ("-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes")
        openssl("req", "-x509", *new_key, "-keyout", "ca.key", "-out", "ca.pem", "-subj", "/CN=ca")
        openssl("req", "-x509", *new_key, "-keyout", "self.key", "-out", "self.pem", "-subj", "/CN=fake")
        openssl("req", *new_key, "-keyout", "leaf.key", "-out", "leaf.csr", "-subj", "/CN=celular")
        openssl("x509", "-req", "-in", "leaf.csr", "-CA", "ca.pem", "-CAkey", "ca.key",
                "-CAcreateserial", "-out", "leaf.pem", "-days", "1")
        out = self.compile("issued-classes", [SOURCE / "EntryState.java",
                                              PROBES / "IssuedProbe.java"])
        lines = self.run_java(out, "IssuedProbe", str(work / "self.pem"),
                              str(work / "leaf.pem")).split()
        self.assertEqual(lines, ["false", "false", "true"])

    def test_alert_level_maps_severity_and_state_to_a_color_role(self):
        out = self.compile("level", [SOURCE / "AlertLevel.java",
                                     PROBES / "AlertLevelProbe.java"])
        lines = dict(line.split(":", 1) for line in self.run_java(out, "AlertLevelProbe")
                     .splitlines() if ":" in line)
        self.assertEqual(lines["CRITICAL"], "bad")
        self.assertEqual(lines["WARNING"], "warn")
        self.assertEqual(lines["INFO"], "accent")
        self.assertEqual(lines["RESOLVED"], "muted")
        self.assertEqual(lines["ACKNOWLEDGED"], "warn")
        self.assertEqual(lines["UNKNOWN"], "muted")
        self.assertEqual(lines["NULL"], "muted")

    def test_envelope_roundtrip_and_tamper(self):
        out = self.compile("envelope", [SOURCE / "Envelope.java",
                                        PROBES / "EnvelopeProbe.java"])
        output = self.run_java(out, "EnvelopeProbe")
        self.assertIn("OPEN:{\"nonce\":\"abc\"}", output)
        self.assertIn("FRESH:true", output)
        self.assertIn("TAMPER:recusou", output)
        self.assertIn("AAD:recusou", output)
        sealed = output.split("SEALED:")[1].splitlines()[0]
        self.assertNotIn("nonce", sealed)

    def test_watch_reports_only_unseen_alert_ids(self):
        out = self.compile("watch", [SOURCE / "AlertWatch.java",
                                     PROBES / "AlertWatchProbe.java"])
        lines = dict(line.split(":", 1) for line in self.run_java(out, "AlertWatchProbe")
                     .splitlines() if ":" in line)
        self.assertEqual(lines["NEW"], "[c, a]")
        self.assertEqual(lines["EMPTY"], "[]")
        self.assertEqual(lines["DUP"], "[a, b]")
        self.assertEqual(lines["NULL"], "[a]")
        self.assertEqual(lines["SEEN_UNCHANGED"], "[]")
        self.assertEqual(lines["UNPRIMED"], "[]")
        self.assertEqual(lines["PRIMED"], "[c]")


@unittest.skipIf(not (JAVAC and JAVA and OPENSSL and HAVE_CRYPTO), "javac/openssl ausentes")
class MutualTlsTests(unittest.TestCase):
    """Handshake real: o servidor Python exige o certificado de aparelho e devolve o CN."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="redemoinho-tls-", dir=cache_dir())
        cls.dir = Path(cls.tmp.name)
        ca_key, cls.ca = cls.make_ca()
        cls.server_key, server = cls.make_leaf(
            "api.example.org", ca_key, cls.ca, server=True)
        cls.client_key, client = cls.make_leaf("celular-teste", ca_key, cls.ca, client=True)
        cls.write("ca.pem", cls.ca.public_bytes(serialization.Encoding.PEM))
        cls.write("server.pem", server.public_bytes(serialization.Encoding.PEM))
        cls.write("server.key", cls.server_key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))
        cls.write("client.pem", client.public_bytes(serialization.Encoding.PEM))
        cls.write("client.key", cls.client_key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))
        cls.p12 = cls.dir / "client.p12"
        subprocess.run([OPENSSL, "pkcs12", "-export", "-inkey", str(cls.dir / "client.key"),
                        "-in", str(cls.dir / "client.pem"), "-out", str(cls.p12),
                        "-passout", "pass:teste", "-name", "client"],
                       check=True, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def write(cls, name: str, data: bytes) -> Path:
        path = cls.dir / name
        path.write_bytes(data)
        return path

    @classmethod
    def make_ca(cls):
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Redemoinho CA Teste")])
        now = time.time()
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(_utc(now - 300)).not_valid_after(_utc(now + 86_400))
                .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
                .sign(key, hashes.SHA256()))
        return key, cert

    @classmethod
    def make_leaf(cls, common_name: str, ca_key, ca_cert, *, server=False, client=False):
        key = ec.generate_private_key(ec.SECP256R1())
        now = time.time()
        builder = (x509.CertificateBuilder()
                   .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)]))
                   .issuer_name(ca_cert.subject).public_key(key.public_key())
                   .serial_number(x509.random_serial_number())
                   .not_valid_before(_utc(now - 300)).not_valid_after(_utc(now + 86_400))
                   .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True))
        if server:
            builder = builder.add_extension(
                x509.SubjectAlternativeName([x509.DNSName("localhost"),
                                             x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
                critical=False)
            builder = builder.add_extension(
                x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        if client:
            builder = builder.add_extension(
                x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False)
        return key, builder.sign(ca_key, hashes.SHA256())

    def server_context(self) -> ssl.SSLContext:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.dir / "server.pem", self.dir / "server.key")
        context.verify_mode = ssl.CERT_REQUIRED
        context.load_verify_locations(cafile=str(self.dir / "ca.pem"))
        return context

    def serve(self, context: ssl.SSLContext) -> int:
        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]

        def accept():
            try:
                conn, _ = server.accept()
                try:
                    with context.wrap_socket(conn, server_side=True) as tls:
                        peer = tls.getpeercert()
                        fields = dict(x[0] for x in peer["subject"])
                        tls.sendall(("OK " + fields["commonName"]).encode())
                except (ssl.SSLError, OSError):
                    pass
            finally:
                server.close()

        threading.Thread(target=accept, daemon=True).start()
        return port

    def compile_probe(self) -> Path:
        out = self.dir / "classes"
        out.mkdir(exist_ok=True)
        subprocess.run([JAVAC, "-encoding", "UTF-8", "-d", str(out),
                        str(SOURCE / "Pem.java"), str(SOURCE / "Tls.java"),
                        str(PROBES / "TlsProbe.java")],
                       check=True, capture_output=True, text=True)
        return out

    def run_probe(self, out: Path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([JAVA, "-cp", str(out), f"{PACKAGE}.TlsProbe", *args],
                              capture_output=True, text=True, timeout=120)

    def test_handshake_presents_the_device_certificate(self):
        out = self.compile_probe()
        port = self.serve(self.server_context())
        result = self.run_probe(out, str(self.p12), "teste", "client",
                                str(self.dir / "ca.pem"), "127.0.0.1", str(port))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PEER:OK celular-teste", result.stdout)

    def test_without_the_device_certificate_the_handshake_fails(self):
        out = self.compile_probe()
        port = self.serve(self.server_context())
        result = self.run_probe(out, "-", "-", "-", str(self.dir / "ca.pem"),
                                "127.0.0.1", str(port))
        self.assertNotEqual(result.returncode, 0)


def _utc(seconds: float):
    return dt.datetime.fromtimestamp(seconds, dt.timezone.utc)


if __name__ == "__main__":
    unittest.main()
