"""Testes do guests.py (edição do catálogo e do users.yml usados por guest-add e guest-revoke).

Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/vps (venv de scratch; pytest não vem no sistema).
Só funções puras: nada de sops, docker ou VPS aqui.
"""

from __future__ import annotations

import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

import pytest
import yaml

DEPLOY = ROOT / "tools" / "desktop" / "redemoinho-cli" / "deploy"
SCRIPTS = DEPLOY / "vps"
sys.path.insert(0, str(SCRIPTS))

import guests  # noqa: E402
import render_border_server as render  # noqa: E402

CATALOG = ROOT / "ansible" / "files" / "border-server" / "people.yaml"
REAL_DESKTOP = ROOT / "ansible" / "files" / "trusted-device" / "services.yaml"
REAL_VPS = ROOT / "ansible" / "files" / "border-server" / "vps.yaml"
DIGEST = "$argon2id$v=19$m=65536,t=3,p=4$AAAA$BBBB"

SMALL = """\
domain: example.test
services:
  - name: webapp
    host: webapp
    port: 8096
    exposure: guest
    login: app

people:
  - name: Fulano
    groups: [admins]
  - name: joao
    groups: [guest]
"""


def test_catalog_add_appends_inside_people():
    out = guests.catalog_add(SMALL, "ana", ["guest"])
    data = yaml.safe_load(out)
    assert [p["name"] for p in data["people"]] == ["Fulano", "joao", "ana"]
    assert data["people"][-1]["groups"] == ["guest"]
    assert data["services"] == yaml.safe_load(SMALL)["services"]


def test_catalog_add_rejects_existing_and_bad_group():
    with pytest.raises(SystemExit):
        guests.catalog_add(SMALL, "joao", ["guest"])
    with pytest.raises(SystemExit):
        guests.catalog_add(SMALL, "ana", ["admins"])  # guest nunca entra em admins por aqui
    with pytest.raises(SystemExit):
        guests.catalog_add(SMALL, "ana", [])


def test_catalog_remove_drops_only_that_block():
    out = guests.catalog_remove(SMALL, "joao")
    data = yaml.safe_load(out)
    assert [p["name"] for p in data["people"]] == ["Fulano"]
    assert "Fulano" in out and "groups: [admins]" in out


def test_catalog_remove_missing_exits():
    with pytest.raises(SystemExit):
        guests.catalog_remove(SMALL, "ninguem")


def test_people_must_be_last_top_level_key():
    text = SMALL + "\nextra_depois:\n  x: 1\n"
    with pytest.raises(SystemExit):
        guests.catalog_add(text, "ana", ["guest"])


def test_real_catalog_add_then_remove_roundtrip_renders(tmp_path):
    text = CATALOG.read_text(encoding="utf-8")
    added = guests.catalog_add(text, "zz-teste", ["guest"])
    removed = guests.catalog_remove(added, "zz-teste")
    assert yaml.safe_load(removed)["people"] == yaml.safe_load(text)["people"]
    # o catálogo com a pessoa nova ainda passa no load_catalog (render)
    p = tmp_path / "people.yaml"
    p.write_text(added, encoding="utf-8")
    cat = render.load_catalog(REAL_DESKTOP, p, REAL_VPS)
    assert any(x["name"] == "zz-teste" for x in cat["people"])


def _secrets_doc(users_yaml: str) -> dict:
    return {"outra_chave": "valor", "vpn_authelia_users_yml": users_yaml}


BASE_USERS = yaml.safe_dump({"users": {"fulano": {"displayname": "Fulano", "password": DIGEST,
                                                   "groups": ["vpn", "admins"]}}})


def test_users_add_adds_entry_with_vpn_group_and_keeps_others():
    env = {"GUEST_NAME": "ana", "GUEST_DIGEST": DIGEST, "GUEST_DISPLAY": "Ana", "GUEST_EMAIL": "ana@example.test"}
    doc = guests.users_add(_secrets_doc(BASE_USERS), env)
    inner = yaml.safe_load(doc["vpn_authelia_users_yml"])
    assert inner["users"]["ana"] == {"displayname": "Ana", "password": DIGEST,
                                     "email": "ana@example.test", "groups": ["vpn"]}
    assert inner["users"]["fulano"]["groups"] == ["vpn", "admins"]
    assert doc["outra_chave"] == "valor"


def test_users_add_refuses_duplicate_and_bad_digest():
    env = {"GUEST_NAME": "fulano", "GUEST_DIGEST": DIGEST}
    with pytest.raises(SystemExit):
        guests.users_add(_secrets_doc(BASE_USERS), env)
    env = {"GUEST_NAME": "ana", "GUEST_DIGEST": "texto-puro"}
    with pytest.raises(SystemExit):
        guests.users_add(_secrets_doc(BASE_USERS), env)


def test_users_remove_drops_entry_and_tolerates_absent(capsys):
    doc = guests.users_remove(_secrets_doc(BASE_USERS), {"GUEST_NAME": "fulano"})
    assert yaml.safe_load(doc["vpn_authelia_users_yml"]) == {"users": {}}
    again = guests.users_remove(doc, {"GUEST_NAME": "fulano"})
    assert "não estava" in capsys.readouterr().err
    assert again == doc


def test_invalid_name_rejected():
    with pytest.raises(SystemExit):
        guests.check_name("Bad Name")
    with pytest.raises(SystemExit):
        guests.check_name("a")
    assert guests.check_name("ana-2") == "ana-2"
