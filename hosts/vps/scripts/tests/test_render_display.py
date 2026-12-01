"""Render da VPS: label/description do catálogo do desktop vão para o apps.json; tags viram grupo.

Rodar: pytest hosts/vps/scripts/tests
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

VPS = SCRIPTS.parent
REAL_DESKTOP = VPS.parent / "desktop" / "services.yaml"
REAL_PEOPLE = VPS / "people.yaml"
REAL_VPS = VPS / "vps.yaml"

DESKTOP = """
domain: example.test
desktop_tailnet_ip: 192.0.2.10
desktop_pc: desktop
authelia:
  upstream: 192.0.2.10:9091
services:
  - name: streaming
    host: streaming
    port: 8096
    exposure: guest
    login: app
    note: exceção testada (login do próprio app).
    label: Streaming
    description: Filmes e séries
  - name: series-manager
    host: series-manager
    port: 8989
    exposure: admin
    login: authelia
"""

VPS = """
vps_tailnet_ip: 192.0.2.10
apps:
  - name: apps
    host: apps
    port: 8700
"""

PEOPLE = """
node_tags:
  desktop: "tag:homedesktop"
tags:
  "tag:homedesktop": [admins]
people:
  - name: Fulano Exemplo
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
    assert by_name["streaming"]["label"] == "Streaming"
    assert by_name["streaming"]["description"] == "Filmes e séries"


def test_missing_label_is_omitted_so_the_app_falls_back_to_name(tmp_path):
    series-manager = _apps(_load(tmp_path))["series-manager"]
    assert "label" not in series-manager and "description" not in series-manager
    assert series-manager["name"] == "series-manager"


def test_real_labels_match_the_agreed_names():
    cat = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS)
    got = {a["name"]: (a.get("label"), a.get("description")) for a in _apps(cat).values()}
    assert got == {
        "subtitles": ("Subtitles", "Legendas"),
        "books": ("Books", "Biblioteca de livros"),
        "photos": ("Photos", "Fotos e vídeos"),
        "streaming": ("Streaming", "Filmes e séries"),
        "languagetool": ("LanguageTool", "Corretor de textos"),
        "indexer": ("Indexer", "Indexadores"),
        "movie-manager": ("Movie-manager", "Gerência de filmes"),
        "radicale": ("Radicale", "Agenda, contatos e tarefas"),
        "syncthing": ("Syncthing", "Sincronização de pastas"),
        "series-manager": ("Series-manager", "Gerência de séries"),
        "vaultwarden": ("Vaultwarden", "Cofre de senhas"),
        "torrent-client": ("Torrent-client", "Downloads"),
        "visualizer": ("Visualizador", "Visuais para a esteira"),
        "ntfy": ("ntfy", "Notificações push"),
        "adguard": ("AdGuard", "DNS Seguro"),
        "uptime-kuma": ("Status", "Está de pé"),
        "metrics": ("Métricas", "CPU, RAM, disco e containers"),
        "opencode": ("OpenCode", "Sessões de IA"),
        "netmap": ("Mapa", "Nós, serviços e portas"),
        "alertas": ("Alertas", "Alertas da casa"),
        "lauda": ("Lauda", "Editor de texto"),
    }


def test_real_opencode_entry_is_admin_only():
    cat = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS)
    by_name = _apps(cat)
    assert by_name["opencode"] == {
        "name": "opencode",
        "href": "https://opencode.example.org",
        "groups": ["admins"],
        "label": "OpenCode",
        "description": "Sessões de IA",
    }
    # O grupo continua vindo do exposure, não do nome: streaming é `guest` e não fica só em admins.
    assert by_name["streaming"]["groups"] == ["admins", "guest"]


def test_blank_label_is_rejected(tmp_path):
    with pytest.raises(render.CatalogError, match="label"):
        _load(tmp_path, desktop=DESKTOP.replace("label: Streaming", 'label: "  "'))


def test_non_text_description_is_rejected(tmp_path):
    with pytest.raises(render.CatalogError, match="description"):
        _load(tmp_path, desktop=DESKTOP.replace("description: Filmes e séries", "description: [x]"))


def test_tag_maps_to_groups_in_people_of_apps_json(tmp_path):
    catalog = _load(tmp_path, people=PEOPLE)
    people_map = json.loads(render.render_apps(catalog, "2026-11-16"))["people"]
    assert people_map["tag:homedesktop"] == ["admins"]
    assert people_map["Fulano Exemplo"] == ["admins"]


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
