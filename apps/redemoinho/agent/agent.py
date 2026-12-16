#!/usr/bin/env python3
"""Monitoring agent of one machine: posts heartbeat and a small state to the central.

Decision sec-094/sec-096: monitoring never depends on SSH. The central is the Redemoinho API
API on the NAS (`POST /api/heartbeat`, behind the NAS Caddy with mTLS). The agent
authenticates with its own client certificate, CN `redemoinho-agent-<machine>`, issued by
the Redemoinho CA on the desktop (`apps/redemoinho/backend/admin.py sign`). The machine name
comes from the certificate, not from this program. The certificate only posts
heartbeats: it reads nothing from the API.

Configuration directory (`--config`, default `$CREDENTIALS_DIRECTORY` under systemd
`LoadCredential=`, else `~/.config/redemoinho-agent`):

    url         one line, e.g. https://api.<dominio> (instance value, not in the repo)
    agent.pem   client certificate
    agent.key   client private key (0600)
    ca.pem      optional; without it the system trust store checks the server

State sent (all optional, numbers only): uptime_s, load1, disk_root_pct, failed_units.

Exit: 0 accepted; 1 central unreachable or refused (the timer marks the unit failed);
2 configuration missing. The log says which, and never prints the key or the URL path
beyond the host. Standard library only; one run per timer tick.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

VERSION = "1"
TIMEOUT = 15.0
DEFAULT_DIR = Path.home() / ".config" / "redemoinho-agent"


class ConfigError(Exception):
    """Missing or invalid configuration (exit 2)."""


def log(message: str) -> None:
    print(f"agent: {message}", file=sys.stderr, flush=True)


def config_dir(arg: str | None, environ: dict[str, str] | None = None) -> Path:
    env = os.environ if environ is None else environ
    if arg:
        return Path(arg).expanduser()
    credentials = env.get("CREDENTIALS_DIRECTORY", "").strip()
    return Path(credentials) if credentials else DEFAULT_DIR


def read_url(directory: Path) -> str:
    path = directory / "url"
    try:
        url = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise ConfigError(f"falta {path}") from exc
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.query or parts.fragment:
        raise ConfigError(f"{path}: precisa ser https://<host>[:porta]")
    return url.rstrip("/")


def ssl_context(directory: Path) -> ssl.SSLContext:
    cert, key = directory / "agent.pem", directory / "agent.key"
    for path in (cert, key):
        if not path.is_file():
            raise ConfigError(f"falta {path}")
    ca = directory / "ca.pem"
    context = ssl.create_default_context(cafile=str(ca) if ca.is_file() else None)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        context.load_cert_chain(certfile=str(cert), keyfile=str(key))
    except (ssl.SSLError, OSError) as exc:
        raise ConfigError(f"certificado ou chave do agente ilegível: {type(exc).__name__}") from exc
    return context


def _uptime() -> int | None:
    try:
        return int(float(Path("/proc/uptime").read_text().split()[0]))
    except (OSError, ValueError, IndexError):
        return None


def _failed_units() -> int | None:
    try:
        result = subprocess.run(
            ["systemctl", "list-units", "--state=failed", "--no-legend", "--plain"],
            capture_output=True, text=True, timeout=10, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return sum(1 for line in result.stdout.splitlines() if line.strip())


def collect_state() -> dict:
    state: dict[str, int | float] = {}
    uptime = _uptime()
    if uptime is not None:
        state["uptime_s"] = uptime
    try:
        state["load1"] = round(os.getloadavg()[0], 2)
    except OSError:
        pass
    try:
        usage = shutil.disk_usage("/")
        state["disk_root_pct"] = int(round(100 * usage.used / usage.total)) if usage.total else 0
    except OSError:
        pass
    failed = _failed_units()
    if failed is not None:
        state["failed_units"] = failed
    return state


def post(url: str, context: ssl.SSLContext, state: dict, timeout: float = TIMEOUT) -> tuple[str, str]:
    """Returns (outcome, detail): ok, auth (credential refused) or unreachable."""
    body = json.dumps({"agent": VERSION, "state": state}).encode("utf-8")
    request = urllib.request.Request(
        f"{url}/api/heartbeat", data=body, method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            return "ok", str(response.status)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return "auth", f"HTTP {exc.code}"
        return "unreachable", f"HTTP {exc.code}"
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, ssl.SSLError):
            return "auth", f"TLS: {type(exc.reason).__name__}"
        return "unreachable", type(exc.reason).__name__
    except ssl.SSLError as exc:  # TLS 1.3: the refused client certificate arrives on read
        return "auth", f"TLS: {type(exc).__name__}"
    except (OSError, ValueError) as exc:
        return "unreachable", type(exc).__name__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Agente de monitoramento: heartbeat para a central")
    parser.add_argument("--config", help="pasta com url, agent.pem e agent.key")
    parser.add_argument("--dry-run", action="store_true", help="mostra o estado e não envia")
    args = parser.parse_args(argv)

    state = collect_state()
    if args.dry_run:
        print(json.dumps({"agent": VERSION, "state": state}, sort_keys=True))
        return 0
    directory = config_dir(args.config)
    try:
        url = read_url(directory)
        context = ssl_context(directory)
    except ConfigError as exc:
        log(f"configuração: {exc}")
        return 2
    outcome, detail = post(url, context, state)
    host = urlsplit(url).hostname
    if outcome == "ok":
        log(f"heartbeat aceito por {host}")
        return 0
    if outcome == "auth":
        log(f"central {host} recusou a credencial do agente ({detail}); confira o certificado")
    else:
        log(f"central {host} indisponível ({detail})")
    return 1


if __name__ == "__main__":
    sys.exit(main())
