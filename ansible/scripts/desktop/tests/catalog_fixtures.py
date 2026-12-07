"""Catálogos e helpers de fixture compartilhados pelos testes do render do desktop.

Não é `test_*.py`: o pytest não coleta este arquivo. tirou daqui a duplicação
que empurrava `test_render.py` acima do freio de tamanho (`tests/test_architecture.py`).
"""

from __future__ import annotations

import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
DESKTOP_PC = SCRIPTS.parents[1] / "files" / "desktop"
REAL_CATALOG = DESKTOP_PC / "services.yaml"

MINIMAL = """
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
    note: exceção testada (login do próprio app).
  - name: filebrowser
    host: arquivos
    port: 8091
    exposure: guest
    login: none
    note: exceção testada (serviço sem dado sensível de conta).
  - name: series-manager
    host: series-manager
    port: 8989
    exposure: admin
    login: authelia
  - name: pwa
    host: pwa
    port: 8765
    exposure: admin
    login: authelia
    bypass_paths: [/sw.js, /icons/*]
    header_up:
      X-App-Gate: /run/secrets/app_gate
  - name: torrent-client
    port: 9091
    exposure: local
"""

TWO_NODES = MINIMAL.replace(
    "desktop_pc: desktop\n",
    "desktop_pc: desktop\nnodes:\n  desktop: 192.0.2.8\n  nas: 192.0.2.5\n",
) + """  - name: testnas
    host: testnas
    port: 8100
    exposure: guest
    login: none
    note: exceção testada.
    node: nas
"""


def write_catalog(tmp_path: Path, text: str = MINIMAL) -> Path:
    path = tmp_path / "services.yaml"
    path.write_text(textwrap.dedent(text), encoding="utf-8")
    return path
