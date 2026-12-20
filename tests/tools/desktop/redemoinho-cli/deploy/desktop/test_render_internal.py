"""Testes da exposição `internal` (item 400) e do 401 no catálogo/render do desktop.

Ficam separados de `test_render.py` para o freio de tamanho (`tests/test_architecture.py`).
Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/desktop.
"""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[5] / "tools" / "desktop" / "redemoinho-cli" / "deploy" / "desktop"))

import render  # noqa: E402
from catalog_fixtures import REAL_ENABLED, MINIMAL, REAL_CATALOG, write_catalog  # noqa: E402

INTERNAL = """  - name: interno
    port: 8200
    exposure: internal
    label: Interno
    description: Só no loopback
"""


def make_infra(tmp_path: Path, compose_text: str, name: str = "demo") -> Path:
    infra = tmp_path / "services"
    stack = infra / name
    stack.mkdir(parents=True)
    (stack / "compose.yaml").write_text(textwrap.dedent(compose_text), encoding="utf-8")
    return infra


def test_internal_service_has_no_route_and_no_login(tmp_path):
    """Item 400: exposure internal não vira vhost, não tem login nem grant."""
    data = render.load_catalog(write_catalog(tmp_path, MINIMAL + INTERNAL))
    interno = next(s for s in data["services"] if s["name"] == "interno")
    assert interno["exposure"] == "internal"
    assert "login" not in interno and "host" not in interno
    assert all(s["name"] != "interno" for s in render.desktop_services(data))
    text = render.render_desktop_caddy(data)
    assert "interno" not in text
    assert "8200" not in text


@pytest.mark.parametrize(
    "field",
    [
        "host: interno",
        "login: authelia",
        "gate: admin",
        "bypass_paths: [/x]",
        "header_up:\n      X-Test: /run/secrets/x",
        "basic_challenge: true",
        "auth_strip_headers: [Authorization]",
        "public_paths: [/x]",
        "remote_user_map:\n      header: Remote-Groups\n      admin_group: admins\n      admin: a\n      guest: b",
    ],
)
def test_internal_service_rejects_route_fields(tmp_path, field):
    text = MINIMAL + INTERNAL + "    " + field.replace("\n", "\n    ") + "\n"
    with pytest.raises(render.CatalogError, match="exposure internal"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_lint_internal_service_requires_loopback(tmp_path):
    """Item 400: serviço interno só passa no lint se o compose publica em 127.0.0.1."""
    infra = make_infra(tmp_path, """
        services:
          teste:
            image: nginx:1.27.3-alpine
            ports:
              - "0.0.0.0:8200:80"
        """)
    problems = render.lint({8200}, infra, {8200})
    assert len(problems) == 1
    assert "porta 8200 é interna" in problems[0]

    ok = make_infra(tmp_path / "ok", """
        services:
          teste:
            image: nginx:1.27.3-alpine
            ports:
              - "127.0.0.1:8200:80"
        """)
    assert render.lint({8200}, ok, {8200}) == []


def test_lint_cli_reads_internal_exposure_from_catalog(tmp_path):
    cat = write_catalog(tmp_path, MINIMAL + INTERNAL)
    bad = make_infra(tmp_path / "bad", """
        services:
          teste:
            image: nginx:1.27.3-alpine
            ports:
              - "8200:80"
        """)
    assert render.main(["--lint", "--catalog", str(cat), "--infra-dir", str(bad)]) == 1
    good = make_infra(tmp_path / "good", """
        services:
          teste:
            image: nginx:1.27.3-alpine
            ports:
              - "127.0.0.1:8200:80"
        """)
    assert render.main(["--lint", "--catalog", str(cat), "--infra-dir", str(good)]) == 0


def test_real_catalog_internal_services_have_no_route():
    """Item 401: Kuma, métricas, ntfy e GUI do Syncthing não têm host no Caddy.

    O protocolo do Syncthing é outro serviço (`syncthing-sync`, 22000, exposure local) e continua
    fora do Caddy: o celular na tailnet fala direto com o NAS.
    """
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    text = render.render_desktop_caddy(data, "nas")
    for name in ("uptime-kuma", "metrics", "ntfy", "syncthing"):
        svc = next(s for s in data["services"] if s["name"] == name)
        assert svc["exposure"] == "internal", name
        assert "host" not in svc, name
        assert "login" not in svc, name
    for host in ("status.example.test", "metrics.example.test",
                 "ntfy.example.test", "syncthing.example.test"):
        assert host not in text
    for port in ("3001", "8090", "8093", "8384"):
        assert f"127.0.0.1:{port}" not in text
    sync = next(s for s in data["services"] if s["name"] == "syncthing-sync")
    assert sync["exposure"] == "local"
    assert sync["port"] == 22000
