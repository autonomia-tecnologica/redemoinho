#!/usr/bin/env python3
"""Configuration of the Redemoinho API, read from the environment (env_file outside the repo).

`http_api.py` re-exports `Config`; tokens live only here and in the process memory.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from csr import ADMIN_CN
from heartbeat import HEARTBEAT_MAX_DEFAULT, parse_hosts
from proxy import PROXY_CLIENT_IP_HEADER_DEFAULT, PROXY_HEADER_DEFAULT


def _flag(raw: str) -> bool:
    return raw.strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Config:
    tls_cert: Path = Path("/certs/server.pem")
    tls_key: Path = Path("/certs/server.key")
    ca_file: Path = Path("/certs/ca.pem")
    revoked_file: Path = Path("/certs/revoked.txt")
    data_dir: Path = Path("/data")
    bind: str = "127.0.0.1"
    port: int = 8710
    trust_proxy: bool = False
    proxy_header: str = PROXY_HEADER_DEFAULT
    proxy_client_ip_header: str = PROXY_CLIENT_IP_HEADER_DEFAULT
    admin_cn: str = ADMIN_CN
    beszel_url: str = ""
    beszel_token: str = ""
    nas_system: str = "nas"
    ntfy_url: str = ""
    ntfy_token: str = ""
    ntfy_topic: str = "alerts"
    ntfy_since: str = "24h"
    alert_retention_days: int = 30
    netmap_file: Path = Path("/data/netmap.json")
    netmap_fresh_s: float = 120.0
    netmap_stale_warn_s: float = 300.0
    netmap_stale_hard_s: float = 900.0
    netmap_latency_warn_ms: float = 150.0
    netmap_loss_warn_pct: float = 1.0
    netmap_loss_bad_pct: float = 50.0
    enroll_per_minute: int = 10
    enroll_pending_max: int = 100
    poll_seconds: int = 60
    timeout: float = 5.0
    agents: tuple[str, ...] = field(default_factory=tuple)
    heartbeat_max_s: float = HEARTBEAT_MAX_DEFAULT
    ntfy_publish_token: str = ""
    public_url: str = ""
    oidc_issuer: str = ""
    oidc_client_id: str = "redemoinho-cli"
    oidc_client_secret: str = ""
    admin_group: str = "admins"
    radicale_url: str = "http://127.0.0.1:5232"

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
                raise SystemExit(f"api: {name} inválido: {raw!r}") from exc

        return cls(
            tls_cert=Path(text("REDEMOINHO_API_TLS_CERT", "/certs/server.pem")),
            tls_key=Path(text("REDEMOINHO_API_TLS_KEY", "/certs/server.key")),
            ca_file=Path(text("REDEMOINHO_API_CA", "/certs/ca.pem")),
            revoked_file=Path(text("REDEMOINHO_API_REVOKED", "/certs/revoked.txt")),
            data_dir=Path(text("REDEMOINHO_API_DATA", "/data")),
            bind=text("REDEMOINHO_API_BIND", "127.0.0.1"),
            port=number("REDEMOINHO_API_PORT", 8710, int),
            trust_proxy=_flag(text("REDEMOINHO_API_TRUST_PROXY")),
            proxy_header=text("REDEMOINHO_API_PROXY_HEADER", PROXY_HEADER_DEFAULT) or PROXY_HEADER_DEFAULT,
            proxy_client_ip_header=text("REDEMOINHO_API_PROXY_CLIENT_IP_HEADER", PROXY_CLIENT_IP_HEADER_DEFAULT)
            or PROXY_CLIENT_IP_HEADER_DEFAULT,
            admin_cn=text("REDEMOINHO_API_ADMIN_CN", ADMIN_CN),
            beszel_url=text("REDEMOINHO_API_BESZEL_URL"),
            beszel_token=text("REDEMOINHO_API_BESZEL_TOKEN"),
            nas_system=text("REDEMOINHO_API_LOCAL_SERVER_SYSTEM", "nas"),
            ntfy_url=text("REDEMOINHO_API_NTFY_URL"),
            ntfy_token=text("REDEMOINHO_API_NTFY_TOKEN"),
            ntfy_topic=text("REDEMOINHO_API_NTFY_TOPIC", "alerts"),
            ntfy_since=text("REDEMOINHO_API_NTFY_SINCE", "24h"),
            alert_retention_days=number("REDEMOINHO_API_ALERT_RETENTION_DAYS", 30, int),
            netmap_file=Path(text("REDEMOINHO_API_NETMAP", "/data/netmap.json")),
            netmap_fresh_s=number("REDEMOINHO_API_NETMAP_FRESH_S", 120.0, float),
            netmap_stale_warn_s=number("REDEMOINHO_API_NETMAP_STALE_WARN_S", 300.0, float),
            netmap_stale_hard_s=number("REDEMOINHO_API_NETMAP_STALE_HARD_S", 900.0, float),
            netmap_latency_warn_ms=number("REDEMOINHO_API_NETMAP_LATENCY_WARN_MS", 150.0, float),
            netmap_loss_warn_pct=number("REDEMOINHO_API_NETMAP_LOSS_WARN_PCT", 1.0, float),
            netmap_loss_bad_pct=number("REDEMOINHO_API_NETMAP_LOSS_BAD_PCT", 50.0, float),
            enroll_per_minute=number("REDEMOINHO_API_ENROLL_PER_MINUTE", 10, int),
            enroll_pending_max=number("REDEMOINHO_API_ENROLL_PENDING_MAX", 100, int),
            poll_seconds=number("REDEMOINHO_API_POLL_SECONDS", 60, int),
            timeout=number("REDEMOINHO_API_TIMEOUT", 5.0, float),
            agents=_hosts(text("REDEMOINHO_API_AGENTS")),
            heartbeat_max_s=number("REDEMOINHO_API_HEARTBEAT_MAX_S", HEARTBEAT_MAX_DEFAULT, float),
            ntfy_publish_token=text("REDEMOINHO_API_NTFY_PUBLISH_TOKEN"),
            public_url=text("REDEMOINHO_API_PUBLIC_URL"),
            oidc_issuer=text("REDEMOINHO_API_OIDC_ISSUER"),
            oidc_client_id=text("REDEMOINHO_API_OIDC_CLIENT_ID", "redemoinho-cli"),
            oidc_client_secret=text("REDEMOINHO_API_OIDC_CLIENT_SECRET"),
            admin_group=text("REDEMOINHO_API_ADMIN_GROUP", "admins"),
            radicale_url=text("REDEMOINHO_API_RADICALE_URL", "http://127.0.0.1:5232"),
        )


def _hosts(raw: str) -> tuple[str, ...]:
    try:
        return parse_hosts(raw)
    except ValueError as exc:
        raise SystemExit(f"api: REDEMOINHO_API_AGENTS inválido: {exc}") from exc
