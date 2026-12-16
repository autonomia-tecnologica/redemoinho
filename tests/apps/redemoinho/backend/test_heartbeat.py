"""Heartbeat dos agentes na API do Redemoinho (sec-094, sec-096).

O agente publica com certificado próprio (CN redemoinho-agent-<máquina>); a máquina vem do
certificado; o certificado de agente não lê nada e o de aparelho não publica. O vigia
central publica "sem sinal" e "voltou" no ntfy, uma vez por transição, sem alarme falso
no restart da API. Relógio e publicador são injetados; a rede é só loopback.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from conftest import ApiClient, make_csr, start_api, stop_api

import heartbeat
import upstream
from store import Store

LIMIT = 900.0


class Clock:
    def __init__(self, t: float = 1_000_000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


class FakePublisher:
    def __init__(self, ok: bool = True):
        self.ok = ok
        self.sent: list[tuple[str, str, str]] = []

    def publish(self, title: str, message: str, priority: str) -> bool:
        if self.ok:
            self.sent.append((title, message, priority))
        return self.ok

    def titles(self) -> list[str]:
        return [title for title, _, _ in self.sent]


def watcher(tmp_path, clock, publisher, hosts=("nas", "vps")):
    store = Store(tmp_path / "redemoinho.sqlite3")
    store.init()
    return heartbeat.Watcher(store, publisher, hosts, LIMIT, lambda _m: None, clock=clock), store


# ------------------------------------------------------------------ identidade e corpo


def test_agent_host_comes_only_from_the_agent_prefix():
    assert heartbeat.agent_host("redemoinho-agent-nas") == "nas"
    assert heartbeat.agent_host("redemoinho-agent-") is None
    assert heartbeat.agent_host("redemoinho-agent-NAS") is None
    assert heartbeat.agent_host("redemoinho-agent-nas/../x") is None
    assert heartbeat.agent_host("celular-a17") is None
    assert heartbeat.agent_host("redemoinho-admin") is None


def test_parse_hosts_validates_and_dedups():
    assert heartbeat.parse_hosts("") == ()
    assert heartbeat.parse_hosts(" nas, vps ,nas,,desktop") == ("nas", "vps", "desktop")
    with pytest.raises(ValueError):
        heartbeat.parse_hosts("nas,../etc")


def test_clean_state_accepts_only_declared_numbers():
    assert heartbeat.clean_state({}) == {}
    state = heartbeat.clean_state({"state": {"uptime_s": 10, "load1": 0.5, "disk_root_pct": 40},
                                   "agent": "1"})
    assert state == {"uptime_s": 10, "load1": 0.5, "disk_root_pct": 40, "agent": "1"}
    for bad in (
        {"host": "vps"},                      # the body never chooses the machine
        {"state": {"cmd": "rm -rf /"}},
        {"state": {"uptime_s": True}},
        {"state": {"uptime_s": 1.5}},
        {"state": {"disk_root_pct": 101}},
        {"state": {"load1": "1"}},
        {"state": []},
        {"agent": "v1; rm"},
    ):
        with pytest.raises(ValueError):
            heartbeat.clean_state(bad)


# ------------------------------------------------------------------ vigia central


def test_no_alarm_inside_the_window_after_start(tmp_path):
    clock, pub = Clock(), FakePublisher()
    w, _ = watcher(tmp_path, clock, pub)
    clock.advance(LIMIT - 1)
    assert w.tick() == []
    assert pub.sent == []


def test_silent_agent_alarms_once_and_comes_back_once(tmp_path):
    clock, pub = Clock(), FakePublisher()
    w, _ = watcher(tmp_path, clock, pub, hosts=("nas",))
    w.record("nas", {})
    clock.advance(LIMIT + 1)
    assert w.tick() == ["nas:down"]
    title, body, priority = pub.sent[-1]
    assert title == "Agente nas sem sinal" and priority == "high" and "15 min" in body
    clock.advance(600)
    assert w.tick() == []                 # no repeat while still silent
    w.record("nas", {})
    assert w.tick() == ["nas:up"]
    assert pub.titles() == ["Agente nas sem sinal", "Agente nas voltou"]
    assert w.tick() == []


def test_failed_publish_stays_pending_and_is_retried(tmp_path):
    clock, pub = Clock(), FakePublisher(ok=False)
    w, store = watcher(tmp_path, clock, pub, hosts=("nas",))
    clock.advance(LIMIT + 1)
    assert w.tick() == []
    assert store.heartbeats()["nas"]["pending"] == "down"
    pub.ok = True
    assert w.tick() == ["nas:down"]
    assert store.heartbeats()["nas"]["pending"] == ""


def test_recovery_before_the_alarm_went_out_sends_nothing(tmp_path):
    clock, pub = Clock(), FakePublisher(ok=False)
    w, store = watcher(tmp_path, clock, pub, hosts=("nas",))
    clock.advance(LIMIT + 1)
    w.tick()
    w.record("nas", {})
    pub.ok = True
    assert w.tick() == []
    assert pub.sent == []
    assert store.heartbeats()["nas"]["alarm"] == "ok"


def test_restart_does_not_raise_false_alarm_and_keeps_the_alarm_state(tmp_path):
    clock, pub = Clock(), FakePublisher()
    w, store = watcher(tmp_path, clock, pub, hosts=("nas", "vps"))
    w.record("nas", {})
    w.record("vps", {})
    clock.advance(LIMIT + 1)
    assert sorted(w.tick()) == ["nas:down", "vps:down"]
    # API down for an hour; agents posted to nobody. New process, same SQLite.
    clock.advance(3600)
    w2 = heartbeat.Watcher(store, pub, ("nas", "vps"), LIMIT, lambda _m: None, clock=clock)
    assert w2.tick() == []                # already "down", no second "sem sinal"
    w2.record("nas", {})
    assert w2.tick() == ["nas:up"]


def test_restart_with_stale_rows_waits_one_window(tmp_path):
    clock, pub = Clock(), FakePublisher()
    w, store = watcher(tmp_path, clock, pub, hosts=("nas",))
    w.record("nas", {})
    clock.advance(3600)                   # API was down, never ticked
    w2 = heartbeat.Watcher(store, pub, ("nas",), LIMIT, lambda _m: None, clock=clock)
    assert w2.tick() == []
    clock.advance(LIMIT + 1)
    assert w2.tick() == ["nas:down"]


def test_snapshot_reports_up_down_unknown(tmp_path):
    clock, pub = Clock(), FakePublisher()
    w, _ = watcher(tmp_path, clock, pub, hosts=("nas", "vps", "desktop"))
    w.record("nas", {"uptime_s": 1})
    w.record("vps", {})
    clock.advance(LIMIT + 1)
    w.record("nas", {})
    states = {item["name"]: item["state"] for item in w.snapshot()}
    assert states == {"nas": "up", "vps": "down", "desktop": "unknown"}


def test_watcher_titles_normalize_to_agent_asset_and_severity():
    down = upstream.normalize_alert(
        {"id": "a1", "time": 1_700_000_000, "title": "Agente nas sem sinal",
         "message": "Sem heartbeat do agente nas há mais de 15 min."}, "alerts")
    up = upstream.normalize_alert(
        {"id": "a2", "time": 1_700_000_600, "title": "Agente nas voltou",
         "message": "O heartbeat do agente nas voltou a chegar."}, "alerts")
    assert down["asset"] == up["asset"] == "agente-nas"
    assert down["severity"] == "critical"
    assert up["severity"] == "info"


# ------------------------------------------------------------------ publicador


class PostStub:
    def __init__(self, status: int = 200):
        self.requests: list[dict] = []
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                stub.requests.append({
                    "path": self.path,
                    "headers": {k.lower(): v for k, v in self.headers.items()},
                    "body": self.rfile.read(length).decode(),
                })
                self.send_response(status)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, fmt, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def test_publisher_posts_with_write_token_title_and_priority():
    stub = PostStub()
    try:
        pub = heartbeat.Publisher(stub.url, "tk_escrita", "alerts")
        assert pub.publish("Agente nas sem sinal", "corpo", "high")
        request = stub.requests[0]
        assert request["path"] == "/alerts"
        assert request["headers"]["authorization"] == "Bearer tk_escrita"
        assert request["headers"]["title"] == "Agente nas sem sinal"
        assert request["headers"]["priority"] == "high"
        assert request["body"] == "corpo"
    finally:
        stub.close()


def test_publisher_without_token_or_with_error_returns_false():
    assert not heartbeat.Publisher("http://127.0.0.1:9", "", "alerts").publish("t", "m", "high")
    stub = PostStub(status=403)
    try:
        assert not heartbeat.Publisher(stub.url, "tk", "alerts").publish("t", "m", "high")
    finally:
        stub.close()


# ------------------------------------------------------------------ rota na API


@pytest.fixture
def api(pki, tmp_path, ntfy_stub, beszel_stub):
    server, app, thread = start_api(
        pki, tmp_path / "data", ntfy_url=ntfy_stub[0].url, beszel_url=beszel_stub[0].url,
        agents=("nas", "vps"),
    )
    client = ApiClient(server.server_address[1], pki)
    try:
        yield client, app
    finally:
        stop_api(server, thread)


def test_agent_certificate_posts_heartbeat_and_status_shows_it(api):
    client, _ = api
    status, document = client.post("/api/heartbeat", {"state": {"uptime_s": 5}, "agent": "1"},
                                   cert="agent")
    assert (status, document) == (200, {"host": "nas", "state": "ok"})
    status, document = client.get("/api/status")
    hosts = {item["name"]: item for item in document["hosts"]}
    assert hosts["nas"]["state"] == "up" and hosts["nas"]["declared"]
    assert hosts["vps"]["state"] == "unknown"
    assert "uptime_s" not in json.dumps(document)   # state is not echoed to devices


def test_body_cannot_choose_the_machine(api):
    client, _ = api
    status, _ = client.post("/api/heartbeat", {"host": "vps"}, cert="agent")
    assert status == 400


def test_device_and_admin_certificates_cannot_post_heartbeat(api):
    client, _ = api
    assert client.post("/api/heartbeat", {}, cert="client")[0] == 403
    assert client.post("/api/heartbeat", {}, cert="admin")[0] == 403


def test_heartbeat_without_certificate_is_401(api):
    client, _ = api
    assert client.post("/api/heartbeat", {}, cert=None)[0] == 401


def test_agent_certificate_reads_nothing(api):
    client, _ = api
    for path in ("/api/status", "/api/alerts", "/api/netmap"):
        assert client.get(path, cert="agent")[0] == 403, path


def test_enrollment_refuses_agent_cn(api):
    client, app = api
    body = {"csr": make_csr("redemoinho-agent-nas").decode(), "nonce": "nonce-agent-0123456789",
            "device": "celular"}
    status, document = client.post("/api/enroll", body, cert=None)
    assert status == 400 and "agente" in document["error"]
    assert app.store.count_pending() == 0


# ------------------------------------------------------------------ barramento (sec-097)


def test_alerts_reports_bus_ok_and_stale(api, ntfy_stub):
    client, app = api
    status, document = client.get("/api/alerts")
    assert status == 200 and document["bus"] == "ok"
    ntfy_stub[1]["status"] = 500
    app.bus_ok_at -= 3600
    status, document = client.get("/api/alerts")
    assert status == 200 and document["bus"] == "stale"


def test_bus_unknown_at_start_without_reading(pki, tmp_path):
    server, app, thread = start_api(pki, tmp_path / "data", ntfy_url="http://127.0.0.1:9")
    try:
        assert app.bus_state() == "unknown"
        app.started -= 3600
        assert app.bus_state() == "stale"
    finally:
        stop_api(server, thread)
