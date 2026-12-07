"""O painel no render da VPS: vps.yaml, extra-records e internal.caddy.

O serviço não entra no Caddy da VPS: ele escuta TLS na tailnet e verifica o
certificado de aparelho. O render só o declara no `vps.yaml` e no DNS interno.
"""

from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import render  # noqa: E402

VPS = Path(__file__).resolve().parents[1].parents[1] / "files" / "vps"
REAL_DESKTOP = VPS.parent / "desktop" / "services.yaml"
REAL_PEOPLE = VPS / "people.yaml"
REAL_VPS = VPS / "vps.yaml"

DESKTOP = """
domain: example.test
desktop_tailnet_ip: 192.0.2.8
desktop_pc: desktop
authelia:
  upstream: 192.0.2.6:9091
services:
  - name: streaming
    host: streaming
    port: 8096
    exposure: guest
    login: app
    note: exceção testada.
"""

PEOPLE = """
node_tags:
  desktop: "tag:homedesktop"
tags:
  "tag:homedesktop": [admins]
people:
  - name: Fulano
    groups: [admins]
"""

VPS = """
vps_tailnet_ip: 192.0.2.6
apps:
  - name: apps
    host: apps
    port: 8700
"""

PAINEL = """
painel:
  host: painel
  port: 8710
  bind: 192.0.2.6
"""


def _paths(tmp_path: Path, vps: str):
    desktop = tmp_path / "services.yaml"
    desktop.write_text(textwrap.dedent(DESKTOP), encoding="utf-8")
    people = tmp_path / "people.yaml"
    people.write_text(textwrap.dedent(PEOPLE), encoding="utf-8")
    vps_file = tmp_path / "vps.yaml"
    vps_file.write_text(textwrap.dedent(vps), encoding="utf-8")
    return desktop, people, vps_file


def load(tmp_path: Path, vps: str = VPS + PAINEL):
    return render.load_catalog(*_paths(tmp_path, vps))


def test_real_vps_declares_the_panel():
    catalog = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS)
    assert catalog["painel"] == {"host": "painel", "port": 8710, "bind": "192.0.2.6"}


def test_extra_records_points_the_panel_to_the_vps_tailnet(tmp_path):
    records = {r["name"]: r for r in json.loads(render.render_extra_records(load(tmp_path)))}
    assert records["painel.example.test"] == {
        "name": "painel.example.test", "type": "A", "value": "192.0.2.6",
    }


def test_internal_caddy_does_not_proxy_the_panel(tmp_path):
    text = render.render_vps_caddy(load(tmp_path))
    assert "apps.example.test {" in text
    assert "painel.example.test {" not in text
    assert "painel" in text  # o comentário diz por que ele não está aqui


def test_panel_is_optional(tmp_path):
    catalog = render.load_catalog(*_paths(tmp_path, VPS))
    assert catalog["painel"] is None
    names = [r["name"] for r in json.loads(render.render_extra_records(catalog))]
    assert "painel.example.test" not in names


def test_rejects_panel_bind_outside_the_tailnet(tmp_path):
    with pytest.raises(render.CatalogError, match="bind"):
        load(tmp_path, VPS + PAINEL.replace("192.0.2.6", "127.0.0.1"))


def test_rejects_panel_port_invalid(tmp_path):
    with pytest.raises(render.CatalogError, match="port"):
        load(tmp_path, VPS + PAINEL.replace("port: 8710", "port: 0"))


def test_rejects_panel_host_clashing_with_an_app(tmp_path):
    with pytest.raises(render.CatalogError, match="repetido"):
        load(tmp_path, VPS + PAINEL.replace("host: painel", "host: apps"))


def test_rejects_panel_not_a_map(tmp_path):
    with pytest.raises(render.CatalogError, match="mapa"):
        load(tmp_path, VPS + "painel: painel\n")


def test_main_real_inputs_write_panel_record(tmp_path):
    out = tmp_path / "out"
    assert render.main([str(out), "--date", "2026-12-01"]) == 0
    records = {r["name"]: r["value"] for r in json.loads((out / "extra-records.json").read_text())}
    assert records["painel.example.test"] == "192.0.2.6"
