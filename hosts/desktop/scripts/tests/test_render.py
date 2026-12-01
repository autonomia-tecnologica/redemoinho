"""Testes do render do desktop (hosts/desktop/scripts/render.py): catálogo, desktop.caddy e lint.

Rodar: pytest hosts/desktop/scripts/tests (venv de scratch; pytest não vem no sistema).
"""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import render  # noqa: E402

DESKTOP_PC = SCRIPTS.parent
INFRA = DESKTOP_PC.parent
REAL_CATALOG = DESKTOP_PC / "services.yaml"

MINIMAL = """
domain: example.test
desktop_tailnet_ip: 192.0.2.10
desktop_pc: desktop
authelia:
  upstream: 192.0.2.10:9091
services:
  - name: streaming
    host: streaming
    port: 8096
    exposure: amigos
    login: app
  - name: filebrowser
    host: arquivos
    port: 8091
    exposure: amigos
    login: none
  - name: series-manager
    host: series-manager
    port: 8989
    exposure: admin
    login: authelia
  - name: pwa
    host: pwa
    port: 8765
    exposure: admin
    login: authelia
    bypass_paths: [/sw.js, /icons/*]
    header_up:
      X-App-Gate: /run/secrets/app_gate
  - name: torrent-client
    port: 9091
    exposure: local
"""


def write_catalog(tmp_path: Path, text: str = MINIMAL) -> Path:
    path = tmp_path / "services.yaml"
    path.write_text(textwrap.dedent(text), encoding="utf-8")
    return path


@pytest.fixture
def catalog(tmp_path):
    return render.load_catalog(write_catalog(tmp_path))


# ---------------------------------------------------------------- catálogo real


def test_real_catalog_has_full_hosts():
    data = render.load_catalog(REAL_CATALOG)
    hosts = {s["name"]: s["host"] for s in render.desktop_services(data)}
    assert hosts == {
        "streaming": "streaming", "books": "books", "photos": "photos",
        "series-manager": "series-manager", "movie-manager": "movie-manager", "indexer": "indexer", "subtitles": "subtitles",
        "visualizer": "visualizer", "torrent-client": "torrent-client", "radicale": "radicale",
        "syncthing": "syncthing", "vaultwarden": "vault", "languagetool": "languagetool",
        "ntfy": "ntfy", "adguard": "adguard", "uptime-kuma": "status",
        "metrics": "metrics", "opencode": "opencode",
    }


def test_real_catalog_uptime_kuma_is_admin_authelia_on_nas():
    """: o painel do Kuma é admin, atrás do Authelia, no NAS, em 127.0.0.1:3001."""
    data = render.load_catalog(REAL_CATALOG)
    kuma = next(s for s in data["services"] if s["name"] == "uptime-kuma")
    assert kuma["host"] == "status"
    assert kuma["node"] == "nas"
    assert kuma["port"] == 3001
    assert kuma["exposure"] == "admin"
    assert kuma["login"] == "authelia"


def test_real_catalog_metrics_is_admin_authelia_on_nas():
    """: o painel do Beszel é admin, atrás do Authelia, no NAS, em 127.0.0.1:8090."""
    data = render.load_catalog(REAL_CATALOG)
    metrics = next(s for s in data["services"] if s["name"] == "metrics")
    assert metrics["host"] == "metrics"
    assert metrics["node"] == "nas"
    assert metrics["port"] == 8090
    assert metrics["exposure"] == "admin"
    assert metrics["login"] == "authelia"


