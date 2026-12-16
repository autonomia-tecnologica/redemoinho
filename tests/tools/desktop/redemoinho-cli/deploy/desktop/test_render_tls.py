"""Ponto de troca do TLS do Caddy do NAS no render: `dns01` é a produção, `static` só o lab.

Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/desktop.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[5] / "tools" / "desktop" / "redemoinho-cli" / "deploy" / "desktop"))

import render  # noqa: E402
from catalog_fixtures import REAL_ENABLED, REAL_CATALOG  # noqa: E402


def test_nas_caddy_tls_default_is_dns01_and_unknown_mode_is_refused(monkeypatch):
    """Sem CADDY_TLS o render é o de produção (DNS-01); valor desconhecido falha fechado."""
    monkeypatch.delenv("CADDY_TLS", raising=False)
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    assert data["tls_mode"] == "dns01"
    text = render.render_desktop_caddy(data, "nas")
    assert "acme_dns {$DNS_PROVIDER} {env.DNS_API_TOKEN}" in text
    assert "tls-server" not in text
    monkeypatch.setenv("CADDY_TLS", "acme")
    with pytest.raises(render.CatalogError, match="CADDY_TLS"):
        render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)


def test_nas_caddy_tls_static_serves_the_file_certificate_on_every_site(monkeypatch, tmp_path):
    """`static` (só o lab): sem acme_dns nem token; todo site serve o certificado de /etc/caddy, e o
    Redemoinho mantém o client_auth no mesmo bloco `tls`."""
    monkeypatch.setenv("CADDY_TLS", "static")
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    text = render.render_desktop_caddy(data, "nas")
    assert "acme_dns" not in text and "DNS_API_TOKEN" not in text
    sites = [l for l in text.splitlines() if l.endswith(" {") and not l.startswith(("(", "\t", "{"))]
    static = "tls /etc/caddy/tls-server.crt /etc/caddy/tls-server.key"
    assert text.count(f"\n\t{static}") == len(sites)
    block = text.split("api.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert f"\t{static} {{\n\t\tclient_auth {{" in block
    assert "trust_pool file /etc/caddy/redemoinho-ca.pem" in block
    assert render.main([str(tmp_path), "--node", "nas"]) == 0
    files = (tmp_path / render.TLS_FILES_NAME).read_text(encoding="utf-8").split()
    assert files == ["redemoinho-ca.pem", "tls-server.crt", "tls-server.key"]


def test_nas_caddy_tls_static_is_refused_outside_the_test_domain(monkeypatch):
    """Freio: produção nunca usa `static`; só o domínio `.test` (reservado) do lab passa."""
    monkeypatch.setenv("CADDY_TLS", "static")
    for domain in ("example.com", "lab.test.example.com"):
        monkeypatch.setenv("VPN_DOMAIN", domain)
        with pytest.raises(render.CatalogError, match="lab"):
            render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
