"""Contrato entre o agente de máquina (apps/redemoinho/agent/agent.py) e a central (API do Redemoinho).

O agente sobe contra a API real em porta efêmera, no modo TLS direto, com a CA de teste:
heartbeat aceito, credencial recusada vira `auth` (nunca "máquina fora"), central
desligada vira `unreachable`, configuração ausente sai com 2. Nada de SSH nem rede real.
"""

from __future__ import annotations

import http.client
import importlib.util
import shutil
import socket
import sys
import time
from pathlib import Path

import pytest

from conftest import start_api, stop_api

ROOT = Path(__file__).resolve().parents[4]
_spec = importlib.util.spec_from_file_location(
    "api_agent", ROOT / "apps" / "redemoinho" / "agent" / "agent.py")
agent = importlib.util.module_from_spec(_spec)
sys.modules["api_agent"] = agent
_spec.loader.exec_module(agent)


def config(tmp_path: Path, pki: dict, port: int, who: str = "agent") -> Path:
    directory = tmp_path / "agent-config"
    directory.mkdir()
    (directory / "url").write_text(f"https://127.0.0.1:{port}\n")
    shutil.copy(pki[f"{who}_cert"], directory / "agent.pem")
    shutil.copy(pki[f"{who}_key"], directory / "agent.key")
    shutil.copy(pki["ca"], directory / "ca.pem")
    return directory


@pytest.fixture
def api(pki, tmp_path):
    server, app, thread = start_api(pki, tmp_path / "data", agents=("nas",))
    try:
        yield server.server_address[1], app
    finally:
        stop_api(server, thread)


def test_agent_heartbeat_is_accepted_and_recorded(api, pki, tmp_path):
    port, app = api
    directory = config(tmp_path, pki, port)
    assert agent.main(["--config", str(directory)]) == 0
    row = app.store.heartbeats()["nas"]
    assert row["last_seen"] and "agent" in row["state"]


def test_device_certificate_is_refused_as_auth_not_as_down(api, pki, tmp_path):
    port, _ = api
    directory = config(tmp_path, pki, port, who="client")
    outcome, detail = agent.post(agent.read_url(directory), agent.ssl_context(directory), {})
    assert (outcome, detail) == ("auth", "HTTP 403")
    assert agent.main(["--config", str(directory)]) == 1


def test_certificate_from_another_ca_is_auth(api, pki, tmp_path):
    port, _ = api
    directory = config(tmp_path, pki, port, who="foreign")
    outcome, _ = agent.post(agent.read_url(directory), agent.ssl_context(directory), {})
    assert outcome == "auth"


def test_refusal_reaches_a_client_that_is_still_sending(api, pki, tmp_path, monkeypatch):
    """O corpo sai depois da recusa: sem a central drenar, o reset apaga o alerta e vira `unreachable`."""
    send = http.client.HTTPConnection.send

    def slow_send(self, data):
        time.sleep(0.2)
        send(self, data)

    monkeypatch.setattr(http.client.HTTPConnection, "send", slow_send)
    port, _ = api
    directory = config(tmp_path, pki, port, who="foreign")
    outcome, _ = agent.post(agent.read_url(directory), agent.ssl_context(directory), {})
    assert outcome == "auth"


def test_central_down_is_unreachable(pki, tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    directory = config(tmp_path, pki, port)
    outcome, _ = agent.post(agent.read_url(directory), agent.ssl_context(directory), {}, timeout=2)
    assert outcome == "unreachable"


def test_missing_configuration_exits_2(tmp_path):
    assert agent.main(["--config", str(tmp_path / "nada")]) == 2
    (tmp_path / "url").write_text("http://sem-tls\n")
    with pytest.raises(agent.ConfigError):
        agent.read_url(tmp_path)


def test_config_dir_prefers_systemd_credentials(tmp_path):
    assert agent.config_dir(None, {"CREDENTIALS_DIRECTORY": str(tmp_path)}) == tmp_path
    assert agent.config_dir(str(tmp_path), {"CREDENTIALS_DIRECTORY": "/x"}) == tmp_path
    assert agent.config_dir(None, {}) == agent.DEFAULT_DIR


def test_collected_state_passes_the_central_validation():
    import heartbeat

    state = agent.collect_state()
    assert heartbeat.clean_state({"agent": agent.VERSION, "state": state})["agent"] == agent.VERSION
