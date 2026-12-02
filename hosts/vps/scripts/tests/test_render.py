"""Testes do render da VPS (hosts/vps/scripts/render.py): entradas, saídas e policy.

Entradas: catálogo do desktop (só leitura), people.yaml e vps.yaml desta pasta.
O desktop.caddy não é testado aqui: é hosts/desktop/scripts/tests/test_render.py.

Rodar: pytest hosts/vps/scripts/tests (venv de scratch; pytest não vem no sistema).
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
INFRA = VPS.parent
REAL_DESKTOP = INFRA / "desktop" / "services.yaml"
REAL_PEOPLE = VPS / "people.yaml"
REAL_VPS = VPS / "vps.yaml"
REAL_POLICY = VPS / "host" / "headscale" / "policy.hujson"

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
  - name: filebrowser
    host: arquivos
    port: 8091
    exposure: guest
    login: none
    note: exceção testada (serviço sem dado sensível de conta).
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

VPS = """
vps_tailnet_ip: 192.0.2.10
apps:
  - name: apps
    host: apps
    port: 8700
"""

VPS_SUITE = VPS + """
suite_apps:
  - name: alertas
    label: Alertas
    description: Alertas da casa
  - name: lauda
    label: Lauda
    description: Editor de texto
    groups: [admins, guest]
  - name: visualizer
    label: Visualizador
    description: Visuais para a esteira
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


def write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(textwrap.dedent(text), encoding="utf-8")
    return path


def paths(tmp_path: Path, desktop: str = DESKTOP, vps: str = VPS, people: str = PEOPLE):
    return (write(tmp_path, "services.yaml", desktop),
            write(tmp_path, "people.yaml", people),
            write(tmp_path, "vps.yaml", vps))


def load(tmp_path: Path, **texts) -> dict:
    g, p, v = paths(tmp_path, **texts)
    return render.load_catalog(g, p, v)


@pytest.fixture
def catalog(tmp_path):
    return load(tmp_path)


def _json(text: str) -> dict:
    return json.loads("\n".join(l for l in text.splitlines() if not l.lstrip().startswith("//")))


# ---------------------------------------------------------------- catálogo real


def test_real_inputs_load():
    cat = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS)
    assert cat["domain"] == "example.org"
    assert cat["vps_tailnet_ip"] == "192.0.2.10"
    assert [a["host"] for a in cat["apps"]] == ["apps"]
    assert [a["name"] for a in cat["suite_apps"]] == ["lauda"]
    assert cat["tags"] == {"tag:homedesktop": ["admins"], "tag:homenas": ["admins"]}
    assert [p["name"] for p in cat["people"]] == ["Fulano Exemplo", "carla", "lucas"]


def test_real_routed_hosts_are_desktop_services():
    cat = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS)
    hosts = {s["name"]: s["host"] for s in render.routed(cat)}
    assert hosts == {
        "streaming": "streaming", "books": "books", "photos": "photos",
        "series-manager": "series-manager", "movie-manager": "movie-manager", "indexer": "indexer", "subtitles": "subtitles",
        "visualizer": "visualizer", "torrent-client": "torrent-client", "radicale": "radicale",
        "syncthing": "syncthing", "vaultwarden": "vault", "languagetool": "languagetool",
        "ntfy": "ntfy", "adguard": "adguard", "uptime-kuma": "status", "metrics": "metrics",
        "opencode": "opencode", "netmap": "map",
    }


def test_real_guests_are_streaming_books_visualizer_only():
    cat = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS)
    guests = {s["host"] for s in render.routed(cat) if s["exposure"] == "guest"}
    assert guests == {"streaming", "books", "visualizer"}


def test_real_catalog_metrics_admin_ui_bypass_keeps_the_admin_gate():
    """: a leitura da VPS carrega o bypass de `/_/` do Beszel com o gate de IP admin.

    O Caddy que aplica é o do NAS (hosts/desktop/scripts/render.py, testado lá); aqui só se
    confere que o catálogo lido pela VPS não descarta o caminho nem o gate.
    """
    cat = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS)
    metrics = next(s for s in render.routed(cat) if s["name"] == "metrics")
    assert metrics["bypass_paths"] == ["/_/*"]
    assert metrics["gate"] == "admin"
    assert metrics["exposure"] == "admin"
    assert metrics["node"] == "nas"


