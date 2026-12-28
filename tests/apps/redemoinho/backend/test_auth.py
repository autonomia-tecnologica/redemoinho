"""CLI login: Authelia flow, the one-time code, the certificate-bound grant and reminders.

Authelia and Radicale are loopback stubs; nothing leaves the machine.
"""

from __future__ import annotations

import base64
import datetime as dt
import http.client
import json
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from conftest import start_api, stop_api

CLI = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
sys.path[:0] = [str(CLI), str(CLI / "auth")]

import pki as ca  # noqa: E402
import reminders  # noqa: E402
import session  # noqa: E402
from redemoinho_auth import command  # noqa: E402

CALENDARS = (
    '<?xml version="1.0"?><multistatus xmlns="DAV:" xmlns:C="urn:ietf:params:xml:ns:caldav">{}</multistatus>')
ONE_LIST = (
    "<response><href>/ana/tarefas/</href><propstat><prop><resourcetype><collection/><C:calendar/>"
    "</resourcetype><displayname>Tarefas</displayname><C:supported-calendar-component-set>"
    '<C:comp name="VTODO"/></C:supported-calendar-component-set></prop></propstat></response>')


class Upstream:
    """Fake Authelia and Radicale on one loopback port."""

    def __init__(self):
        self.claims: dict = {}
        self.groups = ["admins"]
        self.lists = ONE_LIST
        self.puts: list[tuple[str, str, str]] = []
        upstream = self

        class Handler(BaseHTTPRequestHandler):
            def _answer(self, status, body=b""):
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _body(self):
                return self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()

            def do_POST(self):  # noqa: N802
                self._body()
                claims = base64.urlsafe_b64encode(json.dumps(upstream.claims).encode()).decode()
                self._answer(200, json.dumps({"id_token": f"h.{claims.rstrip('=')}.s",
                                              "access_token": "a"}).encode())

            def do_GET(self):  # noqa: N802
                self._answer(200, json.dumps({"sub": "s1", "preferred_username": "ana",
                                              "groups": upstream.groups}).encode())

            def do_PROPFIND(self):  # noqa: N802
                self._body()
                self._answer(207, CALENDARS.format(upstream.lists).encode())

            def do_PUT(self):  # noqa: N802
                upstream.puts.append((self.path, self.headers["Remote-User"], self._body()))
                self._answer(201)

            def log_message(self, fmt, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"


@pytest.fixture
def stack(pki, tmp_path):
    upstream = Upstream()
    server, app, thread = start_api(
        pki, tmp_path / "data", oidc_issuer=upstream.url, oidc_client_secret="segredo",
        public_url="https://api.test", radicale_url=upstream.url)
    yield upstream, app, server.server_address[1]
    stop_api(server, thread)
    upstream.server.shutdown()
    upstream.server.server_close()


def browser(pki, port, path):
    """A request without client certificate; returns (status, Location)."""
    from conftest import ApiClient

    connection = http.client.HTTPSConnection(
        "127.0.0.1", port, context=ApiClient(port, pki)._context(None), timeout=10)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        response.read()
        return response.status, response.getheader("Location", "")
    finally:
        connection.close()


def authorize(upstream, pki, port, verifier, **claims):
    """Runs start and callback as the browser would; returns (status, loopback URL)."""
    status, location = browser(pki, port, "/api/auth/start?" + urllib.parse.urlencode(
        {"port": 40000, "challenge": session.challenge_of(verifier)}))
    assert status == 302
    query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(location).query))
    assert query["prompt"] == "login" and query["code_challenge_method"] == "S256"
    upstream.claims = {"iss": upstream.url, "aud": ["redemoinho-cli"], "nonce": query["nonce"],
                       "sub": "s1", "exp": time.time() + 60, "auth_time": int(time.time()), **claims}
    return browser(pki, port, "/api/auth/callback?" + urllib.parse.urlencode(
        {"code": "from-authelia", "state": query["state"]}))


def call(pki, port, path, cert="admin", **kw):
    return ca.admin_request(f"https://127.0.0.1:{port}", path, pki[f"{cert}_cert"],
                            pki[f"{cert}_key"], pki["ca"], **kw)


def cli_code(location):
    return urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)["code"][0]


def login(upstream, pki, port):
    verifier = "v" * 50
    status, location = authorize(upstream, pki, port, verifier)
    assert status == 302 and location.startswith("http://127.0.0.1:40000/callback?")
    return call(pki, port, "/api/auth/token",
                body={"code": cli_code(location), "verifier": verifier})


def test_login_reminder_and_logout(stack, pki):
    upstream, _app, port = stack
    grant = login(upstream, pki, port)
    assert grant["user"] == "ana"
    assert 3500 < grant["expires_at"] - time.time() <= session.GRANT_TTL
    created = call(pki, port, "/api/reminders", token=grant["token"],
                   body={"title": "comprar pão; leite", "due": "2026-12-28T09:00:00-03:00", "list": ""})
    assert created["list"] == "Tarefas"
    path, user, ics = upstream.puts[0]
    assert path.startswith("/ana/tarefas/") and user == "ana"
    assert "DUE:20261228T120000Z" in ics and "SUMMARY:comprar pão\\; leite" in ics and "BEGIN:VALARM" in ics
    call(pki, port, "/api/auth/logout", token=grant["token"], body={})
    with pytest.raises(ca.EnrollError, match="401"):
        call(pki, port, "/api/auth/session", token=grant["token"])


