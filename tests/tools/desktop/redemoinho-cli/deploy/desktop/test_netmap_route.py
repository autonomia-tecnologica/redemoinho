"""O mapa da rede não é serviço do catálogo: ele vira tela do Redemoinho (item 475).

O código em `services/local-server/netmap/` fica para o Redemoinho; o catálogo não declara `netmap`, então o
render não gera `map.<dominio>` e o `apps.json` não lista o mapa.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[5] / "tools" / "desktop" / "redemoinho-cli" / "deploy" / "desktop"))

import render  # noqa: E402
from catalog_fixtures import REAL_ENABLED, REAL_CATALOG  # noqa: E402


def test_real_catalog_has_no_netmap_route():
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    assert "netmap" not in {s["name"] for s in data["services"]}
    assert "map" not in {s.get("host") for s in data["services"]}
    text = render.render_desktop_caddy(data, "nas")
    assert "map.example.test {" not in text
