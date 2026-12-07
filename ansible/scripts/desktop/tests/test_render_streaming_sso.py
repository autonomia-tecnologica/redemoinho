"""Streaming atrás do Authelia: forward_auth one_factor e SSO por header confiável.

O catálogo usa `login: authelia` e `remote_user_map`: o Caddy copia
`Remote-User`/`Remote-Groups` do Authelia e troca o usuário por `rafael` (admins)
ou `visitante` (qualquer outro grupo autenticado), que o plugin
StreamingSecurity assina por confiar no proxy. O guest segue no `visitante`.

Rodar: pytest ansible/scripts/desktop/tests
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
    return text.split("streaming.example.test {", 1)[1].split("\n}\n", 1)[0]


def test_real_catalog_streaming_is_guest_authelia_on_nas():
    """Item 252: saiu o `login: app`; o Streaming é guest com o Authelia (um fator), no NAS."""
    streaming = _streaming()
    assert streaming["host"] == "streaming"
    assert streaming["node"] == "nas"
    assert streaming["port"] == 8096
    assert streaming["exposure"] == "guest"
    assert streaming["login"] == "authelia"
    assert streaming["gate"] is None
    assert streaming.get("note", "").strip()


def test_real_catalog_streaming_maps_groups_to_native_users():
    """O catálogo declara a troca de grupo por usuário nativo, sem segredo em arquivo."""
    streaming = _streaming()
    assert streaming["remote_user_map"] == {
        "header": "Remote-Groups",
        "admin_group": "admins",
        "admin": "rafael",
        "guest": "visitante",
        "guest_group": "guest",
    }
    assert "header_up" not in streaming or not streaming["header_up"]
    assert "streaming-sso-secret" not in REAL_CATALOG.read_text(encoding="utf-8")


def test_real_nas_caddy_streaming_has_forward_auth_and_remote_headers():
    """O Caddy do NAS faz forward_auth, copia os Remote-* e troca o usuário por grupo."""
    block = _nas_block()
    assert "bind 192.0.2.5" in block
    assert "route {" in block
    assert "@streaming_public" in block
    assert "path /System/Info/Public /QuickConnect/Enabled /Branding/Configuration /Users/Public" in block
    assert "handle @streaming_public" in block
    assert block.index("handle @streaming_public") < block.index("forward_auth")
    assert "forward_auth 192.0.2.6:9091" in block
    assert "uri /api/authz/forward-auth" in block
    assert "copy_headers Remote-User Remote-Groups Remote-Name Remote-Email" in block
    assert "header_up -Authorization" in block
    assert "@streaming_admin" in block
    assert "header Remote-Groups *admins*" in block
    assert "handle @streaming_admin" in block
    assert "header_up Remote-User rafael" in block
    assert "header_up Remote-Groups admins" in block
    assert "header_up Remote-User visitante" in block
    assert "header_up Remote-Groups guest" in block
    assert "reverse_proxy 127.0.0.1:8096" in block
    # Guest: sem gate de IP (a ACL da tailnet decide) e sem bypass de login.
    assert "import admin-ips.caddy" not in block
    assert "bypass" not in block


def test_real_nas_caddy_streaming_does_not_leak_remote_headers_to_browser():
    """Remote-* só vão na requisição ao Streaming; nenhuma resposta os expõe."""
    block = _nas_block()
    assert "X-Remote-Auth-Secret" not in block
    assert "header_up Remote-User" in block
