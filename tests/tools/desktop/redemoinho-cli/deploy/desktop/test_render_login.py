"""Testes do login padrão do catálogo do desktop: authelia por omissão.

`login` ausente é authelia (o Caddy gera o forward_auth); a exceção (`oidc`, `app`, `none`) é
explícita e diz o motivo no `note`. Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/desktop (com pytest do uv).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[5] / "tools" / "desktop" / "redemoinho-cli" / "deploy" / "desktop"))

import render  # noqa: E402
from catalog_fixtures import REAL_ENABLED, MINIMAL, REAL_CATALOG, write_catalog  # noqa: E402


# ---------------------------------------------------------------- login padrão


def test_missing_login_defaults_to_authelia(tmp_path):
    """Item 270: `login` ausente é authelia; o Caddy gera o forward_auth."""
    text = MINIMAL.replace("    exposure: admin\n    login: authelia\n", "    exposure: admin\n", 1)
    data = render.load_catalog(write_catalog(tmp_path, text))
    adminapp = next(s for s in data["services"] if s["name"] == "adminapp")
    assert adminapp["login"] == "authelia"
    block = render.render_desktop_caddy(data).split("adminapp.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert "forward_auth 192.0.2.6:9091" in block
    assert "/api/authz/forward-auth" in block


@pytest.mark.parametrize("login", ["oidc", "app", "none"])
def test_login_exception_without_note_is_rejected(tmp_path, login):
    """Item 270: exceção ao padrão authelia sem `note` é erro de catálogo."""
    text = MINIMAL.replace(
        "    port: 8989\n    exposure: admin\n    login: authelia",
        f"    port: 8989\n    exposure: admin\n    login: {login}",
        1,
    )
    with pytest.raises(render.CatalogError, match="exige `note`"):
        render.load_catalog(write_catalog(tmp_path, text))


@pytest.mark.parametrize("login", ["oidc", "app", "none"])
def test_login_exception_with_note_is_accepted(tmp_path, login):
    text = MINIMAL.replace(
        "    port: 8989\n    exposure: admin\n    login: authelia",
        f"    port: 8989\n    exposure: admin\n    login: {login}\n    note: exceção testada",
        1,
    )
    data = render.load_catalog(write_catalog(tmp_path, text))
    adminapp = next(s for s in data["services"] if s["name"] == "adminapp")
    assert adminapp["login"] == login


def test_rejects_login_on_local_service(tmp_path):
    """Local não tem rota: `login` não existe (nem como default)."""
    text = MINIMAL.replace("    exposure: local", "    exposure: local\n    login: authelia", 1)
    with pytest.raises(render.CatalogError, match="exposure local"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_real_catalog_has_no_explicit_authelia_login():
    """Item 270: o catálogo só escreve as exceções; authelia é o padrão."""
    text = REAL_CATALOG.read_text(encoding="utf-8")
    entries = [l.strip() for l in text.splitlines() if l.strip().startswith("login:")]
    assert "login: authelia" not in entries


def test_real_catalog_exceptions_are_explicit_with_note():
    """Item 270: toda exceção ao padrão tem `note` com o motivo."""
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    exceptions = {
        s["name"]: s for s in data["services"]
        if s["exposure"] not in ("local", "internal") and s["login"] != "authelia"
    }
    assert set(exceptions) == {"vaultwarden", "languagetool", "api"}
    for name, svc in exceptions.items():
        assert svc.get("note", "").strip(), name


def test_real_catalog_every_route_has_resolved_login():
    """Item 270: rota sempre tem um login resolvido (o default conta)."""
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    for svc in render.trusted_device_services(data):
        assert svc["login"] in render.LOGINS, svc["name"]
