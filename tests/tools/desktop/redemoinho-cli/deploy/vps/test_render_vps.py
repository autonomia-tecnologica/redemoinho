"""Testes do render da VPS (tools/desktop/redemoinho-cli/deploy/vps/render_vps.py): entradas, saídas e policy.

Entradas: catálogo do desktop (só leitura), people.yaml e vps.yaml desta pasta.
O desktop.caddy não é testado aqui: é tests/tools/desktop/redemoinho-cli/deploy/desktop/test_render.py.

Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/vps (venv de scratch; pytest não vem no sistema).
"""

from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

import pytest

DEPLOY = ROOT / "tools" / "desktop" / "redemoinho-cli" / "deploy"
SCRIPTS = DEPLOY / "vps"
sys.path.insert(0, str(SCRIPTS))

import render_vps as render  # noqa: E402

VPS = ROOT / "ansible" / "files" / "vps"
INFRA = VPS.parent
REAL_DESKTOP = INFRA / "desktop" / "services.yaml"
REAL_PEOPLE = VPS / "people.yaml"
REAL_VPS = VPS / "vps.yaml"
REAL_POLICY = VPS / "host" / "headscale" / "policy.hujson"
# Catálogo extra de mídia: fora do núcleo, no checkout aninhado. Ausente, os testes do núcleo
# seguem sem ele.
REAL_EXTRA_CATALOG = ROOT / "extras" / "media" / "services.yaml"
REAL_EXTRA = [REAL_EXTRA_CATALOG] if REAL_EXTRA_CATALOG.is_file() else []
REAL_ENABLED = ("vaultwarden", "adguard", "uptime-kuma", "metrics", "ntfy", "radicale",
               "syncthing", "syncthing-sync", "languagetool", "lute", "api")

DESKTOP = """
domain: example.test
desktop_tailnet_ip: 192.0.2.8
desktop_pc: desktop
authelia:
  upstream: 192.0.2.6:9091
services:
  - name: webapp
    host: webapp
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
  - name: adminapp
    host: adminapp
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
  - name: localapp
    port: 9091
    exposure: local
"""

VPS = """
vps_tailnet_ip: 192.0.2.6
apps:
  - name: apps
    host: apps
    port: 8700
"""

VPS_SUITE = VPS + """
suite_apps:
  - name: lauda
    label: Lauda
    description: Editor de texto
  - name: notas
    label: Notas
    description: Anotações
    groups: [admins, guest]
"""

