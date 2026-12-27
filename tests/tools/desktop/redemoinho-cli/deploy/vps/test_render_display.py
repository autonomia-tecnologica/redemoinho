"""Render da VPS: label/description do catálogo do desktop vão para o apps.json; tags viram grupo.

Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/vps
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

import render_border_server as render  # noqa: E402

VPS = ROOT / "ansible" / "files" / "border-server"
REAL_ENABLED = ("vaultwarden", "adguard", "uptime-kuma", "metrics", "ntfy", "radicale",
               "syncthing", "syncthing-sync", "languagetool", "lute", "api")
REAL_DESKTOP = VPS.parent / "trusted-device" / "services.yaml"
REAL_PEOPLE = VPS / "people.yaml"
REAL_VPS = VPS / "vps.yaml"

DESKTOP = """
domain: example.test
trusted_device_tailnet_ip: 192.0.2.8
trusted_device_pc: desktop
nodes:
  desktop: 192.0.2.8
  nas: 192.0.2.5
authelia:
  upstream: 192.0.2.5:9092
services:
  - name: webapp
    host: webapp
    port: 8096
    exposure: guest
    login: app
    note: exceção testada (login do próprio app).
    label: Webapp
    description: Filmes e séries
  - name: adminapp
    host: adminapp
    port: 8989
    exposure: admin
    login: authelia
"""

VPS = """
border_server_tailnet_ip: 192.0.2.6
"""

PEOPLE = """
node_tags:
  desktop: "tag:homedesktop"
tags:
  "tag:homedesktop": [admins]
people:
  - name: Fulano
    groups: [admins]
  - name: joao
    groups: [guest]
"""


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(textwrap.dedent(text), encoding="utf-8")
    return path


def _load(tmp_path: Path, desktop: str = DESKTOP, people: str = PEOPLE, vps: str = VPS) -> dict:
    return render.load_catalog(
        _write(tmp_path, "services.yaml", desktop),
        _write(tmp_path, "people.yaml", people),
        _write(tmp_path, "vps.yaml", vps),
    )


def _apps(catalog: dict) -> dict:
    return {a["name"]: a for a in json.loads(render.render_apps(catalog, "2026-11-16"))["apps"]}


def test_label_and_description_copied_to_apps_json(tmp_path):
    by_name = _apps(_load(tmp_path))
    assert by_name["webapp"]["label"] == "Webapp"
    assert by_name["webapp"]["description"] == "Filmes e séries"


def test_missing_label_is_omitted_so_the_app_falls_back_to_name(tmp_path):
    adminapp = _apps(_load(tmp_path))["adminapp"]
    assert "label" not in adminapp and "description" not in adminapp
    assert adminapp["name"] == "adminapp"


def test_real_labels_match_the_agreed_names():
    cat = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS, enabled=REAL_ENABLED)
    got = {a["name"]: (a.get("label"), a.get("description")) for a in _apps(cat).values()}
    assert got == {
        "languagetool": ("LanguageTool", "Corretor de textos"),
        "lute": ("Lute", "Leitura de idiomas com revisão"),
        "radicale": ("Radicale", "Agenda, contatos e tarefas"),
        "vaultwarden": ("Vaultwarden", "Cofre de senhas"),
        "adguard": ("AdGuard", "DNS Seguro"),
    }



def test_blank_label_is_rejected(tmp_path):
    with pytest.raises(render.CatalogError, match="label"):
        _load(tmp_path, desktop=DESKTOP.replace("label: Webapp", 'label: "  "'))


def test_non_text_description_is_rejected(tmp_path):
    with pytest.raises(render.CatalogError, match="description"):
        _load(tmp_path, desktop=DESKTOP.replace("description: Filmes e séries", "description: [x]"))


def test_tag_maps_to_groups_in_the_catalog(tmp_path):
    """A tag vira grupo na policy; o apps.json não carrega pessoas (o Remote-Groups do Authelia decide)."""
    catalog = _load(tmp_path, people=PEOPLE)
    assert catalog["tags"]["tag:homedesktop"] == ["admins"]
    assert "people" not in json.loads(render.render_apps(catalog, "2026-11-16"))


def test_real_homedesktop_tag_is_admins():
    cat = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS)
    assert cat["tags"] == {"tag:homedesktop": ["admins"], "tag:homenas": ["admins"]}


def test_tag_without_prefix_is_rejected(tmp_path):
    people = PEOPLE.replace('"tag:homedesktop": [admins]', "homedesktop: [admins]")
    with pytest.raises(render.CatalogError, match="tag inválida"):
        _load(tmp_path, people=people)


def test_tag_with_unknown_group_is_rejected(tmp_path):
    people = PEOPLE.replace("[admins]", "[donos]", 1)
    with pytest.raises(render.CatalogError, match="grupos inválidos"):
        _load(tmp_path, people=people)
