"""Teste do bypass da tela de administração do Beszel no desktop-nas.caddy."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import render  # noqa: E402
from catalog_fixtures import REAL_CATALOG  # noqa: E402


def test_real_catalog_metrics_admin_ui_bypasses_authelia_under_gate():
    """Item 179: `/_/` vai direto ao hub, sob o gate de IP.

    O `Remote-Email` do Authelia derrubava a sessão do superusuário; o bypass tira o forward_auth,
    mas o gate de IP continua no handle de `/_/*` e a rota normal (`/`) segue com Authelia.
    """
    data = render.load_catalog(REAL_CATALOG)
    metrics = next(s for s in data["services"] if s["name"] == "metrics")
    assert metrics["bypass_paths"] == ["/_/*"]
    text = render.render_desktop_caddy(data, "nas")
    block = text.split("metrics.example.test {", 1)[1].split("\n}\n", 1)[0]
    bypass = block.split("handle @metrics_bypass {", 1)[0]
    assert "path /_/*" in bypass
    assert "import admin-ips.caddy" in bypass
    assert "forward_auth" not in bypass
    assert "reverse_proxy 127.0.0.1:8090" in block.split("handle @metrics_bypass {", 1)[1]
    assert "import admin-ips.caddy" in block.split("handle @metrics {", 1)[0]
    assert "forward_auth 192.0.2.6:9091" in block.split("handle @metrics {", 1)[1]
    assert "respond 404" in block
