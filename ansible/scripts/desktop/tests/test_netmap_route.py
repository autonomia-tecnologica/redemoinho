"""Teste da rota do mapa da rede no catálogo real."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import render  # noqa: E402
from catalog_fixtures import REAL_CATALOG  # noqa: E402


def test_real_catalog_netmap_is_admin_authelia_on_nas():
    """Item 138: mapa textual da rede no NAS, em 127.0.0.1:8094, atrás do Authelia e do gate admin."""
    data = render.load_catalog(REAL_CATALOG)
    netmap = next(s for s in data["services"] if s["name"] == "netmap")
    assert netmap["host"] == "map"
    assert netmap["node"] == "nas"
    assert netmap["port"] == 8094
    assert netmap["exposure"] == "admin"
    assert netmap["login"] == "authelia"
    text = render.render_desktop_caddy(data, "nas")
    assert "map.example.test {" in text
    block = text.split("map.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert "bind 192.0.2.5" in block
    assert "import admin-ips.caddy" in block
    assert "forward_auth 192.0.2.6:9091" in block
    assert "reverse_proxy 127.0.0.1:8094" in block