def test_real_catalog_opencode_is_admin_authelia_on_desktop_pc():
    """: o servidor web do OpenCode é admin, atrás do Authelia, no desktop, em 127.0.0.1:49374,
    com o Basic do próprio servidor injetado pelo Caddy a partir de OPENCODE_AUTHZ."""
    data = render.load_catalog(REAL_CATALOG)
    opencode = next(s for s in data["services"] if s["name"] == "opencode")
    assert opencode["host"] == "opencode"
    assert opencode["node"] == "desktop"
    assert opencode["port"] == 49374
    assert opencode["exposure"] == "admin"
    assert opencode["login"] == "authelia"
    assert opencode["header_up"] == {"Authorization": "{env.OPENCODE_AUTHZ}"}
    text = render.render_desktop_caddy(data)
    assert "opencode.example.org {" in text
    block = text.split("opencode.example.org {", 1)[1].split("\n}\n", 1)[0]
    assert "bind 192.0.2.10" in block
    assert "import admin-ips.caddy" in block
    assert "forward_auth 192.0.2.10:9091" in block
    assert "header_up Authorization {env.OPENCODE_AUTHZ}" in block
    assert "reverse_proxy 127.0.0.1:49374" in block


def test_real_catalog_amigos_are_streaming_books_visualizer_only():
    data = render.load_catalog(REAL_CATALOG)
    amigos = {s["host"] for s in data["services"] if s["exposure"] == "amigos"}
    assert amigos == {"streaming", "books", "visualizer"}


def test_real_catalog_amigos_have_no_ip_gate():
    """: streaming, books e visualizer não têm gate de IP (a ACL da tailnet decide)."""
    data = render.load_catalog(REAL_CATALOG)
    for svc in data["services"]:
        if svc["exposure"] == "amigos":
            assert svc["gate"] is None, svc["name"]


def test_real_catalog_has_no_vps_or_people_keys():
    """O catálogo do desktop não carrega VPS, pessoas nem apps: isso é da hosts/vps/."""
    data = render.load_catalog(REAL_CATALOG)
    for key in ("apps", "people", "tags", "vps_tailnet_ip"):
        assert key not in data


def test_real_catalog_photos_is_oidc_behind_admin_gate():
    data = render.load_catalog(REAL_CATALOG)
    photos = next(s for s in data["services"] if s["name"] == "photos")
    assert photos["exposure"] == "admin"
    assert photos["login"] == "oidc"
    assert photos["gate"] == "admin"
    assert photos["port"] == 2283


def test_real_catalog_vaultwarden_is_app_login_behind_admin_gate():
    """vault. (Vaultwarden, 28/11/2026): login do próprio app, sem forward_auth, gate de IP admin."""
    data = render.load_catalog(REAL_CATALOG)
    vault = next(s for s in data["services"] if s["name"] == "vaultwarden")
    assert vault["exposure"] == "admin"
    assert vault["login"] == "app"
    assert vault["gate"] == "admin"
    assert vault["host"] == "vault"
    assert vault["port"] == 8222
    text = render.render_desktop_caddy(data, "nas")
    block = text.split("vault.example.org {", 1)[1].split("\n}\n", 1)[0]
    assert "import admin-ips.caddy" in block
    assert "forward_auth" not in block
    assert "reverse_proxy 127.0.0.1:8222" in block


def test_desktop_does_not_import_vps():
    """Sentido único: o desktop não depende de hosts/vps/ (só o contrário)."""
    text = (SCRIPTS / "render.py").read_text(encoding="utf-8")
    code = [l for l in text.splitlines() if l.lstrip().startswith(("import ", "from ", "sys.path", "spec_from"))]
    assert not [l for l in code if "vps" in l or "spec_from" in l or "sys.path" in l]


# ---------------------------------------------------------------- validação


