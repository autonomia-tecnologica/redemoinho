"""Fixtures dos YAMLs e helpers comuns aos testes do netmap."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CATALOG = """\
domain: example.test
desktop_tailnet_ip: 192.0.2.10
desktop_pc: desktop
nodes:
  desktop: 192.0.2.10
  nas: 192.0.2.10
authelia:
  upstream: 192.0.2.10:9091
services:
  - name: streaming
    node: nas
    host: streaming
    label: Streaming
    description: Filmes e séries
    port: 8096
    exposure: guest
    login: app
    note: app de celular.
  - name: opencode
    host: opencode
    label: OpenCode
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
  - name: Fulano Exemplo
    groups: [admins]
  - name: visitante
    groups: [guest]
"""

VPS = """\
vps_tailnet_ip: 192.0.2.10
apps:
  - name: apps
    host: apps
    port: 8700
painel:
  host: painel
  port: 8710
  bind: 192.0.2.10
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
