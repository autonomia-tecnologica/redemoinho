"""O painel no render: serviço do catálogo no NAS, DNS e apps.json.

Depois do `arch-135` a API do painel é um serviço do catálogo do desktop no nó
`nas`; o render da VPS só a enxerga pelo catálogo e não a põe no Caddy nem no
portal. O A de `painel.<dominio>` aponta para o IP do NAS.
"""

from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

import pytest

DEPLOY = ROOT / "tools" / "desktop" / "redemoinho-cli" / "deploy"
SCRIPTS = DEPLOY / "vps"
sys.path.insert(0, str(SCRIPTS))

import render_vps as render  # noqa: E402

VPS = ROOT / "ansible" / "files" / "vps"
REAL_DESKTOP = VPS.parent / "desktop" / "services.yaml"
REAL_PEOPLE = VPS / "people.yaml"
REAL_VPS = VPS / "vps.yaml"

DESKTOP = """
domain: example.test
desktop_tailnet_ip: 192.0.2.8
desktop_pc: desktop
nodes:
  desktop: 192.0.2.8
  nas: 192.0.2.5
authelia:
  upstream: 192.0.2.6:9091
services:
  - name: panel-api
    node: nas
    host: painel
    port: 8711
    exposure: guest
    login: none
    app: false
    note: mTLS no Caddy do NAS.
"""

PEOPLE = """
node_tags:
  desktop: "tag:homedesktop"
  nas: "tag:homenas"
tags:
  "tag:homedesktop": [admins]
  "tag:homenas": [admins]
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


def _paths(tmp_path: Path, vps: str):
    desktop = tmp_path / "services.yaml"
    desktop.write_text(textwrap.dedent(DESKTOP), encoding="utf-8")
    people = tmp_path / "people.yaml"
    people.write_text(textwrap.dedent(PEOPLE), encoding="utf-8")
    vps_file = tmp_path / "vps.yaml"
    vps_file.write_text(textwrap.dedent(vps), encoding="utf-8")
    return desktop, people, vps_file


def load(tmp_path: Path, vps: str = VPS):
    return render.load_catalog(*_paths(tmp_path, vps))


def test_real_vps_no_longer_declares_the_panel():
    catalog = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS)
    assert "painel" not in catalog


def test_extra_records_points_the_panel_to_the_nas(tmp_path):
    records = {r["name"]: r for r in json.loads(render.render_extra_records(load(tmp_path)))}
    assert records["painel.example.test"] == {
        "name": "painel.example.test", "type": "A", "value": "192.0.2.5",
    }


def test_internal_caddy_does_not_proxy_the_panel(tmp_path):
    text = render.render_vps_caddy(load(tmp_path))
    assert "apps.example.test {" in text
    assert "painel.example.test {" not in text


def test_apps_json_does_not_list_the_panel(tmp_path):
    data = json.loads(render.render_apps(load(tmp_path), "2026-12-01"))
    assert "panel-api" not in {app["name"] for app in data["apps"]}


def test_main_real_inputs_write_panel_record_to_nas(tmp_path):
    out = tmp_path / "out"
    assert render.main([str(out), "--date", "2026-12-01"]) == 0
    records = {r["name"]: r["value"] for r in json.loads((out / "extra-records.json").read_text())}
    assert records["painel.example.test"] == "192.0.2.5"
    assert "painel.example.test {" not in (out / "internal.caddy").read_text(encoding="utf-8")
