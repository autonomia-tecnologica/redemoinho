#!/usr/bin/env python3
"""Entry point of the Redemoinho API.

The HTTP contract, routes and TLS live in `http_api.py`; this module only reads
the command line and runs the server. It stays thin so the API can be imported
and tested without a process.

Standard library in the direct TLS mode; the proxy mode (behind the NAS Caddy)
imports `cryptography` to recheck the certificate the proxy forwards.
"""

from __future__ import annotations

import argparse
import ssl
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from http_api import App, Config, build_server, log  # noqa: E402


def poller(app: App, stop: threading.Event) -> None:
    """Reload ntfy into SQLite and run the agent watcher on a timer.

    The API must not invent an event: the watcher only publishes "sem sinal" or
    "voltou" on ntfy, and the next ingestion brings it into the history.
    """
    interval = max(1, app.config.poll_seconds)
    while True:
        if app.config.ntfy_url:
            app.ingest_safe()
        if app.config.agents:
            try:
                app.watcher.tick()
            except Exception as exc:  # noqa: BLE001 (the watcher must not kill the poller)
                log(f"vigia de heartbeat falhou: {type(exc).__name__}")
        if stop.wait(interval):
            return


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="API do Redemoinho")
    parser.add_argument("--bind", help="IP de escuta (padrão: REDEMOINHO_API_BIND ou 127.0.0.1)")
    parser.add_argument("--port", type=int, help="porta (padrão: REDEMOINHO_API_PORT ou 8710)")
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
    if config.poll_seconds > 0 and (config.ntfy_url or config.agents):
        threading.Thread(target=poller, args=(app, stop), daemon=True).start()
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
    raise SystemExit(main())
