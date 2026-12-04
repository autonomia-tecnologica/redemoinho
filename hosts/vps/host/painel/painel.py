#!/usr/bin/env python3
"""API do painel na VPS: monitoramento, histórico de alertas e enrollment.

Só biblioteca padrão. O serviço fala TLS direto na tailnet (`http.server` + `ssl`)
e verifica o certificado de aparelho em toda rota, menos o enrollment:

    GET  /api/status                      mTLS
    GET  /api/alerts?limit=N              mTLS
    POST /api/enroll                      sem certificado (nonce de uso único)
    GET  /api/enroll/<nonce>              sem certificado (o nonce é a capacidade)
    POST /api/enroll/<nonce>/approve      mTLS de admin

A cadeia, a validade e o `clientAuth` são verificados pelo `ssl` no handshake
(`CERT_OPTIONAL`, para o enrollment passar sem certificado). A revogação é a
lista local `revoked.txt` da CA, relida quando muda; arquivo ilegível falha
fechado. Beszel e ntfy são lidos só daqui: o cliente nunca recebe endpoint,
token nem payload cru. O histórico fica em SQLite (store.py).

Contrato completo e deploy em README.md.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import datetime as dt
import json
import os
import re
import ssl
import sys
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from csr import PEM_CSR_RE, csr_common_names
from limite import RateLimiter
from store import EnrollmentExists, Store
from upstream import AlertSource, MetricsSource, UpstreamError

MAX_BODY = 64 * 1024
MAX_TEXT = 4096
NONCE_RE = re.compile(r"^[A-Za-z0-9_-]{16,128}$")
DEVICE_RE = re.compile(r"^[\w .:@/-]{1,64}$", re.UNICODE)
PEM_CERT_RE = re.compile(r"-----BEGIN CERTIFICATE-----\s*(.+?)\s*-----END CERTIFICATE-----", re.S)
REVOKED_RE = re.compile(r"^[0-9A-Fa-f]+$")
ALERT_LIMIT_DEFAULT = 50
ALERT_LIMIT_MAX = 200


def log(message: str) -> None:
    print(f"painel: {message}", file=sys.stderr, flush=True)


# ------------------------------------------------------------------ configuração


@dataclass
class Config:
    tls_cert: Path = Path("/certs/server.pem")
    tls_key: Path = Path("/certs/server.key")
    ca_file: Path = Path("/certs/ca.pem")
    revoked_file: Path = Path("/certs/revoked.txt")
    data_dir: Path = Path("/data")
    bind: str = "127.0.0.1"
    port: int = 8710
    admin_cn: str = "painel-admin"
    beszel_url: str = ""
    beszel_token: str = ""
    nas_system: str = "nas"
    ntfy_url: str = ""
    ntfy_token: str = ""
    ntfy_topic: str = "alerts"
    ntfy_since: str = "24h"
    alert_retention_days: int = 30
    enroll_per_minute: int = 10
    enroll_pending_max: int = 100
    poll_seconds: int = 60
    timeout: float = 5.0

    @classmethod
    def from_env(cls, environ: dict[str, str] | None = None) -> "Config":
        env = os.environ if environ is None else environ

        def text(name: str, default: str = "") -> str:
            return env.get(name, default).strip()

        def number(name: str, default, cast):
            raw = text(name)
            if not raw:
                return default
            try:
                return cast(raw)
            except ValueError as exc:
                raise SystemExit(f"painel: {name} inválido: {raw!r}") from exc

        return cls(
            tls_cert=Path(text("PAINEL_TLS_CERT", "/certs/server.pem")),
            tls_key=Path(text("PAINEL_TLS_KEY", "/certs/server.key")),
            ca_file=Path(text("PAINEL_CA", "/certs/ca.pem")),
            revoked_file=Path(text("PAINEL_REVOKED", "/certs/revoked.txt")),
            data_dir=Path(text("PAINEL_DATA", "/data")),
            bind=text("PAINEL_BIND", "127.0.0.1"),
            port=number("PAINEL_PORT", 8710, int),
            admin_cn=text("PAINEL_ADMIN_CN", "painel-admin"),
            beszel_url=text("PAINEL_BESZEL_URL"),
            beszel_token=text("PAINEL_BESZEL_TOKEN"),
            nas_system=text("PAINEL_NAS_SYSTEM", "nas"),
            ntfy_url=text("PAINEL_NTFY_URL"),
            ntfy_token=text("PAINEL_NTFY_TOKEN"),
            ntfy_topic=text("PAINEL_NTFY_TOPIC", "alerts"),
            ntfy_since=text("PAINEL_NTFY_SINCE", "24h"),
            alert_retention_days=number("PAINEL_ALERT_RETENTION_DAYS", 30, int),
            enroll_per_minute=number("PAINEL_ENROLL_PER_MINUTE", 10, int),
            enroll_pending_max=number("PAINEL_ENROLL_PENDING_MAX", 100, int),
            poll_seconds=number("PAINEL_POLL_SECONDS", 60, int),
            timeout=number("PAINEL_TIMEOUT", 5.0, float),
        )


# ------------------------------------------------------------------ revogação


class RevocationError(Exception):
    """Lista de revogação ilegível: a API recusa em vez de aceitar."""


class Revocations:
    """`revoked.txt` da CA do painel, relido quando `mtime`/tamanho mudam."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._stamp: tuple[int, int] | None = None
        self._serials: set[int] = set()
        self._lock = threading.Lock()

    def serials(self) -> set[int]:
        try:
            stat = self.path.stat()
        except FileNotFoundError:
            return set()
        except OSError as exc:
            raise RevocationError(f"não consegui ler {self.path}: {exc.strerror}") from exc
        stamp = (stat.st_mtime_ns, stat.st_size)
        with self._lock:
            if stamp == self._stamp:
                return self._serials
            try:
                lines = self.path.read_text(encoding="utf-8").splitlines()
            except OSError as exc:
                raise RevocationError(f"não consegui ler {self.path}: {exc.strerror}") from exc
            serials: set[int] = set()
            for line in lines:
                value = line.strip()
                if not value or value.startswith("#"):
                    continue
                if not REVOKED_RE.match(value):
                    raise RevocationError(f"série inválida em {self.path}: {value!r}")
                serials.add(int(value, 16))
            self._stamp = stamp
            self._serials = serials
            return serials

    def is_revoked(self, serial: int) -> bool:
        try:
            return serial in self.serials()
        except RevocationError as exc:
            log(str(exc))
            return True