PEOPLE = """
node_tags:
  desktop: "tag:homedesktop"
  nas: "tag:homenas"
tags:
  "tag:homedesktop": [admins]
  "tag:homenas": [admins]
people:
  - name: Fulano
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
    assert cat["domain"] == "example.test"
    assert cat["vps_tailnet_ip"] == "192.0.2.6"
    assert [a["host"] for a in cat["apps"]] == ["apps"]
    assert cat["suite_apps"] == []
    assert cat["tags"] == {"tag:homedesktop": ["admins"], "tag:homenas": ["admins"]}
    assert [p["name"] for p in cat["people"]] == []


def test_real_core_routed_hosts_are_desktop_services():
    cat = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS, enabled=REAL_ENABLED)
    hosts = {s["name"]: s["host"] for s in render.routed(cat)}
    assert hosts == {
        "radicale": "radicale",
        "vaultwarden": "vault", "languagetool": "languagetool",
        "lute": "lute",
        "adguard": "adguard",
        "api": "api",
    }


def test_real_core_has_only_the_api_as_guest():
    """O Redemoinho é guest (mTLS é a credencial); a mídia guest mora no catálogo extra."""
    cat = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS)
    guests = {s["host"] for s in render.routed(cat) if s["exposure"] == "guest"}
    assert guests == {"api"}


def test_real_catalog_internal_services_are_not_routed():
    """Item 401: Kuma, Beszel, ntfy e GUI do Syncthing são internos e não entram em rota, grant ou app."""
    cat = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS)
    render.apply_environment(cat)   # nomes vêm do ambiente, como no deploy
    routed = {s["name"] for s in render.routed(cat)}
    for name in ("uptime-kuma", "metrics", "ntfy", "syncthing"):
        assert name not in routed, name
        svc = next(s for s in cat["services"] if s["name"] == name)
        assert svc["exposure"] == "internal"
        assert "host" not in svc
    sync = next(s for s in cat["services"] if s["name"] == "syncthing-sync")
    assert sync["exposure"] == "local"
    assert sync["port"] == 22000
    policy = json.loads(render.render_policy(cat))
    raw = json.dumps(policy)
    for port in ("3001", "8090", "8093", "8384"):
        assert f"tag:homenas:{port}" not in raw


# ---------------------------------------------------------------- validação das entradas


def test_rejects_vps_ip_not_authelia(tmp_path):
    desktop = DESKTOP.replace("upstream: 192.0.2.6:9091", "upstream: 127.0.0.1:9091")
    with pytest.raises(render.CatalogError, match="vps_tailnet_ip"):
        load(tmp_path, desktop=desktop)


def test_rejects_bad_vps_ip(tmp_path):
    with pytest.raises(render.CatalogError, match="vps_tailnet_ip"):
        load(tmp_path, vps=VPS.replace("192.0.2.6", "nao-e-ip"))


def test_vps_ip_from_environment_overrides_placeholder(tmp_path, monkeypatch):
    """O conf real vence o placeholder de vps.yaml na comparação com o Authelia."""
    monkeypatch.setenv("VPS_TAILNET_IP", "192.0.2.20")
    cat = load(tmp_path)
    assert cat["vps_tailnet_ip"] == "192.0.2.20"
    assert cat["authelia"]["upstream"] == "192.0.2.20:9091"


def test_rejects_bad_vps_ip_from_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("VPS_TAILNET_IP", "nao-e-ip")
    with pytest.raises(render.CatalogError, match="IPv4|VPS_TAILNET_IP"):
        load(tmp_path)


def test_rejects_app_name_clashing_with_service(tmp_path):
    vps = VPS.replace("name: apps", "name: webapp").replace("host: apps", "host: apps2")
    with pytest.raises(render.CatalogError, match="repetido"):
        load(tmp_path, vps=vps)


def test_rejects_app_host_clashing_with_service(tmp_path):
    vps = VPS.replace("host: apps", "host: webapp")
    with pytest.raises(render.CatalogError, match="repetido"):
        load(tmp_path, vps=vps)


def test_rejects_suite_apps_not_a_list(tmp_path):
    with pytest.raises(render.CatalogError, match="suite_apps"):
        load(tmp_path, vps=VPS + "suite_apps: lauda\n")


def test_rejects_suite_app_item_not_a_map(tmp_path):
    with pytest.raises(render.CatalogError, match="mapa"):
        load(tmp_path, vps=VPS + "suite_apps:\n  - lauda\n")


def test_rejects_suite_app_name_invalid(tmp_path):
    with pytest.raises(render.CatalogError, match="inválido"):
        load(tmp_path, vps=VPS + "suite_apps:\n  - name: Lauda!\n")


def test_rejects_duplicate_suite_app_name(tmp_path):
    vps = VPS + "suite_apps:\n  - name: lauda\n  - name: lauda\n"
    with pytest.raises(render.CatalogError, match="repetido"):
        load(tmp_path, vps=vps)


def test_rejects_suite_app_with_unknown_group(tmp_path):
    vps = VPS + "suite_apps:\n  - name: lauda\n    groups: [donos]\n"
    with pytest.raises(render.CatalogError, match="groups"):
        load(tmp_path, vps=vps)


def test_rejects_suite_app_blank_label(tmp_path):
    vps = VPS + 'suite_apps:\n  - name: lauda\n    label: "  "\n'
    with pytest.raises(render.CatalogError, match="label"):
        load(tmp_path, vps=vps)


def test_rejects_duplicate_person(tmp_path):
    with pytest.raises(render.CatalogError, match="pessoa repetida"):
        load(tmp_path, people=PEOPLE.replace("name: joao", "name: Fulano"))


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
    for host in ("webapp", "arquivos", "adminapp", "pwa"):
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
    assert data["groups"]["group:admins"] == ["Fulano@"]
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
    """Item 123: sem rota no desktop, não há grant de guest (nem accept no teste) para o 443 dele."""
    catalog["node_tags"]["nas"] = "tag:homenas"
    for svc in catalog["services"]:
        svc["node"] = "nas"
    data = json.loads(render.render_policy(catalog))
    assert not [g for g in data["grants"] if g["dst"] == ["tag:homedesktop"]]
    assert ["group:guest"] in [g["src"] for g in data["grants"]]  # o 443 do NAS e o da VPS continuam
    tests = {t["src"]: t for t in data["tests"]}
    assert "tag:homedesktop:443" not in tests["joao@"]["accept"]
    assert "tag:homedesktop:443" in tests["Fulano@"]["accept"]  # admin segue com tudo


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
    """Item 144: só o hub do NAS alcança os agentes do Beszel (45876) do desktop e da VPS."""
    data = json.loads(render.render_policy(catalog))
    beszel = [g for g in data["grants"] if g["ip"] == ["tcp:45876"]]
    assert beszel == [{"src": ["tag:homenas"], "dst": ["tag:homedesktop", "tag:proxy"], "ip": ["tcp:45876"]}]


def test_policy_homenas_ssh_only_to_proxy(catalog):
    """O NAS abre a 22 só para a VPS (backup, item 126); não para o desktop nem para guests."""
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
    assert "tag:proxy:443" in tests["Fulano@"]["accept"]
    assert "tag:homedesktop:443" in tests["Fulano@"]["accept"]
    assert "tag:proxy:443" in tests["joao@"]["accept"]
    assert "tag:homedesktop:443" in tests["joao@"]["accept"]
    assert "tag:homenas:443" in tests["Fulano@"]["accept"]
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
    # NAS: 443, Authelia e SSH (backup) para o proxy; não alcança o desktop.
    assert tests["tag:homenas"]["accept"] == ["tag:proxy:443", "tag:proxy:9091", "tag:proxy:22",
                                              "tag:homedesktop:45876", "tag:proxy:45876"]
    assert {"tag:homedesktop:22", "tag:homedesktop:443"} <= set(tests["tag:homenas"]["deny"])
    assert "tag:proxy:22" not in tests["tag:homenas"]["deny"]


def test_policy_tests_need_admin_and_friend(tmp_path):
    with pytest.raises(render.CatalogError, match="guest"):
        render.render_policy(load(tmp_path, people=PEOPLE.replace("groups: [guest]", "groups: [admins]")))


def test_committed_policy_matches_render(tmp_path):
    """A policy versionada em host/headscale é a saída do render com os arquivos reais.

    O catálogo extra (mídia) entra quando existe, como no deploy: a policy inclui as portas cruas
    desses serviços, sem nome de aplicação no núcleo. Sem o extras no checkout, a policy versionada
    (gerada com ele) não é comparável; o teste pula.
    """
    if not REAL_EXTRA:
        pytest.skip("policy versionada inclui o catálogo extra; checkout sem extras/media")
    people = write(tmp_path, "people.yaml", PEOPLE)
    catalog = render.load_catalog(REAL_DESKTOP, people, REAL_VPS, REAL_EXTRA,
                                  enabled=REAL_ENABLED)
    assert REAL_POLICY.read_text(encoding="utf-8") == render.render_policy(catalog)


# ---------------------------------------------------------------- extra-records, apps, grants


def test_extra_records_services_to_desktop_apps_to_vps(catalog):
    records = json.loads(render.render_extra_records(catalog))
    names = [r["name"] for r in records]
    assert names == sorted(names)
    by_name = {r["name"]: r for r in records}
    assert by_name["webapp.example.test"]["value"] == "192.0.2.8"
    assert by_name["adminapp.example.test"]["value"] == "192.0.2.8"
    assert by_name["apps.example.test"]["value"] == "192.0.2.6"
    assert all(r["type"] == "A" for r in records)
    assert "vpn.example.test" not in names and "auth.example.test" not in names


def test_extra_records_point_each_host_to_its_node_ip(tmp_path):
    desktop = DESKTOP.replace("desktop_pc: desktop\n", "desktop_pc: desktop\nnodes:\n  desktop: 192.0.2.8\n  nas: 192.0.2.5\n")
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
    assert records["testnas.example.test"] == "192.0.2.5"
    assert records["webapp.example.test"] == "192.0.2.8"
    assert records["apps.example.test"] == "192.0.2.6"


def test_grants_fragment_matches_policy_grants(catalog):
    fragment = _json(render.render_grants(catalog))
    policy = json.loads(render.render_policy(catalog))
    assert fragment["grants"] == policy["grants"][1:]
    assert fragment["groups"] == policy["groups"]


def test_apps_json_groups_people_and_tags(catalog):
    data = json.loads(render.render_apps(catalog, "2026-11-16"))
    by_name = {a["name"]: a for a in data["apps"]}
    assert by_name["adminapp"]["groups"] == ["admins"]
    assert by_name["webapp"]["groups"] == ["admins", "guest"]
    assert "apps" not in by_name
    assert data["people"]["Fulano"] == ["admins"]
    assert data["people"]["joao"] == ["guest"]
    assert data["people"]["tag:homedesktop"] == ["admins"]


def test_apps_json_includes_suite_apps_with_deep_link(tmp_path):
    data = json.loads(render.render_apps(load(tmp_path, vps=VPS_SUITE), "2026-11-16"))
    by_name = {a["name"]: a for a in data["apps"]}
    assert by_name["lauda"] == {
        "name": "lauda",
        "href": "redemoinho://lauda",
        "groups": ["admins"],
        "label": "Lauda",
        "description": "Editor de texto",
    }
    assert by_name["notas"]["href"] == "redemoinho://notas"
    assert by_name["notas"]["groups"] == ["admins", "guest"]
    # O app `apps` não lista a si mesmo; os serviços seguem com o link https.
    assert "apps" not in by_name
    assert by_name["webapp"]["href"] == "https://webapp.example.test"


def test_real_suite_apps_are_admins_with_redemoinho_links():
    cat = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS)
    by_name = {a["name"]: a for a in json.loads(render.render_apps(cat, "2026-11-30"))["apps"]}
    # O Redemoinho não entra no portal; apps e alertas saíram do repo.
    assert "api" not in by_name


def test_real_apps_json_has_no_netmap():
    """Item 475: o mapa saiu do catálogo; não é rota nem entrada do app."""
    cat = render.load_catalog(REAL_DESKTOP, REAL_PEOPLE, REAL_VPS)
    assert "netmap" not in {s["name"] for s in render.routed(cat)}
    assert "netmap" not in {a["name"] for a in json.loads(render.render_apps(cat, "2026-11-30"))["apps"]}
    records = {r["name"] for r in json.loads(render.render_extra_records(cat))}
    assert "map.example.test" not in records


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
    assert "webapp.other.test" in (out / "extra-records.json").read_text(encoding="utf-8")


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
    friend = next(t for t in data["tests"] if t["src"] == "joao@")
    assert {"tag:homenas:8096", "tag:homenas:8989", "tag:homenas:8080"} <= set(friend["deny"])
    assert "tag:homedesktop:8096" not in friend["deny"]
    assert "tag:homedesktop:9091" not in friend["deny"]


def test_node_without_tag_is_rejected(tmp_path):
    desktop = DESKTOP.replace("desktop_pc: desktop\n", "desktop_pc: desktop\nnodes:\n  desktop: 192.0.2.8\n  nas: 192.0.2.5\n")
    desktop += """  - name: testnas
    host: testnas
    port: 8100
    exposure: guest
    login: none
    note: exceção testada.
    node: nas
"""
    # Sem a tag do nó nas pessoas, o serviço com rota não sabe para onde apontar a porta crua.
    people = PEOPLE.replace('  nas: "tag:homenas"\n', '')
    with pytest.raises(render.CatalogError, match="não tem tag em `node_tags`"):
        load(tmp_path, desktop=desktop, people=people)


def test_node_tag_must_exist_in_tags(tmp_path):
    people = PEOPLE.replace('  desktop: "tag:homedesktop"', '  desktop: "tag:fantasma"')
    with pytest.raises(render.CatalogError, match="não está em `tags`"):
        load(tmp_path, people=people)