# ---------------------------------------------------------------- validação das entradas


def test_rejects_vps_ip_not_authelia(tmp_path):
    desktop = DESKTOP.replace("upstream: 192.0.2.10:9091", "upstream: 127.0.0.1:9091")
    with pytest.raises(render.CatalogError, match="vps_tailnet_ip"):
        load(tmp_path, desktop=desktop)


def test_rejects_bad_vps_ip(tmp_path):
    with pytest.raises(render.CatalogError, match="vps_tailnet_ip"):
        load(tmp_path, vps=VPS.replace("192.0.2.10", "nao-e-ip"))


def test_rejects_app_name_clashing_with_service(tmp_path):
    vps = VPS.replace("name: apps", "name: streaming").replace("host: apps", "host: apps2")
    with pytest.raises(render.CatalogError, match="repetido"):
        load(tmp_path, vps=vps)


def test_rejects_app_host_clashing_with_service(tmp_path):
    vps = VPS.replace("host: apps", "host: streaming")
    with pytest.raises(render.CatalogError, match="repetido"):
        load(tmp_path, vps=vps)


def test_rejects_suite_apps_not_a_list(tmp_path):
    with pytest.raises(render.CatalogError, match="suite_apps"):
        load(tmp_path, vps=VPS + "suite_apps: alertas\n")


def test_rejects_suite_app_item_not_a_map(tmp_path):
    with pytest.raises(render.CatalogError, match="mapa"):
        load(tmp_path, vps=VPS + "suite_apps:\n  - alertas\n")


def test_rejects_suite_app_name_invalid(tmp_path):
    with pytest.raises(render.CatalogError, match="inválido"):
        load(tmp_path, vps=VPS + "suite_apps:\n  - name: Alertas!\n")


def test_rejects_duplicate_suite_app_name(tmp_path):
    vps = VPS + "suite_apps:\n  - name: alertas\n  - name: alertas\n"
    with pytest.raises(render.CatalogError, match="repetido"):
        load(tmp_path, vps=vps)


def test_rejects_suite_app_with_unknown_group(tmp_path):
    vps = VPS + "suite_apps:\n  - name: alertas\n    groups: [donos]\n"
    with pytest.raises(render.CatalogError, match="groups"):
        load(tmp_path, vps=vps)


def test_rejects_suite_app_blank_label(tmp_path):
    vps = VPS + 'suite_apps:\n  - name: alertas\n    label: "  "\n'
    with pytest.raises(render.CatalogError, match="label"):
        load(tmp_path, vps=vps)


def test_rejects_duplicate_person(tmp_path):
    with pytest.raises(render.CatalogError, match="pessoa repetida"):
        load(tmp_path, people=PEOPLE.replace("name: joao", "name: Fulano Exemplo"))


def test_rejects_person_with_unknown_group(tmp_path):
    with pytest.raises(render.CatalogError, match="grupo inválido"):
        load(tmp_path, people=PEOPLE.replace("groups: [guest]", "groups: [donos]"))


def test_rejects_tag_without_prefix(tmp_path):
    with pytest.raises(render.CatalogError, match="tag inválida"):
        load(tmp_path, people=PEOPLE.replace('"tag:homedesktop"', "homedesktop"))


def test_rejects_tag_with_unknown_group(tmp_path):
    with pytest.raises(render.CatalogError, match="grupos inválidos"):
        load(tmp_path, people=PEOPLE.replace("[admins]", "[donos]", 1))


def test_desktop_validation_errors_come_through(tmp_path):
    """Erro do catálogo do desktop sobe com a mesma mensagem (validação é de lá)."""
    desktop = DESKTOP.replace("exposure: guest\n    login: app", "exposure: guest\n    login: oidc", 1)
    with pytest.raises(render.CatalogError, match="exposure guest exige"):
        load(tmp_path, desktop=desktop)


# ---------------------------------------------------------------- caddy da VPS (internal.caddy)


