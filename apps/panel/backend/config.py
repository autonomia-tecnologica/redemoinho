#!/usr/bin/env python3
"""Configuration of the panel API, read from the environment (env_file outside the repo).

`panel.py` re-exports `Config`; tokens live only here and in the process memory.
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
            trust_proxy=_flag(text("PAINEL_TRUST_PROXY")),
            proxy_header=text("PAINEL_PROXY_HEADER", PROXY_HEADER_DEFAULT) or PROXY_HEADER_DEFAULT,
            proxy_client_ip_header=text("PAINEL_PROXY_CLIENT_IP_HEADER", PROXY_CLIENT_IP_HEADER_DEFAULT)
            or PROXY_CLIENT_IP_HEADER_DEFAULT,
            admin_cn=text("PAINEL_ADMIN_CN", ADMIN_CN),
            beszel_url=text("PAINEL_BESZEL_URL"),
            beszel_token=text("PAINEL_BESZEL_TOKEN"),
            nas_system=text("PAINEL_NAS_SYSTEM", "nas"),
            ntfy_url=text("PAINEL_NTFY_URL"),
            ntfy_token=text("PAINEL_NTFY_TOKEN"),
            ntfy_topic=text("PAINEL_NTFY_TOPIC", "alerts"),
            ntfy_since=text("PAINEL_NTFY_SINCE", "24h"),
            alert_retention_days=number("PAINEL_ALERT_RETENTION_DAYS", 30, int),
            netmap_file=Path(text("PAINEL_NETMAP", "/data/netmap.json")),
            netmap_fresh_s=number("PAINEL_NETMAP_FRESH_S", 120.0, float),
            netmap_stale_warn_s=number("PAINEL_NETMAP_STALE_WARN_S", 300.0, float),
            netmap_stale_hard_s=number("PAINEL_NETMAP_STALE_HARD_S", 900.0, float),
            netmap_latency_warn_ms=number("PAINEL_NETMAP_LATENCY_WARN_MS", 150.0, float),
            netmap_loss_warn_pct=number("PAINEL_NETMAP_LOSS_WARN_PCT", 1.0, float),
            netmap_loss_bad_pct=number("PAINEL_NETMAP_LOSS_BAD_PCT", 50.0, float),
            enroll_per_minute=number("PAINEL_ENROLL_PER_MINUTE", 10, int),
            enroll_pending_max=number("PAINEL_ENROLL_PENDING_MAX", 100, int),
            poll_seconds=number("PAINEL_POLL_SECONDS", 60, int),
            timeout=number("PAINEL_TIMEOUT", 5.0, float),
            agents=_hosts(text("PAINEL_AGENTS")),
            heartbeat_max_s=number("PAINEL_HEARTBEAT_MAX_S", HEARTBEAT_MAX_DEFAULT, float),
            ntfy_publish_token=text("PAINEL_NTFY_PUBLISH_TOKEN"),
        )


def _hosts(raw: str) -> tuple[str, ...]:
    try:
        return parse_hosts(raw)
    except ValueError as exc:
        raise SystemExit(f"painel: PAINEL_AGENTS inválido: {exc}") from exc