# ------------------------------------------------------------------ aplicação


@dataclass(frozen=True)
class Device:
    common_name: str
    serial: int


class App:
    """Estado da API: banco, revogação e as duas fontes externas."""

    def __init__(self, config: Config):
        self.config = config
        self.store = Store(config.data_dir / "painel.sqlite3")
        self.store.init()
        self.revocations = Revocations(config.revoked_file)
        self.alerts_source = AlertSource(
            config.ntfy_url, config.ntfy_token, config.ntfy_topic, config.timeout
        )
        self.metrics = MetricsSource(
            config.beszel_url, config.beszel_token, config.nas_system, config.timeout
        )
        self.limiter = RateLimiter(config.enroll_per_minute)
        self._ingest_lock = threading.Lock()

    def ingest(self) -> int:
        """Traz o que o ntfy ainda tem e grava no SQLite (dedup pelo id)."""
        with self._ingest_lock:
            alerts = self.alerts_source.fetch(self.config.ntfy_since)
            added = sum(1 for alert in alerts if self.store.add_alert(alert))
            self.store.prune_alerts(self.config.alert_retention_days)
            return added

    def ingest_safe(self) -> int:
        try:
            return self.ingest()
        except UpstreamError as exc:
            log(f"ntfy indisponível: {exc}")
            return 0

    def status(self) -> dict:
        services = [{"name": "painel", "state": "up"}]
        nas = "down"
        try:
            metrics = self.metrics.status()
        except UpstreamError as exc:
            log(f"beszel indisponível: {exc}")
        else:
            nas = metrics["nas"]
            services.extend(metrics["services"])
        return {
            "nas": nas,
            "services": services,
            "updated_at": utc_now(),
        }

    def alerts(self, limit: int) -> list[dict]:
        self.ingest_safe()
        return self.store.alerts(limit)


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def common_name(peer: dict) -> str:
    for entry in peer.get("subject") or ():
        for key, value in entry:
            if key == "commonName":
                return str(value)
    return ""


def peer_serial(peer: dict) -> int:
    try:
        return int(peer.get("serialNumber") or "0", 16)
    except (TypeError, ValueError):
        return 0


# ------------------------------------------------------------------ HTTP


def _pem_body(text: object, pattern: re.Pattern[str], limit: int = MAX_TEXT) -> bool:
    """Confere só a forma do PEM (a API não emite nem interpreta certificado)."""
    if not isinstance(text, str) or len(text) > limit:
        return False
    match = pattern.search(text)
    if not match:
        return False
    try:
        raw = base64.b64decode("".join(match.group(1).split()), validate=True)
    except (binascii.Error, ValueError):
        return False
    return bool(raw)