def test_vps_caddy_has_only_apps(catalog):
    text = render.render_vps_caddy(catalog)
    assert "apps.example.test {" in text
    for host in ("streaming", "arquivos", "series-manager", "pwa"):
        assert f"{host}.example.test" not in text
    assert "*." not in text  # o curinga é do desktop


def test_vps_caddy_apps_forwards_client_ip_no_bind(catalog):
    block = render.render_vps_caddy(catalog).split("apps.example.test {", 1)[1].split("\n}\n", 1)[0]
    assert "header_up X-VPN-Client-IP {remote_host}" in block
    assert "reverse_proxy 127.0.0.1:8700" in block
    assert "bind" not in block


def test_vps_caddy_has_no_desktop_gate_or_secret(catalog):
    text = render.render_vps_caddy(catalog)
    assert "app_gate" not in text and "admin-ips" not in text and "files-ips" not in text
    assert "forward_auth" not in text


# ---------------------------------------------------------------- policy


def test_policy_is_strict_json_and_has_groups(catalog):
    data = json.loads(render.render_policy(catalog))
    assert data["groups"]["group:admins"] == ["Fulano Exemplo@"]
    assert data["groups"]["group:guest"] == ["joao@"]
    assert data["tagOwners"]["tag:proxy"] == ["group:admins"]


def test_policy_guest_443_to_desktop_and_to_apps_only(catalog):
    data = json.loads(render.render_policy(catalog))
    guests = [g for g in data["grants"] if "group:guest" in g["src"]]
    assert guests == [
        {"src": ["group:guest"], "dst": ["tag:homedesktop"], "ip": ["tcp:443"]},
        {"src": ["group:guest"], "dst": ["tag:homenas"], "ip": ["tcp:443"]},
        {"src": ["group:guest"], "dst": ["tag:proxy"], "ip": ["tcp:443"]},
    ]


def test_policy_no_desktop_443_for_guest_when_desktop_serves_nothing(catalog):
    """: sem rota no desktop, não há grant de guest (nem accept no teste) para o 443 dele."""
    catalog["node_tags"]["nas"] = "tag:homenas"
    for svc in catalog["services"]:
        svc["node"] = "nas"
    data = json.loads(render.render_policy(catalog))
    assert not [g for g in data["grants"] if g["dst"] == ["tag:homedesktop"]]
    assert ["group:guest"] in [g["src"] for g in data["grants"]]  # o 443 do NAS e o da VPS continuam
    tests = {t["src"]: t for t in data["tests"]}
    assert "tag:homedesktop:443" not in tests["joao@"]["accept"]
    assert "tag:homedesktop:443" in tests["Fulano Exemplo@"]["accept"]  # admin segue com tudo


def test_policy_has_no_files_group(catalog):
    text = render.render_policy(catalog)
    assert "group:files" not in text and '"files"' not in text


def test_policy_no_grant_from_proxy_to_homedesktop(catalog):
    data = json.loads(render.render_policy(catalog))
    assert not [g for g in data["grants"] if g["src"] == ["tag:proxy"]]


def test_policy_homedesktop_grant_is_443_and_authelia_port(catalog):
    data = json.loads(render.render_policy(catalog))
    grants = [g for g in data["grants"] if g["src"] == ["tag:homedesktop"] and g["dst"] == ["tag:proxy"]]
    assert grants == [{"src": ["tag:homedesktop"], "dst": ["tag:proxy"], "ip": ["tcp:443", "tcp:9091", "tcp:22"]}]


def test_policy_homedesktop_grant_opens_ssh_to_proxy_only_not_http(catalog):
    data = json.loads(render.render_policy(catalog))
    grants = [g for g in data["grants"] if g["src"] == ["tag:homedesktop"] and g["dst"] == ["tag:proxy"]]
    assert all(g["dst"] == ["tag:proxy"] for g in grants)
    ports = [p for g in grants for p in g["ip"]]
    assert "tcp:22" in ports and "tcp:80" not in ports


