"""Testes do render do desktop (tools/desktop/redemoinho-cli/deploy/desktop/render.py): catálogo, desktop.caddy e lint.

Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/desktop (venv de scratch; pytest não vem no sistema).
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
from catalog_fixtures import REAL_ENABLED, MINIMAL, REAL_CATALOG, SCRIPTS, TWO_NODES, write_catalog  # noqa: E402


@pytest.fixture
def catalog(tmp_path):
    return render.load_catalog(write_catalog(tmp_path))


# ---------------------------------------------------------------- catálogo real


def test_real_catalog_has_full_hosts():
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    hosts = {s["name"]: s["host"] for s in render.trusted_device_services(data)}
    assert hosts == {
        "radicale": "radicale",
        "vaultwarden": "vault", "languagetool": "languagetool", "lute": "lute",
        "adguard": "adguard",
        "api": "api",
    }


def test_real_catalog_uptime_kuma_is_internal_on_nas():
    """Item 401: o painel do Kuma saiu do Caddy e do Authelia; escuta só no loopback do NAS."""
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    kuma = next(s for s in data["services"] if s["name"] == "uptime-kuma")
    assert "host" not in kuma
    assert kuma["node"] == "nas"
    assert kuma["port"] == 3001
    assert kuma["exposure"] == "internal"
    assert "login" not in kuma


def test_real_catalog_metrics_is_internal_on_nas():
    """Item 401: o hub do Beszel saiu do Caddy e do Authelia; escuta só no loopback do NAS."""
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    metrics = next(s for s in data["services"] if s["name"] == "metrics")
    assert "host" not in metrics
    assert metrics["node"] == "nas"
    assert metrics["port"] == 8090
    assert metrics["exposure"] == "internal"
    assert "login" not in metrics


def test_real_core_catalog_has_only_the_api_as_guest():
    """O Redemoinho é guest (mTLS é a credencial); a mídia guest mora no catálogo extra."""
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    guest = {s["host"] for s in data["services"] if s["exposure"] == "guest"}
    assert guest == {"api"}


def test_real_catalog_guest_have_no_ip_gate():
    """Serviço guest não tem gate de IP (a ACL da tailnet decide)."""
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    for svc in data["services"]:
        if svc["exposure"] == "guest":
            assert svc["gate"] is None, svc["name"]


def test_extra_catalog_merges_guest_service_without_gate(tmp_path):
    """O catálogo extra traz um guest genérico; o núcleo continua sem guest."""
    extra = tmp_path / "extra.yaml"
    extra.write_text(textwrap.dedent("""
        services:
          - name: guestapp
            node: nas
            host: guestapp
            port: 8080
            exposure: guest
    """), encoding="utf-8")
    core = write_catalog(tmp_path, MINIMAL.replace("trusted_device_pc: desktop\n",
                                                   "trusted_device_pc: desktop\nnodes:\n  desktop: 192.0.2.8\n  nas: 192.0.2.5\n"))
    data = render.load_catalog(core, [extra])
    guest = next(s for s in data["services"] if s["name"] == "guestapp")
    assert guest["gate"] is None
    assert guest["login"] == "authelia"
    assert guest["node"] == "nas"
    assert "guestapp.example.test" in render.render_desktop_caddy(data, "nas")


def test_real_catalog_has_no_vps_or_people_keys():
    """O catálogo do desktop não carrega VPS, pessoas nem apps: isso é da ansible/files/border-server/."""
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    for key in ("apps", "people", "tags", "border_server_tailnet_ip"):
        assert key not in data


def test_real_catalog_vaultwarden_is_oidc_login_behind_admin_gate():
    """vault. (Vaultwarden, #595): OIDC do próprio app no Authelia, sem forward_auth, gate de IP admin."""
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    vault = next(s for s in data["services"] if s["name"] == "vaultwarden")
    assert vault["exposure"] == "admin"
    assert vault["login"] == "oidc"
    assert vault["gate"] == "admin"
    assert vault["host"] == "vault"
    assert vault["port"] == 8222
    text = render.render_desktop_caddy(data, "nas")
    block = text.split("vault.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert "import admin-ips.caddy" in block
    assert "forward_auth" not in block
    assert "reverse_proxy 127.0.0.1:8222" in block


def test_desktop_does_not_import_vps():
    """Sentido único: o desktop não depende de ansible/files/border-server/ (só o contrário)."""
    text = (SCRIPTS / "render.py").read_text(encoding="utf-8")
    code = [l for l in text.splitlines() if l.lstrip().startswith(("import ", "from ", "sys.path", "spec_from"))]
    assert not [l for l in code if "vps" in l or "spec_from" in l or ("sys.path" in l and "(__file__).resolve().parent))" not in l)]


# ---------------------------------------------------------------- validação


def test_rejects_duplicate_port(tmp_path):
    text = MINIMAL.replace("port: 8091", "port: 8096", 1)
    with pytest.raises(render.CatalogError, match="já usada"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_rejects_unknown_exposure(tmp_path):
    text = MINIMAL.replace("exposure: guest", "exposure: publico", 1)
    with pytest.raises(render.CatalogError, match="precisa ser admin"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_accepts_guest_with_authelia(tmp_path):
    """Serviço guest com login authelia (forward_auth, sem gate de IP)."""
    text = MINIMAL.replace("login: app", "login: authelia", 1)
    data = render.load_catalog(write_catalog(tmp_path, text))
    jelly = next(s for s in data["services"] if s["name"] == "webapp")
    assert jelly["login"] == "authelia" and jelly["gate"] is None


def test_rejects_guest_with_oidc(tmp_path):
    text = MINIMAL.replace("login: app", "login: oidc", 1)
    with pytest.raises(render.CatalogError, match="exposure guest exige login app, none ou authelia"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_extra_catalog_rejects_duplicate_name(tmp_path):
    extra = tmp_path / "extra.yaml"
    extra.write_text("services:\n  - name: webapp\n    host: outro\n    port: 7000\n    exposure: admin\n",
                     encoding="utf-8")
    with pytest.raises(render.CatalogError, match="repetido"):
        render.load_catalog(write_catalog(tmp_path), [extra])


def test_extra_catalog_rejects_duplicate_port(tmp_path):
    extra = tmp_path / "extra.yaml"
    extra.write_text("services:\n  - name: novo\n    host: novo\n    port: 8096\n    exposure: admin\n",
                     encoding="utf-8")
    with pytest.raises(render.CatalogError, match="já usada"):
        render.load_catalog(write_catalog(tmp_path), [extra])


def test_extra_catalog_rejects_duplicate_host(tmp_path):
    extra = tmp_path / "extra.yaml"
    extra.write_text("services:\n  - name: novo\n    host: webapp\n    port: 7000\n    exposure: admin\n",
                     encoding="utf-8")
    with pytest.raises(render.CatalogError, match="repetido"):
        render.load_catalog(write_catalog(tmp_path), [extra])


def test_extra_catalog_rejects_domain_or_nodes(tmp_path):
    extra = tmp_path / "extra.yaml"
    extra.write_text("domain: outro.test\nservices:\n  - name: novo\n    host: novo\n    port: 7000\n"
                     "    exposure: admin\n", encoding="utf-8")
    with pytest.raises(render.CatalogError, match="só pode trazer `services`"):
        render.load_catalog(write_catalog(tmp_path), [extra])


@pytest.mark.parametrize("login", ["none", "oidc", "app"])
def test_rejects_basic_challenge_without_authelia(tmp_path, login):
    """`basic_challenge` só faz sentido com login authelia (é o Authelia que responde o 401 com o desafio)."""
    text = MINIMAL.replace(
        "    port: 8989\n    exposure: admin\n    login: authelia",
        f"    port: 8989\n    exposure: admin\n    login: {login}\n    note: exceção testada\n    basic_challenge: true",
        1,
    )
    with pytest.raises(render.CatalogError, match="basic_challenge"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_rejects_non_boolean_basic_challenge(tmp_path):
    """O campo é booleano: `sim` não é `true`."""
    text = MINIMAL.replace("    login: authelia\n    bypass_paths",
                           "    login: authelia\n    basic_challenge: sim\n    bypass_paths", 1)
    with pytest.raises(render.CatalogError, match="basic_challenge"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_accepts_basic_challenge_with_authelia(tmp_path):
    """Com authelia, o campo vira o header no handle, antes do forward_auth."""
    text = MINIMAL.replace("    login: authelia\n    bypass_paths",
                           "    login: authelia\n    basic_challenge: true\n    bypass_paths", 1)
    data = render.load_catalog(write_catalog(tmp_path, text))
    block = render.render_desktop_caddy(data).split("pwa.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert 'header WWW-Authenticate `Basic realm="authelia"`' in block
    assert block.index("header WWW-Authenticate") < block.index("forward_auth")


def test_rejects_bypass_paths_on_admin_without_authelia(tmp_path):
    text = MINIMAL.replace("login: authelia\n    bypass", "login: none\n    note: exceção testada\n    bypass")
    with pytest.raises(render.CatalogError, match="bypass_paths"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_accepts_admin_with_login_none_behind_ip_gate(tmp_path):
    """languagetool (29/11/2026): exposure admin sem login; o gate de IP admin é o que decide."""
    text = MINIMAL.replace("  - name: adminapp\n    host: adminapp\n    port: 8989\n    exposure: admin\n    login: authelia",
                           "  - name: adminapp\n    host: adminapp\n    port: 8989\n    exposure: admin\n    login: none\n    note: exceção testada", 1)
    data = render.load_catalog(write_catalog(tmp_path, text))
    adminapp = next(s for s in data["services"] if s["name"] == "adminapp")
    assert adminapp["gate"] == "admin"
    block = render.render_desktop_caddy(data).split("adminapp.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert "import admin-ips.caddy" in block
    assert "forward_auth" not in block
    assert "reverse_proxy 127.0.0.1:8989" in block


def test_real_caddy_languagetool_is_admin_ip_gate_without_login():
    """languagetool. (29/11/2026): no NAS, gate de IP admin, sem forward_auth (ltex-ls-plus, VS Code e review.py não fazem login)."""
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    text = render.render_desktop_caddy(data, "nas")
    assert "languagetool.example.test {" in text
    block = text.split("languagetool.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert "bind 192.0.2.5" in block
    assert "import admin-ips.caddy" in block
    assert "forward_auth" not in block
    assert "reverse_proxy 127.0.0.1:8081" in block


def test_rejects_duplicate_host(tmp_path):
    text = MINIMAL.replace("host: adminapp", "host: webapp")
    with pytest.raises(render.CatalogError, match="repetido"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_rejects_path_style_bypass_without_authelia(tmp_path):
    text = MINIMAL.replace("exposure: guest\n    login: app", "exposure: guest\n    login: app\n    bypass_paths: [/x]", 1)
    with pytest.raises(render.CatalogError, match="bypass_paths"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_rejects_bad_desktop_ip(tmp_path):
    text = MINIMAL.replace("trusted_device_tailnet_ip: 192.0.2.8", "trusted_device_tailnet_ip: nao-e-ip")
    with pytest.raises(render.CatalogError, match="trusted_device_tailnet_ip"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_rejects_authelia_upstream_without_ip(tmp_path):
    text = MINIMAL.replace("upstream: 192.0.2.6:9091", "upstream: authelia.local:9091")
    with pytest.raises(render.CatalogError, match="authelia.upstream"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_oidc_admin_cannot_drop_admin_gate(tmp_path):
    text = MINIMAL.replace("adminapp\n    host: adminapp\n    port: 8989\n    exposure: admin\n    login: authelia",
                           "adminapp\n    host: adminapp\n    port: 8989\n    exposure: admin\n    login: oidc\n    note: exceção testada\n    gate: null", 1)
    with pytest.raises(render.CatalogError, match="exige o gate admin"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_oidc_rejects_bypass_paths(tmp_path):
    text = MINIMAL.replace("login: authelia\n    bypass_paths: [/sw.js, /icons/*]",
                           "login: oidc\n    note: exceção testada\n    bypass_paths: [/sw.js]", 1)
    with pytest.raises(render.CatalogError, match="bypass_paths"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_unknown_login_rejected(tmp_path):
    text = MINIMAL.replace("login: authelia\n    bypass", "login: saml\n    bypass")
    with pytest.raises(render.CatalogError, match="`login` precisa ser"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_blank_label_is_rejected(tmp_path):
    text = MINIMAL.replace("port: 8096", 'port: 8096\n    label: "  "', 1)
    with pytest.raises(render.CatalogError, match="label"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_non_text_description_is_rejected(tmp_path):
    text = MINIMAL.replace("port: 8096", "port: 8096\n    description: [x]", 1)
    with pytest.raises(render.CatalogError, match="description"):
        render.load_catalog(write_catalog(tmp_path, text))


# ---------------------------------------------------------------- desktop.caddy


def test_desktop_caddy_one_site_per_host_and_no_apps(catalog):
    text = render.render_desktop_caddy(catalog)
    for host in ("webapp.example.test {", "arquivos.example.test {", "adminapp.example.test {",
                 "pwa.example.test {"):
        assert host in text
    assert "files.example.test" not in text
    assert "apps.example.test" not in text
    assert "8700" not in text


def test_desktop_caddy_binds_every_site_to_tailnet_ip(catalog):
    text = render.render_desktop_caddy(catalog)
    sites = [l for l in text.splitlines() if l.endswith(" {") and not l.startswith(("(", "\t"))]
    assert len(sites) == 5  # curinga + webapp, arquivos, adminapp, pwa
    assert text.count("\n\tbind 192.0.2.8\n") == len(sites)
    assert "bind 0.0.0.0" not in text and "bind :443" not in text


def test_desktop_caddy_global_dns01_uses_env_token_not_secret_in_repo(catalog):
    text = render.render_desktop_caddy(catalog)
    assert "acme_dns {$DNS_PROVIDER} {env.DNS_API_TOKEN}" in text
    assert "dns01_token" not in text


def test_desktop_caddy_wildcard_site_is_404(catalog):
    block = render.render_desktop_caddy(catalog).split("*.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert "bind 192.0.2.8" in block and "respond 404" in block


def test_desktop_caddy_upstream_is_loopback(catalog):
    text = render.render_desktop_caddy(catalog)
    assert "reverse_proxy 127.0.0.1:8989" in text
    assert "desktop.ts" not in text


def test_desktop_caddy_admin_has_forward_auth_to_vps_tailnet_and_ip_gate(catalog):
    block = render.render_desktop_caddy(catalog).split("adminapp.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert "import admin-ips.caddy" in block
    assert "forward_auth 192.0.2.6:9091" in block
    assert "uri /api/authz/forward-auth" in block


def test_desktop_caddy_webapp_no_gate_no_forward_auth(catalog):
    block = render.render_desktop_caddy(catalog).split("webapp.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert "forward_auth" not in block
    assert "import admin-ips" not in block
    assert "respond 404" not in block


def test_desktop_caddy_arquivos_no_gate_no_login(catalog):
    block = render.render_desktop_caddy(catalog).split("arquivos.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert "import admin-ips" not in block
    assert "forward_auth" not in block
    assert "respond 404" not in block
    assert "reverse_proxy 127.0.0.1:8091" in block


def test_desktop_caddy_bypass_pwa_then_gated_authelia_with_gate_header(catalog):
    block = render.render_desktop_caddy(catalog).split("pwa.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert "path /sw.js /icons/*" in block
    assert "handle @pwa_bypass" in block
    assert "header_up X-App-Gate {file./run/secrets/app_gate}" in block
    assert block.index("handle @pwa_bypass") < block.index("handle @pwa {")


def test_desktop_caddy_local_services_have_no_route(catalog):
    text = render.render_desktop_caddy(catalog)
    assert "localapp" not in text
    assert "reverse_proxy 127.0.0.1:9091" not in text


def test_real_caddy_has_no_arquivos_nor_files_ips():
    """O Filebrowser saiu em 29/11/2026 (o Syncthing cobre): nada de arquivos. nem files-ips."""
    text = render.render_desktop_caddy(render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED))
    assert "arquivos." not in text
    assert "8093" not in text
    assert "files-ips" not in text


def test_gate_value_files_is_rejected(tmp_path):
    text = MINIMAL.replace("exposure: guest\n    login: none", "exposure: guest\n    login: none\n    gate: files", 1)
    with pytest.raises(render.CatalogError, match="gate"):
        render.load_catalog(write_catalog(tmp_path, text))


# ---------------------------------------------------------------- escrita e CLI


def test_main_writes_only_desktop_caddy(tmp_path):
    out = tmp_path / "out"
    code = render.main([str(out), "--catalog", str(write_catalog(tmp_path))])
    assert code == 0
    assert sorted(p.name for p in out.iterdir()) == ["desktop.caddy"]


def test_env_overrides_replace_catalog_placeholders(tmp_path, monkeypatch):
    """O catálogo público é placeholder; o deploy passa os valores da casa pelo ambiente."""
    core = write_catalog(tmp_path, TWO_NODES)
    monkeypatch.setenv("VPN_DOMAIN", "casa.example")
    monkeypatch.setenv("TRUSTED_DEVICE_TAILNET_IP", "192.0.2.10")
    monkeypatch.setenv("LOCAL_SERVER_TAILNET_IP", "192.0.2.11")
    monkeypatch.setenv("BORDER_SERVER_TAILNET_IP", "192.0.2.12")
    data = render.load_catalog(core)
    assert data["domain"] == "casa.example"
    assert data["nodes"]["desktop"] == "192.0.2.10"
    assert data["nodes"]["nas"] == "192.0.2.11"
    assert data["authelia"]["upstream"] == "192.0.2.11:9091", "o Authelia mora no NAS (arch-328)"


def test_main_domain_override(tmp_path):
    out = tmp_path / "out"
    render.main([str(out), "--catalog", str(write_catalog(tmp_path)), "--domain", "other.test"])
    assert "webapp.other.test {" in (out / "desktop.caddy").read_text(encoding="utf-8")


def test_main_rejects_invalid_catalog(tmp_path):
    bad = write_catalog(tmp_path, MINIMAL.replace("exposure: guest", "exposure: x", 1))
    assert render.main([str(tmp_path / "out"), "--catalog", str(bad)]) == 2


def test_main_real_catalog_renders(tmp_path):
    out = tmp_path / "out"
    assert render.main([str(out)]) == 0
    assert "languagetool.example.test {" not in (out / "desktop.caddy").read_text(encoding="utf-8")
    nas = tmp_path / "nas"
    assert render.main([str(nas), "--node", "nas"]) == 0
    assert "languagetool.example.test {" in (nas / "desktop-nas.caddy").read_text(encoding="utf-8")


# ---------------------------------------------------------------- nós (--node)


def test_nodes_default_to_desktop_pc_when_absent(tmp_path):
    data = render.load_catalog(write_catalog(tmp_path))
    assert data["nodes"] == {"desktop": "192.0.2.8"}
    assert {s["node"] for s in data["services"]} == {"desktop"}


def test_node_of_service_defaults_to_desktop_pc(tmp_path):
    data = render.load_catalog(write_catalog(tmp_path, TWO_NODES))
    nodes = {s["name"]: s["node"] for s in data["services"]}
    assert nodes["testnas"] == "nas"
    assert nodes["webapp"] == "desktop"


def test_rejects_desktop_pc_node_ip_different_from_tailnet_ip(tmp_path):
    text = TWO_NODES.replace("  desktop: 192.0.2.8", "  desktop: 192.0.2.3")
    with pytest.raises(render.CatalogError, match="nodes.desktop"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_rejects_node_without_ip(tmp_path):
    text = TWO_NODES.replace("  nas: 192.0.2.5", "  nas: nao-e-ip")
    with pytest.raises(render.CatalogError, match="nodes.nas"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_rejects_service_on_unknown_node(tmp_path):
    text = TWO_NODES.replace("node: nas", "node: outro")
    with pytest.raises(render.CatalogError, match="node"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_node_render_binds_only_its_services(tmp_path):
    data = render.load_catalog(write_catalog(tmp_path, TWO_NODES))
    text = render.render_desktop_caddy(data, "nas")
    assert "testnas.example.test {\n\tbind 192.0.2.5\n" in text
    assert "webapp.example.test" not in text
    assert "adminapp.example.test" not in text
    assert "*.example.test {\n\tbind 192.0.2.5\n" in text
    assert "192.0.2.8" not in text
    assert "# Nó nas" in text


def test_default_render_keeps_only_desktop_pc_services(tmp_path):
    data = render.load_catalog(write_catalog(tmp_path, TWO_NODES))
    text = render.render_desktop_caddy(data)
    assert "webapp.example.test {\n\tbind 192.0.2.8\n" in text
    assert "testnas" not in text
    assert text == render.render_desktop_caddy(data, "desktop")


def test_config_file_name_per_node(tmp_path):
    data = render.load_catalog(write_catalog(tmp_path, TWO_NODES))
    assert render.config_file_name(data, "desktop") == "desktop.caddy"
    assert render.config_file_name(data, "nas") == "desktop-nas.caddy"


def test_main_node_writes_node_file_only(tmp_path):
    out = tmp_path / "out"
    code = render.main([str(out), "--node", "nas", "--catalog", str(write_catalog(tmp_path, TWO_NODES))])
    assert code == 0
    assert sorted(p.name for p in out.iterdir()) == ["desktop-nas.caddy"]


def test_main_unknown_node_is_refused(tmp_path):
    out = tmp_path / "out"
    code = render.main([str(out), "--node", "xx", "--catalog", str(write_catalog(tmp_path, TWO_NODES))])
    assert code == 2
    assert not out.exists()


def test_real_catalog_nodes_hold_the_agreed_services():
    """Todo serviço do catálogo roda no NAS; o desktop não serve rota."""
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    assert set(data["nodes"]) == {"desktop", "nas"}
    by_node: dict[str, set[str]] = {}
    for s in data["services"]:
        by_node.setdefault(s.get("node", "desktop"), set()).add(s["name"])
    assert by_node["nas"] == {"radicale", "syncthing", "syncthing-sync", "vaultwarden", "languagetool", "lute", "ntfy", "adguard", "uptime-kuma", "metrics", "api"}
    assert by_node.get("desktop", set()) == set()


# ---------------------------------------------------------------- lint


def make_infra(tmp_path: Path, compose_text: str, name: str = "demo") -> Path:
    infra = tmp_path / "services"
    stack = infra / name
    stack.mkdir(parents=True)
    (stack / "compose.yaml").write_text(textwrap.dedent(compose_text), encoding="utf-8")
    return infra


def test_lint_flags_compose_port_without_catalog(tmp_path, catalog):
    infra = make_infra(tmp_path, """
        services:
          teste:
            image: nginx:1.27.3-alpine
            ports:
              - "127.0.0.1:7777:80"
        """)
    ports = {s["port"] for s in catalog["services"]}
    problems = render.lint(ports, infra)
    assert len(problems) == 1
    assert "porta 7777 sem entrada no catálogo" in problems[0]


def test_lint_passes_when_port_in_catalog(tmp_path):
    infra = make_infra(tmp_path, """
        services:
          teste:
            image: nginx:1.27.3-alpine
            ports:
              - "127.0.0.1:8091:80"
        """)
    assert render.lint({8091}, infra) == []


def test_lint_skips_vps_folder(tmp_path):
    infra = make_infra(tmp_path, """
        services:
          teste:
            image: nginx:1.27.3-alpine
            ports:
              - "7777:80"
        """, name="border-server")
    assert render.lint(set(), infra) == []


def test_lint_cli_exit_nonzero_for_test_compose(tmp_path):
    infra = make_infra(tmp_path, """
        services:
          teste:
            image: nginx:1.27.3-alpine
            ports:
              - "7777:80"
        """)
    code = render.main(["--lint", "--catalog", str(write_catalog(tmp_path)), "--infra-dir", str(infra)])
    assert code == 1


def test_real_lint_ok():
    assert render.main(["--lint"]) == 0


def test_real_nas_caddy_api_terminates_mtls():
    """Redemoinho.: o Caddy do NAS termina o mTLS e repassa o certificado em loopback."""
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    text = render.render_desktop_caddy(data, "nas")
    block = text.split("api.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert "redemoinho-server" not in block
    assert "client_auth {" in block
    assert "mode verify_if_given" in block
    assert "trust_pool file /etc/caddy/redemoinho-ca.pem" in block
    assert "reverse_proxy 127.0.0.1:8712" in block
    assert "header_up X-Redemoinho-Client-Cert {http.request.tls.client.certificate_der_base64}" in block
    assert "forward_auth" not in block
    assert "admin-ips.caddy" not in block


def test_real_nas_caddy_api_files_sidecar(tmp_path):
    """O sidecar lista os arquivos TLS que o caddy-sync precisa ter no stage."""
    assert render.main([str(tmp_path), "--node", "nas"]) == 0
    files = (tmp_path / render.TLS_FILES_NAME).read_text(encoding="utf-8").split()
    assert files == ["redemoinho-ca.pem"]


def test_real_nas_caddy_radicale_is_admin_authelia_loopback():
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    text = render.render_desktop_caddy(data, "nas")
    assert "radicale.example.test {" in text
    block = text.split("radicale.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert "import admin-ips.caddy" in block
    assert "forward_auth 192.0.2.5:9092" in block, "o Authelia mora no NAS (arch-328)"
    assert "copy_headers Remote-User" in block
    assert "reverse_proxy 127.0.0.1:5232" in block


def test_real_nas_caddy_radicale_has_basic_challenge():
    """radicale.: o handle devolve `WWW-Authenticate: Basic realm="authelia"` antes do
    forward_auth, para o Thunderbird mandar usuário e senha (o Authelia só desafia quem já manda
    Authorization; o DAVx⁵ manda de cara)."""
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    text = render.render_desktop_caddy(data, "nas")
    block = text.split("radicale.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert 'header WWW-Authenticate `Basic realm="authelia"`' in block
    assert block.index("header WWW-Authenticate") < block.index("forward_auth")


def test_real_nas_caddy_basic_challenge_only_on_radicale():
    """O desafio Basic existe só no radicale.; os outros vhosts do catálogo não mudam de comportamento."""
    data = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    for node in ("desktop", "nas"):
        text = render.render_desktop_caddy(data, node)
        for svc in render.trusted_device_services(data, node):
            block = text.split(f"{render.fqdn(data, svc['host'])} {{", 1)[1].split("\n}\n", 1)[0]
            assert ("WWW-Authenticate" in block) is (svc["name"] == "radicale"), svc["name"]

