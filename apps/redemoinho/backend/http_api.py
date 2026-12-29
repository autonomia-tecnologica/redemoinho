#!/usr/bin/env python3
"""API do Redemoinho: monitoramento, histórico de alertas, heartbeat dos agentes e enrollment.

Dois modos, escolhidos por `REDEMOINHO_API_TRUST_PROXY`:

- direto (padrão, teste/local): o serviço fala TLS na tailnet (`http.server` +
  `ssl`) e verifica o certificado de aparelho no handshake;
- atrás do Caddy do NAS (`arch-135`): o Caddy termina o mTLS e repassa o
  certificado do aparelho em loopback, num cabeçalho (`REDEMOINHO_API_PROXY_HEADER`).
  A API só confia nesse cabeçalho quando a conexão vem de 127.0.0.1 e ainda
  confere cadeia, validade e revogação do certificado repassado.

Rotas (o certificado de aparelho é exigido em toda rota, menos o enrollment; o
certificado de agente só publica heartbeat e não lê nada):

    GET  /api/status                      aparelho
    GET  /api/netmap                      aparelho
    GET  /api/alerts?limit=N              aparelho
    POST /api/heartbeat                   agente (CN redemoinho-agent-<máquina>, heartbeat.py)
    POST /api/enroll                      sem certificado (nonce de uso único)
    GET  /api/enroll                      admin (pedidos pendentes)
    GET  /api/enroll/<nonce>              sem certificado (o nonce é a capacidade)
    POST /api/enroll/<nonce>/approve      admin
    /api/auth/*, POST /api/reminders      login da CLI e o que a concessão permite (auth_routes.py)

No modo direto a cadeia e a validade são do `ssl` (`CERT_OPTIONAL`, para o
enrollment passar sem certificado). No modo proxy a API valida o certificado
com a CA local e usa `cryptography` (import tardio, só nesse modo). A revogação
é a lista local `revoked.txt` da CA, relida quando muda; arquivo ilegível falha
fechado. Beszel e ntfy são lidos só daqui: o cliente nunca recebe endpoint,
token nem payload cru. O histórico fica em SQLite (store.py).

Contrato e deploy em docs/ansible/vps/host/api.md e docs/ansible/nas.md.
"""

from __future__ import annotations

import base64
import binascii
import datetime as dt
import ipaddress
import json
import re
import socket
import ssl
import sys
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

from auth_routes import AuthRoutes
from config import Config
from csr import PEM_CSR_RE, csr_common_names
from heartbeat import Publisher, Watcher, agent_host, clean_state, is_agent
from house_status import house_items
from limit import RateLimiter
from log import log
from map_layers import build as build_map, read as read_json
from netmap import Limits, Netmap, NetmapError, snapshot_with_sources
from proxy import ProxyCertificateError, load_proxy_certificate, loopback
from revocation import RevocationError, Revocations
from session import Auth
from store import EnrollmentExists, Store
from upstream import AlertSource, MetricsSource, UpstreamError

MAX_BODY = 64 * 1024
MAX_TEXT = 4096
NONCE_RE = re.compile(r"^[A-Za-z0-9_-]{16,128}$")
DEVICE_RE = re.compile(r"^[\w .:@/-]{1,64}$", re.UNICODE)
PEM_CERT_RE = re.compile(r"-----BEGIN CERTIFICATE-----\s*(.+?)\s*-----END CERTIFICATE-----", re.S)
ALERT_LIMIT_DEFAULT = 50
ALERT_LIMIT_MAX = 200
BUS_STALE_S = 300.0


# ------------------------------------------------------------------ aplicação


@dataclass(frozen=True)
class Device:
    common_name: str
    serial: int


