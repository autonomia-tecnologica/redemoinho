"""Fixtures dos YAMLs e helpers comuns aos testes do netmap."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
SERVICES = ROOT / "services"
SERVICE = SERVICES / "local-server" / "netmap"
if str(SERVICE) not in sys.path:
    sys.path.insert(0, str(SERVICE))

CATALOG = """\
domain: example.test
trusted_device_tailnet_ip: 192.0.2.1
trusted_device_pc: desktop
nodes:
  desktop: 192.0.2.1
  nas: 192.0.2.6
authelia:
  upstream: 192.0.2.2:9091
services:
  - name: webapp
    node: nas
    host: webapp
    label: Webapp
    description: Filmes e séries
    port: 8096
    exposure: guest
    login: app
    note: app de celular.
  - name: lauda
    host: lauda
    label: Lauda
    port: 49374
    exposure: admin
  - name: sync
    node: nas
    port: 22000
    exposure: local
    note: protocolo do Syncthing.
"""

PEOPLE = """\
node_tags:
  desktop: "tag:homedesktop"
  nas: "tag:homenas"
tags:
  "tag:homedesktop": [admins]
  "tag:homenas": [admins]
people:
  - name: pessoa
    groups: [admins]
  - name: visitante
    groups: [guest]
"""

VPS = """\
border_server_tailnet_ip: 192.0.2.2
apps:
  - name: apps
    host: apps
    port: 8700
api:
  host: api
  port: 8710
  bind: 192.0.2.2
"""


def write_inputs(
    tmp_path: Path,
    catalog: str = CATALOG,
    people: str = PEOPLE,
    vps: str = VPS,
) -> tuple[Path, Path, Path]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, text in (("services.yaml", catalog), ("people.yaml", people), ("vps.yaml", vps)):
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        paths.append(path)
    return paths[0], paths[1], paths[2]


@pytest.fixture
def inputs(tmp_path: Path) -> tuple[Path, Path, Path]:
    return write_inputs(tmp_path)