def test_policy_homenas_grants(catalog):
    data = json.loads(render.render_policy(catalog))
    to_proxy = [g for g in data["grants"] if g["src"] == ["tag:homenas"] and g["ip"] != ["tcp:45876"]]
    assert to_proxy == [{"src": ["tag:homenas"], "dst": ["tag:proxy"], "ip": ["tcp:443", "tcp:9091", "tcp:22"]}]
    desktop_to_nas = [g for g in data["grants"] if g["src"] == ["tag:homedesktop"] and g["dst"] == ["tag:homenas"]]
    assert desktop_to_nas == [{"src": ["tag:homedesktop"], "dst": ["tag:homenas"], "ip": ["tcp:443", "tcp:22", "tcp:22000"]}]
    assert "tag:homenas" not in [d for g in data["grants"] if g["src"] == ["tag:homenas"] for d in g["dst"] if d != "tag:proxy"]


def test_policy_beszel_agents_only_from_homenas(catalog):
    """: só o hub do NAS alcança os agentes do Beszel (45876) do desktop e da VPS."""
    data = json.loads(render.render_policy(catalog))
    beszel = [g for g in data["grants"] if g["ip"] == ["tcp:45876"]]
    assert beszel == [{"src": ["tag:homenas"], "dst": ["tag:homedesktop", "tag:proxy"], "ip": ["tcp:45876"]}]


def test_policy_homenas_ssh_only_to_proxy(catalog):
    """O NAS abre a 22 só para a VPS (backup, ); não para o desktop nem para guests."""
    data = json.loads(render.render_policy(catalog))
    ssh = [g for g in data["grants"] if any(p == "tcp:22" for p in g["ip"]) and g["src"] == ["tag:homenas"]]
    assert ssh == [{"src": ["tag:homenas"], "dst": ["tag:proxy"], "ip": ["tcp:443", "tcp:9091", "tcp:22"]}]
    # Exceção: o agente do Beszel (45876) é o único grant do NAS para o desktop (test acima).
    assert not [g for g in data["grants"] if g["src"] == ["tag:homenas"] and g["dst"] != ["tag:proxy"]
                and g["ip"] != ["tcp:45876"]]


def test_policy_grants_keep_admin_and_count(catalog):
    data = json.loads(render.render_policy(catalog))
    assert data["grants"][0] == {"src": ["group:admins"], "dst": ["*"], "ip": ["*"]}
    assert len(data["grants"]) == 8


def test_policy_tests_cover_plan_cases(catalog):
    tests = {t["src"]: t for t in json.loads(render.render_policy(catalog))["tests"]}
    assert "tag:proxy:443" in tests["Fulano Exemplo@"]["accept"]
    assert "tag:homedesktop:443" in tests["Fulano Exemplo@"]["accept"]
    assert "tag:proxy:443" in tests["joao@"]["accept"]
    assert "tag:homedesktop:443" in tests["joao@"]["accept"]
    assert "tag:homenas:443" in tests["Fulano Exemplo@"]["accept"]
    assert "tag:homenas:443" in tests["joao@"]["accept"]
    # guest: nem SSH, nem o Authelia, nem as portas cruas dos serviços do desktop.
    assert {"tag:proxy:22", "tag:proxy:80", "tag:proxy:9091", "tag:homedesktop:8091",
            "tag:homedesktop:8096", "tag:homedesktop:8989"} <= set(tests["joao@"]["deny"])
    # Agentes do Beszel: guest não alcança 45876 do desktop nem da VPS.
    assert {"tag:homedesktop:45876", "tag:proxy:45876"} <= set(tests["joao@"]["deny"])
    assert {"tag:homedesktop:22", "tag:homedesktop:80", "tag:homenas:22", "tag:homenas:80"} <= set(tests["joao@"]["deny"])
    assert tests["tag:proxy"]["accept"] == []
    assert {"tag:homedesktop:22", "tag:homedesktop:443"} <= set(tests["tag:proxy"]["deny"])
    assert tests["tag:homedesktop"]["accept"] == [
        "tag:proxy:443", "tag:proxy:9091", "tag:proxy:22", "tag:homenas:443", "tag:homenas:22"]
    assert tests["tag:homedesktop"]["deny"] == ["tag:proxy:80", "tag:homenas:80", "tag:proxy:45876"]
    # NAS: 443, Authelia e SSH (backup, ) para o proxy; não alcança o desktop.
    assert tests["tag:homenas"]["accept"] == ["tag:proxy:443", "tag:proxy:9091", "tag:proxy:22",
                                              "tag:homedesktop:45876", "tag:proxy:45876"]
    assert {"tag:homedesktop:22", "tag:homedesktop:443"} <= set(tests["tag:homenas"]["deny"])
    assert "tag:proxy:22" not in tests["tag:homenas"]["deny"]


