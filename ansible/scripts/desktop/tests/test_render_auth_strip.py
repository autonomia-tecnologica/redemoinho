"""Testes de `auth_strip_headers` (catálogo do desktop): cabeçalho que não vai ao Authelia.

O render põe `header_up -<cabeçalho>` dentro do `forward_auth` só dos serviços que declaram o campo;
o `reverse_proxy` ao app não muda. Motivo: o Authelia lê `Authorization` como credencial e responde 401
(item 395). Rodar: pytest ansible/scripts/desktop/tests (com pytest do uv).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import render  # noqa: E402
from catalog_fixtures import MINIMAL, REAL_CATALOG, write_catalog  # noqa: E402

# Serviço plantado: admin, authelia, com o campo e com um header_up que vai ao app (o hub precisa dele).
HUB = """  - name: hub
    host: hub
    port: 8200
    exposure: admin
    login: authelia
    auth_strip_headers: [Authorization]
    header_up:
      Authorization: "{env.HUB_AUTHZ}"
"""

# Serviço plantado sem o campo: igual ao de antes do item 395.
PLAIN = """  - name: plain
    host: plain
    port: 8201
    exposure: admin
    login: authelia
"""


def _site(text: str, host: str) -> str:
    """Bloco do site `<host>.example.test { ... }` (até a chave de fechamento no começo da linha)."""
    return text.split(f"{host}.example.test {{", 1)[1].split("\n}\n", 1)[0]


def _render(tmp_path: Path, extra: str = "", node: str | None = None) -> str:
    data = render.load_catalog(write_catalog(tmp_path, MINIMAL + extra))
    return render.render_desktop_caddy(data, node)


def _forward_auth_block(site: str) -> str:
    return site.split("forward_auth ", 1)[1].split("\t\t}", 1)[0]


def _after_forward_auth(site: str) -> str:
    return site.split("\t\t}\n", 1)[1]


# ---------------------------------------------------------------- emissão


def test_field_emits_header_up_inside_forward_auth_only(tmp_path):
    site = _site(_render(tmp_path, HUB), "hub")
    fa = _forward_auth_block(site)
    assert "\t\t\theader_up -Authorization\n" in fa
    # Dentro do forward_auth, depois do copy_headers (ordem do bloco).
    assert fa.index("copy_headers") < fa.index("header_up -Authorization")
    assert "header_up -Authorization" not in _after_forward_auth(site)


def test_reverse_proxy_keeps_authorization_for_the_hub(tmp_path):
    site = _site(_render(tmp_path, HUB), "hub")
    tail = _after_forward_auth(site)
    # O pedido ao hub continua com o cabeçalho: header_up (sem `-`) no reverse_proxy.
    assert "\t\treverse_proxy 127.0.0.1:8200 {\n" in tail
    assert "\t\t\theader_up Authorization {env.HUB_AUTHZ}\n" in tail
    assert "-Authorization" not in tail


def test_service_without_field_renders_as_before(tmp_path):
    """Serviço sem o campo sai sem `header_up -`; `auth_strip_headers: []` sai igual a ausente."""
    text_absent = _render(tmp_path, PLAIN)
    site = _site(text_absent, "plain")
    assert "header_up -" not in site
    assert "\t\t}\n\t\treverse_proxy 127.0.0.1:8201\n" in site

    explicit_empty = PLAIN + "    auth_strip_headers: []\n"
    text_empty = _render(tmp_path, explicit_empty)
    assert text_empty == text_absent


def test_strip_is_not_applied_to_other_services(tmp_path):
    text = _render(tmp_path, HUB + PLAIN)
    assert text.count("header_up -Authorization") == 1
    assert "header_up -" not in _site(text, "plain")
    assert "header_up -" not in _site(text, "series-manager")


def test_multiple_headers_emit_one_line_each(tmp_path):
    extra = PLAIN.replace("    login: authelia\n", "    login: authelia\n    auth_strip_headers: [Authorization, X-Api-Key]\n")
    site = _site(_render(tmp_path, extra), "plain")
    assert "\t\t\theader_up -Authorization\n" in site
    assert "\t\t\theader_up -X-Api-Key\n" in site


def test_real_catalog_strips_only_metrics(tmp_path):
    """No catálogo real, só o metrics declara o campo; nos demais sites do NAS não há `header_up -`."""
    data = render.load_catalog(REAL_CATALOG)
    text = render.render_desktop_caddy(data, "nas")
    assert text.count("header_up -Authorization") == 3
    metrics_site = _site(text, "metrics")
    assert "\t\t\theader_up -Authorization\n" in metrics_site
    for svc in data["services"]:
        if svc["name"] in ("metrics", "streaming") or svc["exposure"] == "local":
            continue
        if svc["node"] != "nas":
            continue
        assert "header_up -" not in _site(text, svc["host"]), svc["name"]


# ---------------------------------------------------------------- validação


@pytest.mark.parametrize(
    "value",
    [
        "Authorization",          # string solta, não lista
        "[Bad Name]",             # espaço
        "[X:Y]",                  # dois-pontos
        "[\"\"]",                 # vazio
        "[Authorization, Authorization]",  # repetido
        "[-Authorization]",       # hífen inicial
        "[1]",                    # não é texto
    ],
)
def test_invalid_auth_strip_headers_is_rejected(tmp_path, value):
    extra = PLAIN.replace("    login: authelia\n", f"    login: authelia\n    auth_strip_headers: {value}\n")
    with pytest.raises(render.CatalogError, match="auth_strip_headers"):
        render.load_catalog(write_catalog(tmp_path, MINIMAL + extra))


def test_digit_start_is_valid(tmp_path):
    extra = PLAIN.replace("    login: authelia\n", "    login: authelia\n    auth_strip_headers: [3-bad]\n")
    data = render.load_catalog(write_catalog(tmp_path, MINIMAL + extra))
    site = _site(render.render_desktop_caddy(data), "plain")
    assert "\t\t\theader_up -3-bad\n" in site


def test_field_with_non_authelia_login_is_rejected(tmp_path):
    extra = """  - name: appdoor
    host: appdoor
    port: 8202
    exposure: admin
    login: app
    note: exceção testada (login do próprio app).
    auth_strip_headers: [Authorization]
"""
    with pytest.raises(render.CatalogError, match="só faz sentido com login authelia"):
        render.load_catalog(write_catalog(tmp_path, MINIMAL + extra))


def test_field_on_local_service_is_rejected(tmp_path):
    text = MINIMAL.replace(
        "    port: 9091\n    exposure: local\n",
        "    port: 9091\n    exposure: local\n    auth_strip_headers: [Authorization]\n",
    )
    with pytest.raises(render.CatalogError, match="exposure local"):
        render.load_catalog(write_catalog(tmp_path, text))
