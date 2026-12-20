"""Teste do Beszel (metrics) no desktop-nas.caddy: item 401, serviço só interno."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools" / "desktop" / "redemoinho-cli" / "deploy" / "desktop"))

import render  # noqa: E402
from catalog_fixtures import REAL_ENABLED, REAL_CATALOG  # noqa: E402


def test_real_catalog_metrics_is_internal_without_route():
    """O hub do Beszel saiu do Caddy e do Authelia (401).

    A tela de administração `/_/` e o header confiável do Authelia não existem mais: o hub escuta
    só em 127.0.0.1:8090 e é lido pelo Redemoinho no loopback, com token próprio.
    """
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    metrics = next(s for s in data["services"] if s["name"] == "metrics")
    assert metrics["exposure"] == "internal"
    assert "host" not in metrics
    assert "bypass_paths" not in metrics
    assert "auth_strip_headers" not in metrics
    text = render.render_desktop_caddy(data, "nas")
    assert "metrics.example.test" not in text
    assert "127.0.0.1:8090" not in text