def test_policy_tests_need_admin_and_friend(tmp_path):
    with pytest.raises(render.CatalogError, match="guest"):
        render.render_policy(load(tmp_path, people=PEOPLE.replace("groups: [guest]", "groups: [admins]")))


def test_committed_policy_matches_render():
    """A policy versionada em host/headscale é a saída do render com os arquivos reais."""
    catalog = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS)
    assert REAL_POLICY.read_text(encoding="utf-8") == render.render_policy(catalog)


# ---------------------------------------------------------------- extra-records, apps, grants


def test_extra_records_services_to_desktop_apps_to_vps(catalog):
    records = json.loads(render.render_extra_records(catalog))
    names = [r["name"] for r in records]
    assert names == sorted(names)
    by_name = {r["name"]: r for r in records}
    assert by_name["streaming.example.test"]["value"] == "192.0.2.10"
    assert by_name["series-manager.example.test"]["value"] == "192.0.2.10"
    assert by_name["apps.example.test"]["value"] == "192.0.2.10"
    assert all(r["type"] == "A" for r in records)
    assert "vpn.example.test" not in names and "auth.example.test" not in names


def test_extra_records_point_each_host_to_its_node_ip(tmp_path):
    desktop = DESKTOP.replace("desktop_pc: desktop\n", "desktop_pc: desktop\nnodes:\n  desktop: 192.0.2.10\n  nas: 192.0.2.10\n")
    desktop += """  - name: testnas
    host: testnas
    port: 8100
    exposure: guest
    login: none
    note: exceção testada.
    node: nas
"""
    people = PEOPLE.replace('  desktop: "tag:homedesktop"\n', '  desktop: "tag:homedesktop"\n  nas: "tag:homenas"\n')
    people = people.replace('"tag:homedesktop": [admins]\n', '"tag:homedesktop": [admins]\n  "tag:homenas": [admins]\n')
    records = {r["name"]: r["value"] for r in json.loads(render.render_extra_records(load(tmp_path, desktop=desktop, people=people)))}
    assert records["testnas.example.test"] == "192.0.2.10"
    assert records["streaming.example.test"] == "192.0.2.10"
    assert records["apps.example.test"] == "192.0.2.10"


def test_grants_fragment_matches_policy_grants(catalog):
    fragment = _json(render.render_grants(catalog))
    policy = json.loads(render.render_policy(catalog))
    assert fragment["grants"] == policy["grants"][1:]
    assert fragment["groups"] == policy["groups"]


def test_apps_json_groups_people_and_tags(catalog):
    data = json.loads(render.render_apps(catalog, "2026-11-16"))
    by_name = {a["name"]: a for a in data["apps"]}
    assert by_name["series-manager"]["groups"] == ["admins"]
    assert by_name["streaming"]["groups"] == ["admins", "guest"]
    assert "apps" not in by_name
    assert data["people"]["Fulano Exemplo"] == ["admins"]
    assert data["people"]["joao"] == ["guest"]
    assert data["people"]["tag:homedesktop"] == ["admins"]


def test_apps_json_includes_suite_apps_with_deep_link(tmp_path):
    data = json.loads(render.render_apps(load(tmp_path, vps=VPS_SUITE), "2026-11-16"))
    by_name = {a["name"]: a for a in data["apps"]}
    assert by_name["alertas"] == {
        "name": "alertas",
        "href": "redemoinho://alertas",
        "groups": ["admins"],
        "label": "Alertas",
        "description": "Alertas da casa",
    }
    assert by_name["lauda"]["href"] == "redemoinho://lauda"
    assert by_name["lauda"]["groups"] == ["admins", "guest"]
    # O Visualizador tem serviço e APK: o serviço sai, fica só o deep link.
    assert by_name["visualizer"]["href"] == "redemoinho://visualizer"
    assert by_name["visualizer"]["label"] == "Visualizador"
    assert "https://visualizer" not in by_name["visualizer"]["href"]
    # O app `apps` não lista a si mesmo; os serviços seguem com o link https.
    assert "apps" not in by_name
    assert by_name["streaming"]["href"] == "https://streaming.example.test"


