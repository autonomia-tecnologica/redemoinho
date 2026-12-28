"""Catálogos e helpers de fixture compartilhados pelos testes do render do desktop.

Não é `test_*.py`: o pytest não coleta este arquivo. tirou daqui a duplicação
que empurrava `test_render.py` acima do freio de tamanho (`tests/test_architecture.py`).
"""

from __future__ import annotations

import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
DEPLOY = ROOT / "tools" / "desktop" / "redemoinho-cli" / "deploy"
SCRIPTS = DEPLOY / "desktop"
DESKTOP_PC = ROOT / "ansible" / "files" / "trusted-device"
REAL_CATALOG = DESKTOP_PC / "services.yaml"
# Nomes do catálogo real: todo serviço declarado, que é o que a instância liga (`SERVICES_ENABLED`).
REAL_ENABLED = ("vaultwarden", "adguard", "uptime-kuma", "metrics", "ntfy", "radicale",
                "syncthing", "syncthing-sync", "languagetool", "lute", "api")

MINIMAL = """
domain: example.test
trusted_device_tailnet_ip: 192.0.2.8
trusted_device_pc: desktop
authelia:
  upstream: 192.0.2.6:9091
services:
  - name: webapp
    host: webapp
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
  - name: adminapp
    host: adminapp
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
  - name: localapp
    port: 9091
    exposure: local
"""

TWO_NODES = MINIMAL.replace(
    "trusted_device_pc: desktop\n",
    "trusted_device_pc: desktop\nnodes:\n  desktop: 192.0.2.8\n  nas: 192.0.2.5\n",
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
