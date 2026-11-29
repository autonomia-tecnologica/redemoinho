"""Testes do amigos.py (edição do catálogo e do users.yml usados por amigo-add e amigo-revoke).

Rodar: pytest hosts/vps/scripts/tests (venv de scratch; pytest não vem no sistema).
Só funções puras: nada de sops, docker ou VPS aqui.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import amigos  # noqa: E402
import render  # noqa: E402

CATALOG = SCRIPTS.parent / "people.yaml"
REAL_DESKTOP = SCRIPTS.parents[1] / "desktop" / "services.yaml"
REAL_VPS = SCRIPTS.parent / "vps.yaml"
DIGEST = "$argon2id$v=19$m=65536,t=3,p=4$AAAA$BBBB"

SMALL = """\
domain: example.org
services:
  - name: streaming
    host: streaming
    port: 8096
    exposure: amigos
    login: app

people:
  - name: Fulano Exemplo
    groups: [admins]
  - name: joao
    groups: [amigos]
"""


def test_catalog_add_appends_inside_people():
    out = amigos.catalog_add(SMALL, "ana", ["amigos"])
    data = yaml.safe_load(out)
    assert [p["name"] for p in data["people"]] == ["Fulano Exemplo", "joao", "ana"]
    assert data["people"][-1]["groups"] == ["amigos"]
    assert data["services"] == yaml.safe_load(SMALL)["services"]


def test_catalog_add_rejects_existing_and_bad_group():
    with pytest.raises(SystemExit):
        amigos.catalog_add(SMALL, "joao", ["amigos"])
    with pytest.raises(SystemExit):
        amigos.catalog_add(SMALL, "ana", ["admins"])  # amigo nunca entra em admins por aqui
    with pytest.raises(SystemExit):
        amigos.catalog_add(SMALL, "ana", [])


def test_catalog_remove_drops_only_that_block():
    out = amigos.catalog_remove(SMALL, "joao")
    data = yaml.safe_load(out)
    assert [p["name"] for p in data["people"]] == ["Fulano Exemplo"]
    assert "Fulano Exemplo" in out and "groups: [admins]" in out


def test_catalog_remove_missing_exits():
    with pytest.raises(SystemExit):
        amigos.catalog_remove(SMALL, "ninguem")


def test_people_must_be_last_top_level_key():
    text = SMALL + "\nextra_depois:\n  x: 1\n"
    with pytest.raises(SystemExit):
        amigos.catalog_add(text, "ana", ["amigos"])


def test_real_catalog_add_then_remove_roundtrip_renders(tmp_path):
    text = CATALOG.read_text(encoding="utf-8")
    added = amigos.catalog_add(text, "zz-teste", ["amigos"])
    removed = amigos.catalog_remove(added, "zz-teste")
    assert yaml.safe_load(removed)["people"] == yaml.safe_load(text)["people"]
    # o catálogo com a pessoa nova ainda passa no load_catalog (render)
    p = tmp_path / "people.yaml"
    p.write_text(added, encoding="utf-8")
    cat = render.load_catalog(REAL_DESKTOP, p, REAL_VPS)
    assert any(x["name"] == "zz-teste" for x in cat["people"])


def _secrets_doc(users_yaml: str) -> dict:
    return {"outra_chave": "valor", "vpn_authelia_users_yml": users_yaml}


BASE_USERS = yaml.safe_dump({"users": {"Fulano Exemplo": {"displayname": "Fulano Exemplo", "password": DIGEST,
                                                   "groups": ["vpn", "admins"]}}})


def test_users_add_adds_entry_with_vpn_group_and_keeps_others():
    env = {"AMIGO_NAME": "ana", "AMIGO_DIGEST": DIGEST, "AMIGO_DISPLAY": "Ana", "AMIGO_EMAIL": "ana@example.test"}
    doc = amigos.users_add(_secrets_doc(BASE_USERS), env)
    inner = yaml.safe_load(doc["vpn_authelia_users_yml"])
    assert inner["users"]["ana"] == {"displayname": "Ana", "password": DIGEST,
                                     "email": "ana@example.test", "groups": ["vpn"]}
    assert inner["users"]["Fulano Exemplo"]["groups"] == ["vpn", "admins"]
    assert doc["outra_chave"] == "valor"


def test_users_add_refuses_duplicate_and_bad_digest():
    env = {"AMIGO_NAME": "Fulano Exemplo", "AMIGO_DIGEST": DIGEST}
    with pytest.raises(SystemExit):
        amigos.users_add(_secrets_doc(BASE_USERS), env)
    env = {"AMIGO_NAME": "ana", "AMIGO_DIGEST": "texto-puro"}
    with pytest.raises(SystemExit):
        amigos.users_add(_secrets_doc(BASE_USERS), env)


def test_users_remove_drops_entry_and_tolerates_absent(capsys):
    doc = amigos.users_remove(_secrets_doc(BASE_USERS), {"AMIGO_NAME": "Fulano Exemplo"})
    assert yaml.safe_load(doc["vpn_authelia_users_yml"]) == {"users": {}}
    again = amigos.users_remove(doc, {"AMIGO_NAME": "Fulano Exemplo"})
    assert "não estava" in capsys.readouterr().err
    assert again == doc


def test_invalid_name_rejected():
    with pytest.raises(SystemExit):
        amigos.check_name("Bad Name")
    with pytest.raises(SystemExit):
        amigos.check_name("a")
    assert amigos.check_name("ana-2") == "ana-2"