def test_grant_needs_the_admin_certificate(stack, pki):
    upstream, _app, port = stack
    grant = login(upstream, pki, port)
    with pytest.raises(ca.EnrollError, match="403"):
        call(pki, port, "/api/auth/session", cert="client", token=grant["token"])
    with pytest.raises(ca.EnrollError, match="401"):
        call(pki, port, "/api/auth/session", token="outro")


def test_grant_expires(stack, pki):
    upstream, app, port = stack
    grant = login(upstream, pki, port)
    app.auth.clock = lambda: time.time() + session.GRANT_TTL + 1
    with pytest.raises(ca.EnrollError, match="401"):
        call(pki, port, "/api/auth/session", token=grant["token"])


@pytest.mark.parametrize("claims", [
    {"auth_time": 1}, {"auth_time": None}, {"nonce": "x"}, {"aud": "outro"},
    {"iss": "https://outro"}, {"exp": 1}, {"sub": "s2"},
])
def test_bad_id_token_is_refused(stack, pki, claims):
    upstream, _app, port = stack
    assert authorize(upstream, pki, port, "v" * 50, **claims)[0] == 401


def test_only_admins_get_a_grant(stack, pki):
    upstream, _app, port = stack
    upstream.groups = ["guest"]
    assert authorize(upstream, pki, port, "v" * 50)[0] == 401


def test_code_needs_the_verifier_and_works_once(stack, pki):
    upstream, _app, port = stack
    _status, location = authorize(upstream, pki, port, "v" * 50)
    code = cli_code(location)
    for verifier in ("w" * 50, "v" * 50):  # the wrong one already burns the code
        with pytest.raises(ca.EnrollError, match="401"):
            call(pki, port, "/api/auth/token", body={"code": code, "verifier": verifier})


def test_login_is_off_without_configuration(pki, tmp_path):
    server, _app, thread = start_api(pki, tmp_path / "data")
    try:
        assert browser(pki, server.server_address[1], "/api/auth/start?port=40000")[0] == 503
    finally:
        stop_api(server, thread)


def test_more_than_one_list_needs_a_name():
    lists = {"a": "/ana/a/", "b": "/ana/b/"}
    with pytest.raises(reminders.ReminderError, match="--list"):
        reminders._choose(lists, "")
    assert reminders._choose(lists, "b") == ("b", "/ana/b/")


def test_long_lines_are_folded():
    text = reminders.vtodo("u", "ã" * 200, dt.datetime.now(dt.timezone.utc), dt.datetime.now(dt.timezone.utc))
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))


def test_cli_arguments_and_time():
    assert command.parse_add(["add", "ligar", "para", "Bia", "--at", "18:30"]) == ("ligar para Bia", "18:30", "")
    assert command.parse_add(["add", "x"]) is None
    now = dt.datetime(2026, 12, 27, 19, 0)
    assert command.parse_when("18:30", now).strftime("%d %H:%M") == "28 18:30"
    assert command.parse_when("2026-12-29 08:00", now).strftime("%d %H:%M") == "29 08:00"
    assert command.parse_when("amanhã", now) is None


def test_cli_login_keeps_the_grant_private(stack, pki, tmp_path, monkeypatch):
    upstream, _app, port = stack
    directory = tmp_path / "redemoinho-api"
    directory.mkdir()
    for name, source in (("admin.pem", "admin_cert"), ("admin.key", "admin_key"), ("ca.pem", "ca")):
        (directory / name).write_bytes(pki[source].read_bytes())
    monkeypatch.setattr(ca, "config_dir", lambda: directory)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    # The instance of this checkout may declare a server; a test never opens SSH.
    monkeypatch.setattr(command, "ssh_target", lambda: None)
    ctx = SimpleNamespace(out=SimpleNamespace(say=lambda *a: None, err=lambda *a: None),
                          t=lambda key, **kw: key, paths=SimpleNamespace(state=tmp_path))

    def open_browser(address):
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(address).query))
        verifier_challenge = query["challenge"]
        _status, location = browser(pki, port, "/api/auth/start?" + urllib.parse.urlencode(query))
        sent = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(location).query))
        upstream.claims = {"iss": upstream.url, "aud": "redemoinho-cli", "nonce": sent["nonce"], "sub": "s1",
                           "exp": time.time() + 60, "auth_time": int(time.time())}
        assert verifier_challenge
        _status, back = browser(pki, port, f"/api/auth/callback?code=c&state={sent['state']}")
        url = urllib.parse.urlsplit(back)

        def follow():
            connection = http.client.HTTPConnection(url.hostname, url.port, timeout=10)
            connection.request("GET", f"{url.path}?{url.query}")
            connection.getresponse().read()
            connection.close()

        threading.Thread(target=follow, daemon=True).start()

    api = f"https://127.0.0.1:{port}"
    assert command.login(ctx, ca, session, api, opener=open_browser) == 0
    assert command.grant_file(ctx).stat().st_mode & 0o777 == 0o600
    assert command.status(ctx, ca, api) == 0
    assert command.logout(ctx, ca, api) == 0
    assert command.load(ctx) is None