class App:
    """Estado da API: banco, revogação e as duas fontes externas."""

    def __init__(self, config: Config):
        self.config = config
        self.store = Store(config.data_dir / "redemoinho.sqlite3")
        self.store.init()
        self.revocations = Revocations(config.revoked_file)
        self.alerts_source = AlertSource(
            config.ntfy_url, config.ntfy_token, config.ntfy_topic, config.timeout
        )
        self.metrics = MetricsSource(
            config.beszel_url, config.beszel_token, config.nas_system, config.timeout
        )
        self.limiter = RateLimiter(config.enroll_per_minute)
        self.login_limiter = RateLimiter(config.enroll_per_minute)
        self.auth = Auth(config.oidc_issuer, config.oidc_client_id, config.oidc_client_secret,
                         config.public_url, config.admin_group, config.timeout)
        self.netmap = Netmap(config.netmap_file, Limits(
            config.netmap_fresh_s, config.netmap_stale_warn_s, config.netmap_stale_hard_s,
            config.netmap_latency_warn_ms, config.netmap_loss_warn_pct,
            config.netmap_loss_bad_pct))
        self._ingest_lock = threading.Lock()
        self.bus_ok_at: float | None = None  # último ingest bem-sucedido do ntfy (epoch)
        self.started = time.time()
        self.watcher = Watcher(
            self.store,
            Publisher(config.ntfy_url, config.ntfy_publish_token, config.ntfy_topic, config.timeout),
            config.agents, config.heartbeat_max_s, log,
        )

    def ingest(self) -> int:
        """Traz o que o ntfy ainda tem e grava no SQLite (dedup pelo id)."""
        with self._ingest_lock:
            alerts = self.alerts_source.fetch(self.config.ntfy_since)
            added = sum(1 for alert in alerts if self.store.add_alert(alert))
            self.store.prune_alerts(self.config.alert_retention_days)
            return added

    def ingest_safe(self) -> int:
        try:
            added = self.ingest()
        except UpstreamError as exc:
            log(f"ntfy indisponível: {exc}")
            return 0
        self.bus_ok_at = time.time()
        return added

    def bus_state(self) -> str:
        """ntfy da central (sec-097): `stale` quando a leitura falha há mais de 5 min."""
        if not self.config.ntfy_url:
            return "unknown"
        if self.bus_ok_at is None:  # nunca leu: conta do start, sem alarme no boot
            return "stale" if time.time() - self.started > BUS_STALE_S else "unknown"
        return "ok" if time.time() - self.bus_ok_at <= BUS_STALE_S else "stale"

    def is_revoked(self, serial: int) -> bool:
        try:
            return self.revocations.is_revoked(serial)
        except RevocationError as exc:
            log(str(exc))
            return True

    def status(self) -> dict:
        services = [{"name": "api", "state": "up"}]
        # A API roda no proprio servidor da casa: se ela responde, ele esta no ar. O hub so detalha.
        nas = "up"
        try:
            metrics = self.metrics.status()
        except UpstreamError as exc:
            log(f"beszel indisponível: {exc}")
        else:
            nas = metrics["nas"]
            services.extend(metrics["services"])
        data, now = self.config.data_dir, time.time()
        services.extend(house_items(data / "house.json", now))
        hosts = self.watcher.snapshot()
        return {
            "map": build_map(read_json(data / "house.json"), hosts, read_json(data / "model.json"), now),
            "nas": nas,
            "services": services,
            "hosts": hosts,
            "updated_at": utc_now(),
        }

    def alerts(self, limit: int) -> list[dict]:
        self.ingest_safe()
        return self.store.alerts(limit)

    def netmap_snapshot(self) -> dict:
        """Grafo com estado vivo; a falta de uma fonte vira `unknown`, nunca `ok`."""
        return snapshot_with_sources(self.netmap, self.metrics, self.alerts_source,
                                     self.config.ntfy_since, log)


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

    class Handler(AuthRoutes, BaseHTTPRequestHandler):
        server_version = "redemoinho-api/0.1"
        sys_version = ""
        protocol_version = "HTTP/1.1"
        _handshake_ok = False
        api = app

        def setup(self) -> None:  # handshake na thread desta conexão, não no accept
            super().setup()
            self.connection.settimeout(config.timeout)
            if config.trust_proxy:
                self._handshake_ok = True
                return
            try:
                self.connection.do_handshake()
            except (ssl.SSLError, OSError) as exc:
                log(f"handshake recusado: {type(exc).__name__}: {exc}")
                self.close_connection = True
                self._drain_refused()
                return
            self.connection.settimeout(self.timeout)
            self._handshake_ok = True

        def _drain_refused(self) -> None:
            """Lê o que o recusado ainda envia: fechar com bytes por ler manda reset e apaga o alerta TLS."""
            deadline = time.monotonic() + 2
            try:
                socket.socket.shutdown(self.connection, socket.SHUT_WR)
                self.connection.settimeout(0.5)
                for _ in range(64):
                    if time.monotonic() > deadline or not socket.socket.recv(self.connection, 4096):
                        break
            except OSError:
                pass

        def handle(self) -> None:
            if self._handshake_ok:
                super().handle()

        # ---------------------------------------------------------- rotas

        def do_GET(self) -> None:  # noqa: N802 (nome exigido pelo http.server)
            path = urlsplit(self.path).path
            if path == "/api/status":
                self._route_device(self._status)
            elif path == "/api/netmap":
                self._route_device(self._netmap)
            elif path == "/api/alerts":
                self._route_device(self._alerts)
            elif path == "/api/enroll":
                self._route_admin(self._enroll_pending, path)
            elif path.startswith("/api/enroll/"):
                self._route_enrollment_get(path)
            elif path == "/api/auth/start":
                self._auth_start()
            elif path == "/api/auth/callback":
                self._auth_callback()
            elif path == "/api/auth/session":
                self._route_grant(self._auth_session)
            else:
                self._send(404, {"error": "não encontrado"})

        def do_POST(self) -> None:  # noqa: N802
            path = urlsplit(self.path).path
            if path == "/api/enroll":
                self._enroll_create()
            elif path == "/api/heartbeat":
                self._heartbeat()
            elif path.startswith("/api/enroll/") and path.endswith("/approve"):
                self._route_admin(self._enroll_approve, path)
            elif path == "/api/auth/token":
                self._route_admin(self._auth_token, path)
            elif path == "/api/auth/logout":
                self._route_grant(self._auth_logout)
            elif path == "/api/reminders":
                self._route_grant(self._reminder_add)
            else:
                self._send(404, {"error": "não encontrado"})

        # ---------------------------------------------------------- utilidades

        def _peer(self) -> dict:
            if config.trust_proxy:
                return {}
            return self.connection.getpeercert() or {}

        def _client_ip(self) -> str:
            """IP do aparelho: remoto no modo direto; cabeçalho do Caddy no modo proxy.

            Só o loopback é confiável para o cabeçalho; um valor inválido cai no
            remoto, então o limite de enrollment nunca some.
            """
            remote = self.client_address[0]
            if not config.trust_proxy or not loopback(remote):
                return remote
            value = (self.headers.get(config.proxy_client_ip_header) or "").strip()
            if not value:
                return remote
            try:
                return str(ipaddress.ip_address(value))
            except ValueError:
                return remote

        def _proxy_device(self) -> Device | None:
            """Cabeçalho do Caddy em loopback: reconfere cadeia, validade e revogação."""
            remote = self.client_address[0]
            if not loopback(remote):
                log(f"cabeçalho {config.proxy_header!r} recusado de {remote}")
                self._send(401, {"error": "proxy não confiável"})
                return None
            encoded = self.headers.get(config.proxy_header)
            if not encoded:
                self._send(401, {"error": "certificado de aparelho obrigatório"})
                return None
            try:
                name, serial = load_proxy_certificate(encoded, config.ca_file)
            except ProxyCertificateError as exc:
                log(f"certificado do proxy recusado: {exc}")
                self._send(401, {"error": "certificado de aparelho inválido"})
                return None
            if not serial:  # defensivo: sem série não há como checar revogação
                log("certificado do proxy sem série válida")
                self._send(401, {"error": "certificado sem série válida"})
                return None
            if app.is_revoked(serial):
                log(f"certificado revogado série {serial:X}")
                self._send(401, {"error": "certificado revogado"})
                return None
            return Device(name, serial)

        def _device(self) -> Device | None:
            """Certificado do aparelho, do handshake TLS ou do cabeçalho do Caddy."""
            if config.trust_proxy:
                return self._proxy_device()
            peer = self._peer()
            if not peer:
                self._send(401, {"error": "certificado de aparelho obrigatório"})
                return None
            serial = peer_serial(peer)
            if not serial:  # ausente, ilegível ou zero: não dá para checar revogação
                log("certificado de aparelho sem série válida")
                self._send(401, {"error": "certificado sem série válida"})
                return None
            if app.is_revoked(serial):
                log(f"certificado revogado série {serial:X}")
                self._send(401, {"error": "certificado revogado"})
                return None
            return Device(common_name(peer), serial)

        def _route_device(self, action) -> None:
            device = self._device()
            if device is None:
                return
            if is_agent(device.common_name):  # agente só publica (sec-096)
                log(f"leitura negada para o agente {device.common_name!r}")
                self._send(403, {"error": "certificado de agente só publica heartbeat"})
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

        def _netmap(self) -> None:
            try:
                document = app.netmap_snapshot()
            except NetmapError as exc:
                log(f"mapa indisponível: {exc}")
                self._send(503, {"error": "mapa indisponível"})
                return
            self._send(200, document)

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
            alerts = app.alerts(limit)
            self._send(200, {"alerts": alerts, "bus": app.bus_state()})

        def _heartbeat(self) -> None:
            """A máquina vem do CN do certificado; o corpo só traz estado validado."""
            device = self._device()
            if device is None:
                return
            host = agent_host(device.common_name)
            if host is None:
                log(f"heartbeat negado para CN {device.common_name!r}")
                self._send(403, {"error": "heartbeat exige certificado de agente"})
                return
            document = self._read_json()
            if document is None:
                return
            try:
                state = clean_state(document)
            except ValueError as exc:
                self._send(400, {"error": str(exc)})
                return
            app.watcher.record(host, state)
            self._send(200, {"host": host, "state": "ok"})

        # ---------------------------------------------------------- enrollment

        def _enroll_create(self) -> None:
            client = self._client_ip()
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
            if any(is_agent(name) for name in common_names):
                log("enrollment recusado: CSR pede CN de agente")
                self._send(400, {"error": "csr não pode pedir CN de agente"})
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

        def _enroll_pending(self, path: str, device: Device) -> None:
            app.store.prune_enrollments()
            self._send(200, {"pending": app.store.pending_enrollments()})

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
    """Servidor da API: TLS direto (padrão) ou HTTP em loopback atrás do Caddy.

    No modo proxy o bind tem de ser loopback: o cabeçalho com o certificado só é
    confiável quando quem conecta é o Caddy no próprio NAS.
    """
    if config.trust_proxy and not loopback(config.bind):
        raise ValueError(f"REDEMOINHO_API_TRUST_PROXY exige bind em loopback, não {config.bind!r}")
    app = App(config)
    server = ThreadingHTTPServer((config.bind, config.port), make_handler(app))
    server.daemon_threads = True
    if not config.trust_proxy:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(str(config.tls_cert), str(config.tls_key))
        context.load_verify_locations(cafile=str(config.ca_file))
        context.verify_mode = ssl.CERT_OPTIONAL
        server.socket = context.wrap_socket(server.socket, server_side=True,
                                            do_handshake_on_connect=False)
    return server, app
