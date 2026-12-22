"""`redemoinho device`: pending list for admin only, and approval chosen by the nonce on the screen."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

from test_enroll import NONCE, _body, api  # noqa: F401  (api é fixture)

CLI = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
sys.path[:0] = [str(CLI), str(CLI / "device")]

import pki as ca  # noqa: E402
from redemoinho_device import command  # noqa: E402


def _ctx(lines):
    out = SimpleNamespace(say=lines.append, err=lines.append)
    return SimpleNamespace(out=out, t=lambda key, **kw: f"{key} {kw}")


def _admin_files(monkeypatch, pki, tmp_path):
    directory = tmp_path / "redemoinho-api"
    directory.mkdir()
    for name, source in (("admin.pem", "admin_cert"), ("admin.key", "admin_key"), ("ca.pem", "ca")):
        (directory / name).write_bytes(pki[source].read_bytes())
    monkeypatch.setattr(ca, "config_dir", lambda: directory)


def test_pending_list_is_admin_only(api, pki):
    client, _ = api
    client.post("/api/enroll", _body(pki), cert=None)
    assert client.get("/api/enroll", cert=None)[0] == 401
    assert client.get("/api/enroll")[0] == 403
    status, document = client.get("/api/enroll", cert="admin")
    assert status == 200
    assert [r["nonce"] for r in document["pending"]] == [NONCE]


def test_deny_needs_the_nonce_from_the_device(api, pki, tmp_path, monkeypatch):
    client, _ = api
    client.post("/api/enroll", _body(pki), cert=None)
    _admin_files(monkeypatch, pki, tmp_path)
    url = f"https://127.0.0.1:{client.port}"
    lines = []

    monkeypatch.setattr("builtins.input", lambda prompt: "errado00")
    assert command.run(_ctx(lines), ca, "deny", url) == 1
    assert client.get(f"/api/enroll/{NONCE}", cert=None)[1]["state"] == "pending"
    assert not any(NONCE[:8] in line for line in lines)

    monkeypatch.setattr("builtins.input", lambda prompt: NONCE[:8])
    assert command.run(_ctx(lines), ca, "deny", url) == 0
    assert client.get(f"/api/enroll/{NONCE}", cert=None)[1]["state"] == "denied"


def test_approve_signs_the_stored_csr_and_delivers_it(api, pki, tmp_path, monkeypatch):  # noqa: F811
    client, _ = api
    client.post("/api/enroll", _body(pki), cert=None)
    _admin_files(monkeypatch, pki, tmp_path)
    signed = []

    def sign(directory, csr_path, passphrase):
        signed.append((csr_path.read_bytes(), passphrase))
        return ca.load_certificate(pki["client_cert"]), csr_path

    monkeypatch.setattr(ca, "sign_csr", sign)
    monkeypatch.setattr("builtins.input", lambda prompt: NONCE[:8])
    monkeypatch.setattr(command.getpass, "getpass", lambda prompt: "senha-de-teste")

    assert command.run(_ctx([]), ca, "approve", f"https://127.0.0.1:{client.port}") == 0
    assert signed == [(pki["csr"], "senha-de-teste")]
    document = client.get(f"/api/enroll/{NONCE}", cert=None)[1]
    assert document["state"] == "approved"
    assert "BEGIN CERTIFICATE" in document["certificate"]
