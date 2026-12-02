"""Streaming atrás do Authelia: forward_auth one_factor e SSO por header confiável ().

O catálogo deixa de usar `login: app`: `streaming.` passa pelo forward_auth (admins e guests), o
Caddy copia `Remote-User`/`Remote-Groups` e injeta o segredo do plugin Remote Auth. O guest segue no
acesso anônimo/`visitante`; o admin entra em `/sso/RemoteAuth/Login` e cai na conta `Fulano Exemplo`.

Rodar: pytest hosts/desktop/scripts/tests
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import render  # noqa: E402
from catalog_fixtures import REAL_CATALOG  # noqa: E402


def _streaming() -> dict:
    data = render.load_catalog(REAL_CATALOG)
    return next(s for s in data["services"] if s["name"] == "streaming")


def _nas_block() -> str:
    data = render.load_catalog(REAL_CATALOG)
    text = render.render_desktop_caddy(data, "nas")
    return text.split("streaming.example.org {", 1)[1].split("\n}\n", 1)[0]


def test_real_catalog_streaming_is_guest_authelia_on_nas():
    """: saiu o `login: app`; o Streaming é guest com o Authelia (um fator), no NAS."""
    streaming = _streaming()
    assert streaming["host"] == "streaming"
    assert streaming["node"] == "nas"
    assert streaming["port"] == 8096
    assert streaming["exposure"] == "guest"
    assert streaming["login"] == "authelia"
    assert streaming["gate"] is None
    assert streaming.get("note", "").strip()


def test_real_catalog_streaming_carries_the_plugin_secret_as_a_file_path():
    """O segredo do plugin é lido de um arquivo: o valor nunca entra no catálogo."""
    streaming = _streaming()
    assert streaming["header_up"] == {"X-Remote-Auth-Secret": "/etc/caddy/streaming-sso-secret"}
    assert all(v.startswith("/") for v in streaming["header_up"].values())
    assert "streaming-sso-secret" in REAL_CATALOG.read_text(encoding="utf-8")


def test_real_nas_caddy_streaming_has_forward_auth_and_remote_headers():
    """O Caddy do NAS faz forward_auth, copia os Remote-* do Authelia e injeta o segredo."""
    block = _nas_block()
    assert "bind 192.0.2.10" in block
    assert "forward_auth 192.0.2.10:9091" in block
    assert "uri /api/authz/forward-auth" in block
    assert "copy_headers Remote-User Remote-Groups Remote-Name Remote-Email" in block
    assert "header_up X-Remote-Auth-Secret {file./etc/caddy/streaming-sso-secret}" in block
    assert "reverse_proxy 127.0.0.1:8096" in block
    # Guest: sem gate de IP (a ACL da tailnet decide) e sem bypass de login.
    assert "import admin-ips.caddy" not in block
    assert "bypass" not in block


def test_real_nas_caddy_streaming_does_not_leak_remote_headers_to_browser():
    """Remote-* e o segredo vão só na requisição ao Streaming; nenhum `header` de resposta os expõe."""
    block = _nas_block()
    response_headers = [
        line.strip() for line in block.splitlines()
        if line.strip().startswith("header ")
    ]
    assert response_headers == []
