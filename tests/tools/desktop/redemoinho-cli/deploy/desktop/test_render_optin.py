"""Opt-in dos serviços do catálogo: o catálogo declara, a instância liga (`SERVICES_ENABLED`).

Serviço desligado não vira rota no Caddy, não entra no apps.json do portal nem no grant; o render
sem lista liga todos (exemplo público); a lista vazia desliga todos. Rodar com pytest.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[5] / "tools" / "desktop" / "redemoinho-cli" / "deploy" / "desktop"))

import render  # noqa: E402
from catalog_fixtures import MINIMAL, REAL_CATALOG, REAL_ENABLED, TWO_NODES, write_catalog  # noqa: E402


def test_real_catalog_lute_is_declared_and_only_linked_when_enabled():
    """Lute está no catálogo declarado (porta 5001, admin/authelia) e só tem rota se a instância ligar."""
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    lute = next(s for s in data["services"] if s["name"] == "lute")
    assert lute["host"] == "lute"
    assert lute["port"] == 5001
    assert lute["exposure"] == "admin"
    assert lute["login"] == "authelia"
    text = render.render_desktop_caddy(data, "nas")
    assert "lute.example.test {" in text
    assert "reverse_proxy 127.0.0.1:5001" in text
    # desligado: some do Caddyfile, mas continua declarado
    off = render.load_catalog(REAL_CATALOG, enabled=[n for n in REAL_ENABLED if n != "lute"])
    assert "lute" not in {s["name"] for s in off["services"]}
    assert "lute.example.test" not in render.render_desktop_caddy(off, "nas")
    assert any(s["name"] == "lute" for s in off["_declared_services"])


def test_no_list_means_every_declared_service_is_enabled():
    data = render.load_catalog(REAL_CATALOG)
    names = {s["name"] for s in data["services"]}
    assert {"radicale", "lute", "api"} <= names


def test_empty_list_disables_the_core_services(tmp_path):
    """Lista vazia desliga o catálogo núcleo; serviço do catálogo extra (sem `compose`) fica."""
    extra = tmp_path / "extra.yaml"
    extra.write_text("services:\n  - name: guestapp\n    node: nas\n    host: guestapp\n    port: 8080\n    exposure: guest\n",
                     encoding="utf-8")
    data = render.load_catalog(REAL_CATALOG, [extra], enabled=[])
    assert {s["name"] for s in data["services"]} == {"guestapp"}
    assert data["_declared_services"]
    text = render.render_desktop_caddy(data, "nas")
    assert "radicale.example.test {" not in text
    assert "lute.example.test {" not in text
    assert "guestapp.example.test {" in text


def test_unknown_enabled_name_is_refused(tmp_path):
    with pytest.raises(render.CatalogError, match="inexistente"):
        render.load_catalog(write_catalog(tmp_path, TWO_NODES), enabled=["webapp", "nao-existe"])


def test_enabled_from_environment_filters(tmp_path, monkeypatch):
    """O opt-in lê REDEMOINHO_SERVICES_ENABLED; todos os serviços do fixture núcleo (não extra) entram no filtro."""
    catalog = write_catalog(tmp_path, TWO_NODES)
    monkeypatch.setenv("REDEMOINHO_SERVICES_ENABLED", '["adminapp"]')
    data = render.load_catalog(catalog)
    assert {s["name"] for s in data["services"]} == {"adminapp"}
    monkeypatch.setenv("REDEMOINHO_SERVICES_ENABLED", "[]")
    assert render.load_catalog(catalog)["services"] == []
    monkeypatch.setenv("REDEMOINHO_SERVICES_ENABLED", "não é json")
    with pytest.raises(render.CatalogError, match="JSON"):
        render.load_catalog(catalog)
    monkeypatch.setenv("REDEMOINHO_SERVICES_ENABLED", "não é json")
    with pytest.raises(render.CatalogError, match="JSON"):
        render.load_catalog(write_catalog(tmp_path, TWO_NODES))


def test_cli_enabled_flag_and_empty_list(tmp_path):
    out = tmp_path / "out"
    assert render.main([str(out), "--catalog", str(REAL_CATALOG), "--node", "nas",
                        "--enabled", "radicale", "--enabled", "lute"]) == 0
    text = (out / "desktop-nas.caddy").read_text(encoding="utf-8")
    assert "radicale.example.test {" in text
    assert "lute.example.test {" in text
    assert "vault.example.test" not in text
    empty = tmp_path / "empty"
    assert render.main([str(empty), "--catalog", str(REAL_CATALOG), "--node", "nas",
                        "--enabled", "radicale"]) == 0
    assert "lute.example.test" not in (empty / "desktop-nas.caddy").read_text(encoding="utf-8")


def test_catalog_rejects_non_bool_enabled(tmp_path):
    text = MINIMAL.replace("  - name: localapp\n", "  - name: localapp\n    enabled: sim\n", 1)
    with pytest.raises(render.CatalogError, match="enabled"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_lint_checks_a_declared_disabled_service_too(tmp_path):
    """Serviço declarado e desligado continua no lint: o compose dele tem de ser válido."""
    data = render.load_catalog(REAL_CATALOG, enabled=[])
    declared = data["_declared_services"]
    assert "lute" in {s["name"] for s in declared}
    assert (REAL_CATALOG.parents[3] / "services" / "local-server" / "lute" / "compose.yaml").is_file()


def test_shared_compose_stays_up_while_one_service_is_on():
    cli = Path(__file__).resolve().parents[6] / "tools" / "desktop" / "redemoinho-cli"
    sys.path[:0] = [str(cli), str(cli / "deploy")]
    from redemoinho_deploy import plan

    cat = {"services": [{"name": "a", "compose": "x.yaml"}, {"name": "b", "compose": "x.yaml"}]}
    manifest = {"stacks": [{"name": "x", "file": "x.yaml"}]}
    assert plan.disabled_services(manifest, ["a"], cat) == []
    assert plan.filter_stacks(manifest, ["a"], cat)["stacks"] == manifest["stacks"]
    assert plan.disabled_services(manifest, [], cat) == manifest["stacks"]


def test_empty_enabled_argument_turns_everything_off(tmp_path):
    render = Path(__file__).resolve().parents[6] / "tools/desktop/redemoinho-cli/deploy/desktop/render.py"
    env = {k: v for k, v in os.environ.items() if k != "REDEMOINHO_SERVICES_ENABLED"}
    env["DNS_PROVIDER"] = "exemplo"
    result = subprocess.run([sys.executable, str(render), str(tmp_path), "--enabled", ""],
                            env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "nenhum serviço ligado" in result.stderr
