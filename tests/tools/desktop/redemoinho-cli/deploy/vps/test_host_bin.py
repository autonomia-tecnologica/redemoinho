"""Testes de host/bin: node-map.sh com a tag do catálogo (tags: -> admins).

O gate de IP de admin não é mais da VPS: está em tools/desktop/redemoinho-cli/deploy/desktop/gates.py.

Usam um `headscale` falso (HEADSCALE_CMD) que imprime uma lista de nós fixa, e o modo --dry-run,
que não grava nada nem recarrega o Caddy. Precisam de jq e de bash; sem jq, pulam.
Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/vps
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

import pytest

DEPLOY = ROOT / "tools" / "desktop" / "redemoinho-cli" / "deploy"
SCRIPTS = DEPLOY / "vps"
sys.path.insert(0, str(SCRIPTS))

import render_vps as render  # noqa: E402

HOST_BIN = ROOT / "ansible" / "files" / "vps" / "host" / "bin"

pytestmark = pytest.mark.skipif(shutil.which("jq") is None, reason="precisa de jq")

NODES = [
    # desktop: user Fulano, mas tagueado com tag:homedesktop (estação, vira admins).
    {"name": "desktop", "user": {"name": "Fulano"}, "ip_addresses": ["192.0.2.8", "fd7a::1"],
     "tags": ["tag:homedesktop"]},
    # notebook do Fulano, sem tag: vale pelo user (admins).
    {"name": "notebook", "user": {"name": "Fulano"}, "ip_addresses": ["192.0.2.3"]},
    # guest, sem tag: vale pelo user (guest, não admins).
    {"name": "tv-joao", "user": {"name": "joao"}, "ip_addresses": ["192.0.2.1"]},
    # Nó só com a tag, sem user: prova o caminho tag -> admins (sem a tag, ficaria de fora).
    {"name": "estacao", "user": {"name": ""}, "ip_addresses": ["192.0.2.2"],
     "forced_tags": ["tag:homedesktop"]},
    # VPS: tag:proxy não está no mapa de tags, então vale pelo user (sem user aqui).
    {"name": "vps", "user": {"name": ""}, "ip_addresses": ["192.0.2.6"],
     "forced_tags": ["tag:proxy"]},
]


def _fake_headscale(tmp_path: Path) -> str:
    nodes = tmp_path / "nodes.json"
    nodes.write_text(json.dumps(NODES), encoding="utf-8")
    fake = tmp_path / "headscale-fake.sh"
    fake.write_text(f"#!/usr/bin/env bash\ncat {nodes}\n", encoding="utf-8")
    fake.chmod(0o755)
    return str(fake)


def _apps_dir(tmp_path: Path) -> Path:
    """apps.json real (render com o catálogo do repo): traz people com tag:homedesktop -> admins."""
    out = tmp_path / "apps"
    out.mkdir()
    render.main([str(out), "--date", "2026-11-16"])
    return out


def _run(script: str, env: dict, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(HOST_BIN / script), *args],
        env={"PATH": "/usr/bin:/bin", **env},
        capture_output=True, text=True, check=False,
    )


def test_node_map_tags_the_homedesktop_as_its_tag(tmp_path):
    apps = _apps_dir(tmp_path)
    res = _run("node-map.sh", {"APPS_DIR": str(apps), "HEADSCALE_CMD": _fake_headscale(tmp_path)},
               "--dry-run")
    assert res.returncode == 0, res.stderr
    mapping = json.loads(res.stdout)
    assert mapping["192.0.2.8"] == "tag:homedesktop"
    assert mapping["192.0.2.2"] == "tag:homedesktop"
    assert mapping["192.0.2.3"] == "Fulano"
    assert mapping["192.0.2.1"] == "joao"
    assert mapping["192.0.2.6"] == ""


def test_node_map_without_apps_json_falls_back_to_user(tmp_path):
    empty = tmp_path / "vazio"
    empty.mkdir()
    res = _run("node-map.sh", {"APPS_DIR": str(empty), "HEADSCALE_CMD": _fake_headscale(tmp_path)},
               "--dry-run")
    assert res.returncode == 0, res.stderr
    mapping = json.loads(res.stdout)
    assert mapping["192.0.2.8"] == "Fulano"


def test_node_map_real_apps_json_has_no_files_group(tmp_path):
    """Fatia 68: o apps.json real não tem o grupo files; o app só vê admins e guest."""
    apps = _apps_dir(tmp_path)
    data = json.loads((apps / "apps.json").read_text(encoding="utf-8"))
    assert all("files" not in a["groups"] for a in data["apps"])
    assert all("files" not in groups for groups in data["people"].values())
