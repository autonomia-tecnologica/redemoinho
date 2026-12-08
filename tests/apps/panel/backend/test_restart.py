"""Restart da API do painel: alertas e fila de enrollment no SQLite.

Sobe o processo de verdade (`api.py`), derruba e sobe de novo apontando para o
mesmo diretório de dados. O que veio do ntfy continua na resposta mesmo com a
fonte vazia, e o pedido de enrollment pendente continua pendente.
"""

from __future__ import annotations

import datetime as dt
import os
import select
import subprocess
import sys
from pathlib import Path

from conftest import ApiClient

SCRIPT = Path(__file__).resolve().parents[4] / "apps" / "panel" / "backend" / "api.py"
NONCE = "nonce-restart-0123456789"
NOW = int(dt.datetime.now(dt.timezone.utc).timestamp())


def _start(pki, data_dir: Path, ntfy_url: str):
    env = {key: value for key, value in os.environ.items() if not key.startswith("PAINEL_")}
    env.update({
        "PAINEL_BIND": "127.0.0.1",
        "PAINEL_PORT": "0",
        "PAINEL_TLS_CERT": str(pki["server_cert"]),
        "PAINEL_TLS_KEY": str(pki["server_key"]),
        "PAINEL_CA": str(pki["ca"]),
        "PAINEL_REVOKED": str(pki["revoked"]),
        "PAINEL_DATA": str(data_dir),
        "PAINEL_NTFY_URL": ntfy_url,
        "PAINEL_BESZEL_URL": "",
        "PAINEL_POLL_SECONDS": "0",
        "PAINEL_NTFY_TOKEN": "tk_restart",
    })
    process = subprocess.Popen(
        [sys.executable, str(SCRIPT)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    ready, _, _ = select.select([process.stdout], [], [], 15)
    assert ready, f"a API não anunciou a porta: {process.stderr.read()}"
    line = process.stdout.readline().strip()
    assert line.startswith("listening=127.0.0.1:"), line
    return process, int(line.rsplit(":", 1)[1])


def _stop(process) -> None:
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def test_alerts_and_enrollment_pending_survive_process_restart(pki, tmp_path, ntfy_stub):
    stub, state = ntfy_stub
    state["messages"] = [{
        "id": "alerta-restart",
        "time": NOW - 300,
        "event": "message",
        "topic": "alerts",
        "title": "NAS fora do ar",
        "message": "sem heartbeat",
        "priority": 5,
    }]
    data_dir = tmp_path / "data"
    body = {"csr": pki["csr"].decode("utf-8"), "nonce": NONCE, "device": "celular-a17"}

    process, port = _start(pki, data_dir, stub.url)
    client = ApiClient(port, pki)
    try:
        assert client.post("/api/enroll", body, cert=None)[0] == 201
        status, document = client.get("/api/alerts")
        assert status == 200
        assert [alert["title"] for alert in document["alerts"]] == ["NAS fora do ar"]
    finally:
        _stop(process)

    # Cache do ntfy vazio e processo novo: o SQLite é a fonte.
    state["messages"] = []
    process, port = _start(pki, data_dir, stub.url)
    client = ApiClient(port, pki)
    try:
        status, document = client.get("/api/alerts")
        assert status == 200
        assert [alert["title"] for alert in document["alerts"]] == ["NAS fora do ar"]
        status, document = client.get("/api/enroll/" + NONCE, cert=None)
        assert status == 200
        assert document == {"state": "pending", "certificate": None}
    finally:
        _stop(process)