def test_real_suite_apps_are_admins_with_redemoinho_links():
    cat = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS)
    by_name = {a["name"]: a for a in json.loads(render.render_apps(cat, "2026-11-30"))["apps"]}
    # O Alertas saiu na  (o painel o substitui); o Lauda segue como APK avulso.
    assert "alertas" not in by_name
    assert by_name["lauda"]["href"] == "redemoinho://lauda"
    assert by_name["lauda"]["groups"] == ["admins"]
    assert by_name["lauda"]["description"] == "Editor de texto"


# ---------------------------------------------------------------- escrita e CLI


def _args(tmp_path: Path, out: Path, *extra: str, **texts) -> list[str]:
    g, p, v = paths(tmp_path, **texts)
    return [str(out), "--desktop-catalog", str(g), "--people", str(p), "--vps", str(v), *extra]


def test_main_writes_vps_outputs_only(tmp_path):
    out = tmp_path / "out"
    code = render.main(_args(tmp_path, out, "--date", "2026-11-16"))
    assert code == 0
    for rel in ("internal.caddy", "grants.hujson", "policy.hujson", "extra-records.json", "apps.json"):
        assert (out / rel).is_file(), rel
    # o desktop.caddy e o gate de admin são do render do desktop; a VPS não gera gate de IP
    assert not (out / "desktop.caddy").exists()
    assert not (out / "admin-ips.caddy").exists()
    assert not (out / "files-ips.caddy").exists()


def test_main_domain_override(tmp_path):
    out = tmp_path / "out"
    render.main(_args(tmp_path, out, "--domain", "other.test", "--date", "2026-11-16"))
    assert "apps.other.test {" in (out / "internal.caddy").read_text(encoding="utf-8")
    assert "streaming.other.test" in (out / "extra-records.json").read_text(encoding="utf-8")


def test_main_rejects_invalid_people(tmp_path):
    out = tmp_path / "out"
    assert render.main(_args(tmp_path, out, people=PEOPLE.replace("groups: [guest]", "groups: [x]"))) == 2


def test_main_real_inputs_write_all_outputs(tmp_path):
    out = tmp_path / "out"
    code = render.main([str(out), "--date", "2026-11-16"])
    assert code == 0
    assert (out / "internal.caddy").read_text(encoding="utf-8").count("reverse_proxy 127.0.0.1:8700") == 1
    assert json.loads((out / "policy.hujson").read_text(encoding="utf-8"))["groups"]["group:admins"]


# ---------------------------------------------------------------- portas cruas por nó (node_tags)


def test_real_raw_ports_use_the_tag_of_each_node():
    """Serviço do NAS: porta crua em tag:homenas; serviço do desktop: em tag:homedesktop."""
    data = json.loads(REAL_POLICY.read_text(encoding="utf-8"))
    friend = next(t for t in data["tests"] if t["src"] == "carla@")
    assert {"tag:homenas:8096", "tag:homenas:8989", "tag:homenas:9091", "tag:homenas:8080"} <= set(friend["deny"])
    assert "tag:homedesktop:8096" not in friend["deny"]
    assert "tag:homedesktop:9091" not in friend["deny"]


def test_node_without_tag_is_rejected(tmp_path):
    desktop = DESKTOP.replace("desktop_pc: desktop\n", "desktop_pc: desktop\nnodes:\n  desktop: 192.0.2.10\n  nas: 192.0.2.10\n")
    desktop += """  - name: testnas
    host: testnas
    port: 8100
    exposure: guest
    login: none
    note: exceção testada.
    node: nas
"""
    with pytest.raises(render.CatalogError, match="não tem tag em `node_tags`"):
        load(tmp_path, desktop=desktop)


def test_node_tag_must_exist_in_tags(tmp_path):
    people = PEOPLE.replace('  desktop: "tag:homedesktop"', '  desktop: "tag:fantasma"')
    with pytest.raises(render.CatalogError, match="não está em `tags`"):
        load(tmp_path, people=people)