def test_rejects_duplicate_port(tmp_path):
    text = MINIMAL.replace("port: 8091", "port: 8096", 1)
    with pytest.raises(render.CatalogError, match="já usada"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_rejects_unknown_exposure(tmp_path):
    text = MINIMAL.replace("exposure: amigos", "exposure: publico", 1)
    with pytest.raises(render.CatalogError, match="precisa ser admin"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_accepts_amigos_with_authelia(tmp_path):
    """Books (): amigos com login authelia (forward_auth, sem gate de IP)."""
    text = MINIMAL.replace("login: app", "login: authelia", 1)
    data = render.load_catalog(write_catalog(tmp_path, text))
    jelly = next(s for s in data["services"] if s["name"] == "streaming")
    assert jelly["login"] == "authelia" and jelly["gate"] is None


def test_rejects_amigos_with_oidc(tmp_path):
    text = MINIMAL.replace("login: app", "login: oidc", 1)
    with pytest.raises(render.CatalogError, match="exposure amigos exige login app, none ou authelia"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_real_catalog_books_is_amigos_behind_authelia():
    """Books (): login pelo Authelia, exposure amigos, sem gate de IP, no NAS."""
    data = render.load_catalog(REAL_CATALOG)
    books = next(s for s in data["services"] if s["name"] == "books")
    assert books["exposure"] == "amigos"
    assert books["login"] == "authelia"
    assert books["gate"] is None
    assert books["node"] == "nas"


def test_nas_caddy_books_has_forward_auth(tmp_path):
    """O Caddy do NAS põe forward_auth na rota do books (e não o deixa sem login)."""
    data = render.load_catalog(REAL_CATALOG)
    text = render.render_desktop_caddy(data, "nas")
    block = text.split("books.example.org {", 1)[1].split("\n}\n", 1)[0]
    assert "forward_auth" in block
    assert "/api/authz/forward-auth" in block


@pytest.mark.parametrize("login", ["none", "oidc", "app"])
def test_rejects_basic_challenge_without_authelia(tmp_path, login):
    """`basic_challenge` só faz sentido com login authelia (é o Authelia que responde o 401 com o desafio)."""
    text = MINIMAL.replace(
        "    port: 8989\n    exposure: admin\n    login: authelia",
        f"    port: 8989\n    exposure: admin\n    login: {login}\n    basic_challenge: true",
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
    text = MINIMAL.replace("login: authelia\n    bypass", "login: none\n    bypass")
    with pytest.raises(render.CatalogError, match="bypass_paths"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_accepts_admin_with_login_none_behind_ip_gate(tmp_path):
    """languagetool (29/11/2026): exposure admin sem login; o gate de IP admin é o que decide."""
    text = MINIMAL.replace("  - name: series-manager\n    host: series-manager\n    port: 8989\n    exposure: admin\n    login: authelia",
                           "  - name: series-manager\n    host: series-manager\n    port: 8989\n    exposure: admin\n    login: none", 1)
    data = render.load_catalog(write_catalog(tmp_path, text))
    series-manager = next(s for s in data["services"] if s["name"] == "series-manager")
    assert series-manager["gate"] == "admin"
    block = render.render_desktop_caddy(data).split("series-manager.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert "import admin-ips.caddy" in block
    assert "forward_auth" not in block
    assert "reverse_proxy 127.0.0.1:8989" in block


def test_real_caddy_languagetool_is_admin_ip_gate_without_login():
    """languagetool. (29/11/2026): no NAS, gate de IP admin, sem forward_auth (ltex-ls-plus, VS Code e review.py não fazem login)."""
    data = render.load_catalog(REAL_CATALOG)
    text = render.render_desktop_caddy(data, "nas")
    assert "languagetool.example.org {" in text
    block = text.split("languagetool.example.org {", 1)[1].split("\n}\n", 1)[0]
    assert "bind 192.0.2.10" in block
    assert "import admin-ips.caddy" in block
    assert "forward_auth" not in block
    assert "reverse_proxy 127.0.0.1:8081" in block


def test_rejects_duplicate_host(tmp_path):
    text = MINIMAL.replace("host: series-manager", "host: streaming")
    with pytest.raises(render.CatalogError, match="repetido"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_rejects_path_style_bypass_without_authelia(tmp_path):
    text = MINIMAL.replace("exposure: amigos\n    login: app", "exposure: amigos\n    login: app\n    bypass_paths: [/x]", 1)
    with pytest.raises(render.CatalogError, match="bypass_paths"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_rejects_bad_desktop_ip(tmp_path):
    text = MINIMAL.replace("desktop_tailnet_ip: 192.0.2.10", "desktop_tailnet_ip: nao-e-ip")
    with pytest.raises(render.CatalogError, match="desktop_tailnet_ip"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_rejects_authelia_upstream_without_ip(tmp_path):
    text = MINIMAL.replace("upstream: 192.0.2.10:9091", "upstream: authelia.local:9091")
    with pytest.raises(render.CatalogError, match="authelia.upstream"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_oidc_admin_cannot_drop_admin_gate(tmp_path):
    text = MINIMAL.replace("series-manager\n    host: series-manager\n    port: 8989\n    exposure: admin\n    login: authelia",
                           "series-manager\n    host: series-manager\n    port: 8989\n    exposure: admin\n    login: oidc\n    gate: null", 1)
    with pytest.raises(render.CatalogError, match="exige o gate admin"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_oidc_rejects_bypass_paths(tmp_path):
    text = MINIMAL.replace("login: authelia\n    bypass_paths: [/sw.js, /icons/*]",
                           "login: oidc\n    bypass_paths: [/sw.js]", 1)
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
    for host in ("streaming.example.test {", "arquivos.example.test {", "series-manager.example.test {",
                 "pwa.example.test {"):
        assert host in text
    assert "files.example.test" not in text
    assert "apps.example.test" not in text
    assert "8700" not in text


def test_desktop_caddy_binds_every_site_to_tailnet_ip(catalog):
    text = render.render_desktop_caddy(catalog)
    sites = [l for l in text.splitlines() if l.endswith(" {") and not l.startswith(("(", "\t"))]
    assert len(sites) == 5  # curinga + streaming, arquivos, series-manager, pwa
    assert text.count("\n\tbind 192.0.2.10\n") == len(sites)
    assert "bind 0.0.0.0" not in text and "bind :443" not in text


def test_desktop_caddy_global_dns01_uses_env_token_not_secret_in_repo(catalog):
    text = render.render_desktop_caddy(catalog)
    assert "acme_dns cloudflare {env.CLOUDFLARE_API_TOKEN}" in text
    assert "dns01_token" not in text


def test_desktop_caddy_wildcard_site_is_404(catalog):
    block = render.render_desktop_caddy(catalog).split("*.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert "bind 192.0.2.10" in block and "respond 404" in block


def test_desktop_caddy_upstream_is_loopback(catalog):
    text = render.render_desktop_caddy(catalog)
    assert "reverse_proxy 127.0.0.1:8989" in text
    assert "desktop.ts" not in text


def test_desktop_caddy_admin_has_forward_auth_to_vps_tailnet_and_ip_gate(catalog):
    block = render.render_desktop_caddy(catalog).split("series-manager.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert "import admin-ips.caddy" in block
    assert "forward_auth 192.0.2.10:9091" in block
    assert "uri /api/authz/forward-auth" in block


def test_desktop_caddy_streaming_no_gate_no_forward_auth(catalog):
    block = render.render_desktop_caddy(catalog).split("streaming.example.test {", 1)[1].split("\n}\n", 1)[0]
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
    assert "torrent-client" not in text
    assert "reverse_proxy 127.0.0.1:9091" not in text


def test_real_caddy_photos_has_gate_and_no_forward_auth():
    """Photos está no NAS (, eceff7d6): a rota é do Caddy do NAS, não do desktop.caddy."""
    text = render.render_desktop_caddy(render.load_catalog(REAL_CATALOG), "nas")
    block = text.split("photos.example.org {", 1)[1].split("\n}\n", 1)[0]
    assert "import admin-ips.caddy" in block
    assert "forward_auth" not in block
    assert "reverse_proxy 127.0.0.1:2283" in block


def test_real_caddy_has_no_arquivos_nor_files_ips():
    """O Filebrowser saiu em 29/11/2026 (o Syncthing cobre): nada de arquivos. nem files-ips."""
    text = render.render_desktop_caddy(render.load_catalog(REAL_CATALOG))
    assert "arquivos." not in text
    assert "8093" not in text
    assert "files-ips" not in text


def test_gate_value_files_is_rejected(tmp_path):
    text = MINIMAL.replace("exposure: amigos\n    login: none", "exposure: amigos\n    login: none\n    gate: files", 1)
    with pytest.raises(render.CatalogError, match="gate"):
        render.load_catalog(write_catalog(tmp_path, text))


# ---------------------------------------------------------------- escrita e CLI


def test_main_writes_only_desktop_caddy(tmp_path):
    out = tmp_path / "out"
    code = render.main([str(out), "--catalog", str(write_catalog(tmp_path))])
    assert code == 0
    assert sorted(p.name for p in out.iterdir()) == ["desktop.caddy"]


def test_main_domain_override(tmp_path):
    out = tmp_path / "out"
    render.main([str(out), "--catalog", str(write_catalog(tmp_path)), "--domain", "other.test"])
    assert "streaming.other.test {" in (out / "desktop.caddy").read_text(encoding="utf-8")


def test_main_rejects_invalid_catalog(tmp_path):
    bad = write_catalog(tmp_path, MINIMAL.replace("exposure: amigos", "exposure: x", 1))
    assert render.main([str(tmp_path / "out"), "--catalog", str(bad)]) == 2


def test_main_real_catalog_renders(tmp_path):
    out = tmp_path / "out"
    assert render.main([str(out)]) == 0
    assert "photos.example.org {" not in (out / "desktop.caddy").read_text(encoding="utf-8")
    nas = tmp_path / "nas"
    assert render.main([str(nas), "--node", "nas"]) == 0
    assert "photos.example.org {" in (nas / "desktop-nas.caddy").read_text(encoding="utf-8")


# ---------------------------------------------------------------- nós (--node)

TWO_NODES = MINIMAL.replace(
    "desktop_pc: desktop\n",
    "desktop_pc: desktop\nnodes:\n  desktop: 192.0.2.10\n  nas: 192.0.2.10\n",
) + """  - name: testnas
    host: testnas
    port: 8100
    exposure: amigos
    login: none
    node: nas
"""


def test_nodes_default_to_desktop_pc_when_absent(tmp_path):
    data = render.load_catalog(write_catalog(tmp_path))
    assert data["nodes"] == {"desktop": "192.0.2.10"}
    assert {s["node"] for s in data["services"]} == {"desktop"}


def test_node_of_service_defaults_to_desktop_pc(tmp_path):
    data = render.load_catalog(write_catalog(tmp_path, TWO_NODES))
    nodes = {s["name"]: s["node"] for s in data["services"]}
    assert nodes["testnas"] == "nas"
    assert nodes["streaming"] == "desktop"


def test_rejects_desktop_pc_node_ip_different_from_tailnet_ip(tmp_path):
    text = TWO_NODES.replace("  desktop: 192.0.2.10", "  desktop: 192.0.2.10")
    with pytest.raises(render.CatalogError, match="nodes.desktop"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_rejects_node_without_ip(tmp_path):
    text = TWO_NODES.replace("  nas: 192.0.2.10", "  nas: nao-e-ip")
    with pytest.raises(render.CatalogError, match="nodes.nas"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_rejects_service_on_unknown_node(tmp_path):
    text = TWO_NODES.replace("node: nas", "node: outro")
    with pytest.raises(render.CatalogError, match="node"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_node_render_binds_only_its_services(tmp_path):
    data = render.load_catalog(write_catalog(tmp_path, TWO_NODES))
    text = render.render_desktop_caddy(data, "nas")
    assert "testnas.example.test {\n\tbind 192.0.2.10\n" in text
    assert "streaming.example.test" not in text
    assert "series-manager.example.test" not in text
    assert "*.example.test {\n\tbind 192.0.2.10\n" in text
    assert "192.0.2.10" not in text
    assert "# Nó nas" in text


def test_default_render_keeps_only_desktop_pc_services(tmp_path):
    data = render.load_catalog(write_catalog(tmp_path, TWO_NODES))
    text = render.render_desktop_caddy(data)
    assert "streaming.example.test {\n\tbind 192.0.2.10\n" in text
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
    """Quais serviços rodam em cada nó (fixado em 27/11/2026: *arr, Streaming, Torrent-client, Books, Photos e Radicale no nas; Vaultwarden em 28/11/2026; LanguageTool em 29/11/2026; Visualizador em 29/11/2026, : o desktop ficou sem rota; ntfy em 29/11/2026, ; AdGuard em 29/11/2026, ; Uptime Kuma em 29/11/2026, ; OpenCode, : o desktop volta a servir `opencode.`)."""
    data = render.load_catalog(REAL_CATALOG)
    assert set(data["nodes"]) == {"desktop", "nas"}
    by_node: dict[str, set[str]] = {}
    for s in data["services"]:
        by_node.setdefault(s.get("node", "desktop"), set()).add(s["name"])
    assert by_node["nas"] == {"streaming", "series-manager", "movie-manager", "indexer", "subtitles", "torrent-client", "books", "radicale", "photos", "syncthing", "syncthing-sync", "vaultwarden", "languagetool", "visualizer", "ntfy", "adguard", "uptime-kuma", "metrics"}
    assert by_node["desktop"] == {"opencode"}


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
        """, name="vps")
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


def test_real_nas_caddy_radicale_is_admin_authelia_loopback():
    """radicale. (Radicale, 27/11/2026): gate de IP admin, forward_auth na VPS com Remote-User copiado
    (o cliente não forja), e o upstream só no loopback do NAS."""
    data = render.load_catalog(REAL_CATALOG)
    text = render.render_desktop_caddy(data, "nas")
    assert "radicale.example.org {" in text
    block = text.split("radicale.example.org {", 1)[1].split("\n}\n", 1)[0]
    assert "import admin-ips.caddy" in block
    assert "forward_auth 192.0.2.10:9091" in block
    assert "copy_headers Remote-User" in block
    assert "reverse_proxy 127.0.0.1:5232" in block


def test_real_nas_caddy_radicale_has_basic_challenge():
    """radicale. (): o handle devolve `WWW-Authenticate: Basic realm="authelia"` antes do
    forward_auth, para o Thunderbird mandar usuário e senha (o Authelia só desafia quem já manda
    Authorization; o DAVx⁵ manda de cara)."""
    data = render.load_catalog(REAL_CATALOG)
    text = render.render_desktop_caddy(data, "nas")
    block = text.split("radicale.example.org {", 1)[1].split("\n}\n", 1)[0]
    assert 'header WWW-Authenticate `Basic realm="authelia"`' in block
    assert block.index("header WWW-Authenticate") < block.index("forward_auth")


def test_real_nas_caddy_basic_challenge_only_on_radicale():
    """O desafio Basic existe só no radicale.; os outros vhosts do catálogo não mudam de comportamento."""
    data = render.load_catalog(REAL_CATALOG)
    for node in ("desktop", "nas"):
        text = render.render_desktop_caddy(data, node)
        for svc in render.desktop_services(data, node):
            block = text.split(f"{render.fqdn(data, svc['host'])} {{", 1)[1].split("\n}\n", 1)[0]
            assert ("WWW-Authenticate" in block) is (svc["name"] == "radicale"), svc["name"]


def test_real_nas_caddy_syncthing_is_admin_authelia_loopback_with_host_rewrite():
    """syncthing. (Syncthing, 28/11/2026): gate de IP admin, forward_auth na VPS, upstream só no loopback
    do NAS e Host reescrito para o upstream (o Syncthing confere o Host da GUI)."""
    data = render.load_catalog(REAL_CATALOG)
    text = render.render_desktop_caddy(data, "nas")
    assert "syncthing.example.org {" in text
    block = text.split("syncthing.example.org {", 1)[1].split("\n}\n", 1)[0]
    assert "import admin-ips.caddy" in block
    assert "forward_auth 192.0.2.10:9091" in block
    assert "reverse_proxy 127.0.0.1:8384" in block
    assert "header_up Host {http.reverse_proxy.upstream.hostport}" in block