def make_handler(app: App):
    config = app.config

    class Handler(BaseHTTPRequestHandler):
        server_version = "painel/0.1"
        sys_version = ""
        protocol_version = "HTTP/1.1"
        _handshake_ok = False

        def setup(self) -> None:  # handshake na thread desta conexão, não no accept
            super().setup()
            self.connection.settimeout(config.timeout)
            try:
                self.connection.do_handshake()
            except (ssl.SSLError, OSError) as exc:
                log(f"handshake recusado: {type(exc).__name__}")
                self.close_connection = True
                return
            self.connection.settimeout(self.timeout)
            self._handshake_ok = True

        def handle(self) -> None:
            if self._handshake_ok:
                super().handle()

        # ---------------------------------------------------------- rotas

        def do_GET(self) -> None:  # noqa: N802 (nome exigido pelo http.server)
            path = urlsplit(self.path).path
            if path == "/api/status":
                self._route_device(self._status)
            elif path == "/api/alerts":
                self._route_device(self._alerts)
            elif path.startswith("/api/enroll/"):
                self._route_enrollment_get(path)
            else:
                self._send(404, {"error": "não encontrado"})

        def do_POST(self) -> None:  # noqa: N802
            path = urlsplit(self.path).path
            if path == "/api/enroll":
                self._enroll_create()
            elif path.startswith("/api/enroll/") and path.endswith("/approve"):
                self._route_admin(self._enroll_approve, path)
            else:
                self._send(404, {"error": "não encontrado"})

        # ---------------------------------------------------------- utilidades

        def _peer(self) -> dict:
            return self.connection.getpeercert() or {}

        def _device(self) -> Device | None:
            """Certificado do aparelho: presença e revogação; cadeia e data são do ssl."""
            peer = self._peer()
            if not peer:
                self._send(401, {"error": "certificado de aparelho obrigatório"})
                return None
            serial = peer_serial(peer)
            if not serial:  # ausente, ilegível ou zero: não dá para checar revogação
                log("certificado de aparelho sem série válida")
                self._send(401, {"error": "certificado sem série válida"})
                return None
            if app.revocations.is_revoked(serial):
                log(f"certificado revogado série {serial:X}")
                self._send(401, {"error": "certificado revogado"})
                return None
            return Device(common_name(peer), serial)

        def _route_device(self, action) -> None:
            if self._device() is None:
                return
            action()

        def _route_admin(self, action, path: str) -> None:
            device = self._device()
            if device is None:
                return
            if device.common_name != config.admin_cn:
                log(f"admin negado para CN {device.common_name!r}")
                self._send(403, {"error": "aprovação exige certificado de admin"})
                return
            action(path, device)

        def _send(self, status: int, document: dict) -> None:
            data = json.dumps(document, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            self.wfile.write(data)

        def _read_json(self) -> dict | None:
            raw_length = self.headers.get("Content-Length")
            if raw_length is None:
                self._send(411, {"error": "corpo sem Content-Length"})
                return None
            try:
                length = int(raw_length)
            except ValueError:
                self._send(400, {"error": "Content-Length inválido"})
                return None
            if length < 0 or length > MAX_BODY:
                self._send(413, {"error": "corpo grande demais"})
                return None
            raw = self.rfile.read(length)
            try:
                document = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                self._send(400, {"error": "corpo precisa ser JSON"})
                return None
            if not isinstance(document, dict):
                self._send(400, {"error": "corpo precisa ser um objeto JSON"})
                return None
            return document

        # ---------------------------------------------------------- respostas

        def _status(self) -> None:
            self._send(200, app.status())

        def _alerts(self) -> None:
            query = urlsplit(self.path).query
            limit = ALERT_LIMIT_DEFAULT
            for part in query.split("&"):
                if part.startswith("limit="):
                    try:
                        limit = int(part.split("=", 1)[1])
                    except ValueError:
                        self._send(400, {"error": "limit precisa ser inteiro"})
                        return
            if limit < 1 or limit > ALERT_LIMIT_MAX:
                self._send(400, {"error": f"limit entre 1 e {ALERT_LIMIT_MAX}"})
                return
            self._send(200, {"alerts": app.alerts(limit)})

        # ---------------------------------------------------------- enrollment

        def _enroll_create(self) -> None:
            client = self.client_address[0]
            if not app.limiter.allow(client):
                self._send(429, {"error": "muitos pedidos de enrollment"})
                return
            document = self._read_json()
            if document is None:
                return
            nonce = document.get("nonce")
            device = document.get("device")
            csr = document.get("csr")
            if not isinstance(nonce, str) or not NONCE_RE.match(nonce):
                self._send(400, {"error": "nonce inválido (16 a 128 caracteres A-Z a-z 0-9 _ -)"})
                return
            if not isinstance(device, str) or not DEVICE_RE.match(device.strip()):
                self._send(400, {"error": "device inválido (1 a 64 caracteres)"})
                return
            if not _pem_body(csr, PEM_CSR_RE):
                self._send(400, {"error": "csr precisa ser um CSR PKCS#10 em PEM"})
                return
            try:
                common_names = csr_common_names(csr)
            except ValueError:
                self._send(400, {"error": "csr precisa ser um CSR PKCS#10 em PEM"})
                return
            if config.admin_cn in common_names:
                log("enrollment recusado: CSR pede o CN de admin")
                self._send(400, {"error": "csr não pode pedir o CN de admin"})
                return
            app.store.prune_enrollments()
            if app.store.count_pending() >= config.enroll_pending_max:
                self._send(429, {"error": "muitos pedidos de enrollment pendentes"})
                return
            try:
                app.store.create_enrollment(nonce, device.strip(), csr)
            except EnrollmentExists:
                self._send(409, {"error": "nonce já usado"})
                return
            except Exception as exc:
                log(f"falha ao gravar enrollment: {exc}")
                self._send(500, {"error": "falha ao gravar o pedido"})
                return
            self._send(201, {"state": "pending"})

        def _route_enrollment_get(self, path: str) -> None:
            nonce = unquote(path[len("/api/enroll/"):]).strip("/")
            if not NONCE_RE.match(nonce):
                self._send(404, {"error": "não encontrado"})
                return
            row = app.store.enrollment(nonce)
            if row is None:
                self._send(404, {"error": "não encontrado"})
                return
            certificate = row["certificate"] if row["state"] == "approved" else None
            self._send(200, {"state": row["state"], "certificate": certificate})

        def _enroll_approve(self, path: str, device: Device) -> None:
            nonce = unquote(path[len("/api/enroll/"):-len("/approve")]).strip("/")
            if not NONCE_RE.match(nonce):
                self._send(404, {"error": "não encontrado"})
                return
            row = app.store.enrollment(nonce)
            if row is None:
                self._send(404, {"error": "não encontrado"})
                return
            document = self._read_json()
            if document is None:
                return
            if document.get("denied") is True:
                state, certificate = "denied", None
            else:
                certificate = document.get("certificate")
                if not _pem_body(certificate, PEM_CERT_RE):
                    self._send(400, {"error": "certificate precisa ser um certificado X.509 em PEM"})
                    return
                state = "approved"
            if not app.store.decide_enrollment(nonce, state, certificate, device.common_name):
                self._send(409, {"error": "pedido já decidido"})
                return
            log(f"enrollment {state} para {row['device']!r} por {device.common_name!r}")
            self._send(200, {"state": state})

        def log_message(self, fmt: str, *args) -> None:  # log sem query nem corpo
            path = urlsplit(self.path).path
            peer = self._peer()
            who = common_name(peer) or "-"
            log(f"{self.command} {path} {args[1] if len(args) > 1 else '-'} {who}")

    return Handler


# ------------------------------------------------------------------ servidor


def build_server(config: Config) -> tuple[ThreadingHTTPServer, App]:
    """Servidor TLS com verificação de cliente; `CERT_OPTIONAL` libera o enrollment."""
    app = App(config)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(str(config.tls_cert), str(config.tls_key))
    context.load_verify_locations(cafile=str(config.ca_file))
    context.verify_mode = ssl.CERT_OPTIONAL
    server = ThreadingHTTPServer((config.bind, config.port), make_handler(app))
    server.daemon_threads = True
    server.socket = context.wrap_socket(server.socket, server_side=True,
                                        do_handshake_on_connect=False)
    return server, app


def _poller(app: App, stop: threading.Event) -> None:
    interval = max(1, app.config.poll_seconds)
    app.ingest_safe()
    while not stop.wait(interval):
        app.ingest_safe()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="API do painel")
    parser.add_argument("--bind", help="IP de escuta (padrão: PAINEL_BIND ou 127.0.0.1)")
    parser.add_argument("--port", type=int, help="porta (padrão: PAINEL_PORT ou 8710)")
    parser.add_argument("--tls-cert", type=Path, help="certificado TLS do servidor")
    parser.add_argument("--tls-key", type=Path, help="chave TLS do servidor")
    parser.add_argument("--ca", type=Path, help="CA que assina os aparelhos")
    parser.add_argument("--revoked", type=Path, help="lista de séries revogadas")
    parser.add_argument("--data", type=Path, help="pasta do SQLite")
    args = parser.parse_args(argv)

    config = Config.from_env()
    if args.bind:
        config.bind = args.bind
    if args.port is not None:
        config.port = args.port
    if args.tls_cert:
        config.tls_cert = args.tls_cert
    if args.tls_key:
        config.tls_key = args.tls_key
    if args.ca:
        config.ca_file = args.ca
    if args.revoked:
        config.revoked_file = args.revoked
    if args.data:
        config.data_dir = args.data

    try:
        server, app = build_server(config)
    except (OSError, ssl.SSLError, ValueError) as exc:
        log(f"não subi: {exc}")
        return 2
    stop = threading.Event()
    if config.poll_seconds > 0 and config.ntfy_url:
        threading.Thread(target=_poller, args=(app, stop), daemon=True).start()
    host, port = server.server_address[:2]
    print(f"listening={host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
