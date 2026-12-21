"""Confere que os arquivos escritos à mão da host/ batem com o catálogo.

- Authelia: os hosts das exceções `one_factor` são exatamente os serviços exposure guest com
  login authelia (mais o radicale) — no núcleo e no fragmento do repo extras. Serviço com login
  oidc não entra na regra do curinga.
- Caddy: o vpn. só libera os caminhos do plano; auth. aponta para o Authelia.
- Authelia: o client `alerts-app` (App Alertas) é público, com PKCE S256, PAR obrigatório,
  form_post e só os escopos do plano (sem openid); o forward-auth aceita Bearer.
- Caddy: a ponte `/oauth2/app/alerts` do auth. devolve 303 para stream.redemoinho.alerts.
Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/vps
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

import pytest

DEPLOY = ROOT / "tools" / "desktop" / "redemoinho-cli" / "deploy"
SCRIPTS = DEPLOY / "vps"
sys.path.insert(0, str(SCRIPTS))

import render_vps as render  # noqa: E402

HOST = ROOT / "ansible" / "files" / "vps" / "host"
COMPOSE = ROOT / "services" / "vps" / "edge" / "compose.yaml"
AUTHELIA = ROOT / "services" / "vps" / "edge" / "authelia"
CATALOG = render.load_catalog(
    ROOT / "ansible" / "files" / "desktop" / "services.yaml",
    ROOT / "ansible" / "files" / "vps" / "people.yaml",
    ROOT / "ansible" / "files" / "vps" / "vps.yaml",
    [ROOT / "extras" / "media" / "services.yaml"] if (ROOT / "extras" / "media" / "services.yaml").is_file() else None,
)

# Regras nominais de serviços fora do núcleo (mídia): fragmento no repo extras.
EXTRA_RULES_FILE = ROOT / "extras" / "media" / "authelia" / "access_control.yml"
HAS_EXTRA_CATALOG = (ROOT / "extras" / "media" / "services.yaml").is_file()


def _rules_from_text(text: str) -> list[tuple[set[str], str, list[str]]]:
    """(hosts, policy, subjects) de cada regra em um trecho de `rules:` do Authelia."""
    out = []
    for block in text.split("- domain:")[1:]:
        hosts = set(re.findall(r"'([a-z]+|\*)\.\{\{ env \"VPN_DOMAIN\" \}\}'", block))
        policy = re.search(r"policy: (\w+)", block).group(1)
        subjects = re.findall(r"'group:([a-z]+)'", block)
        out.append((hosts, policy, subjects))
    return out


def _core_rules() -> list[tuple[set[str], str, list[str]]]:
    text = (AUTHELIA / "configuration.yml").read_text(encoding="utf-8")
    rule = text.split("access_control:", 1)[1].split("identity_providers:", 1)[0]
    return _rules_from_text(rule)


def _extra_rules() -> list[tuple[set[str], str, list[str]]]:
    if not EXTRA_RULES_FILE.is_file():
        return []
    return _rules_from_text(EXTRA_RULES_FILE.read_text(encoding="utf-8"))


def _access_rules() -> list[tuple[set[str], str, list[str]]]:
    return _core_rules() + _extra_rules()


def test_authelia_wildcard_one_factor_is_last_and_no_two_factor_remains():
    """Curinga *.dominio, só admins com um fator (sec-207), por último; nenhuma regra two_factor sobra."""
    rules = _core_rules()
    assert rules[-1][:2] == ({"*"}, "one_factor")
    assert rules[-1][2] == ["admins"]
    assert [p for _, p, _ in _access_rules()].count("two_factor") == 0
    policies = _oidc_data()["identity_providers"]["oidc"]["authorization_policies"]
    assert "admins_2fa" not in policies
    policy = policies["admins_1fa"]
    assert policy["rules"] == [{"policy": "one_factor", "subject": ["group:admins"]}]


def test_authelia_exceptions_match_catalog():
    """Antes do curinga, só as exceções: radicale (admin, um fator) e o que é guest com login authelia."""
    if HAS_EXTRA_CATALOG and not EXTRA_RULES_FILE.is_file():
        pytest.skip("extras tem catálogo de mídia mas não o fragmento de access_control")
    rules = _core_rules()
    exceptions = set().union(*(h for h, _, _ in rules[:-1])) | set().union(*(h for h, _, _ in _extra_rules()))
    guest_authelia = {
        s["host"] for s in CATALOG["services"]
        if s["exposure"] == "guest" and s["login"] == "authelia"
    }
    assert exceptions == {"radicale"} | guest_authelia
    assert all(p == "one_factor" for _, p, _ in rules[:-1] + _extra_rules())


def test_authelia_guest_authelia_services_are_one_factor():
    """Todo guest com login authelia tem regra one_factor própria, para admins e guests."""
    rules = _access_rules()
    guest_authelia = {
        s["host"] for s in CATALOG["services"]
        if s["exposure"] == "guest" and s["login"] == "authelia"
    }
    for host in guest_authelia:
        matching = [(h, p, s) for h, p, s in rules if host in h]
        assert len(matching) == 1, (host, matching)
        matched_hosts, policy, subjects = matching[0]
        assert matched_hosts == {host}
        assert policy == "one_factor"
        assert {"admins", "guest"} <= set(subjects), (host, subjects)


def test_authelia_wildcard_rule_excludes_oidc_services():
    """Serviço com login oidc não passa por forward_auth: não pode estar na regra do curinga."""
    text = (AUTHELIA / "configuration.yml").read_text(encoding="utf-8")
    rule = text.split("access_control:", 1)[1].split("identity_providers:", 1)[0]
    oidc = {s["host"] for s in CATALOG["services"] if s.get("login") == "oidc"}
    assert not any(f"{h}." in rule for h in oidc)


def test_catalog_default_login_is_authelia_and_exceptions_have_note():
    """Item 270: rota sem `login` vira authelia (o default) e a exceção diz o motivo no `note`.

    O conjunto do curinga não muda: as exceções (`oidc`, `app`, `none`) não entram na regra
    do curinga, e os serviços sem `login` continuam authelia como antes.
    """
    for svc in CATALOG["services"]:
        if svc["exposure"] in ("local", "internal"):
            assert "login" not in svc, svc["name"]
            continue
        assert svc["login"] in ("authelia", "oidc", "app", "none"), svc["name"]
        if svc["login"] != "authelia":
            assert svc.get("note", "").strip(), svc["name"]


def _oidc_data() -> dict:
    import yaml
    text = (AUTHELIA / "configuration.yml").read_text(encoding="utf-8")
    # Resolve o template como o Authelia faria: VPN_DOMAIN vira o domínio do catálogo e
    # cada `secret "<caminho>"` vira `SECRET:<caminho>` (o valor real não está no repo).
    flat = re.sub(r'\{\{\s*env "VPN_DOMAIN"\s*\}\}', CATALOG["domain"], text)
    flat = re.sub(r'\{\{\s*secret "([^"]+)"[^}]*\}\}', r"SECRET:\1", flat)
    return yaml.safe_load(flat)


def _oidc_client(client_id: str) -> dict:
    clients = _oidc_data()["identity_providers"]["oidc"]["clients"]
    return next(c for c in clients if c["client_id"] == client_id)


def test_authelia_portal_port_matches_catalog():
    text = (AUTHELIA / "configuration.yml").read_text(encoding="utf-8")
    upstream = CATALOG["authelia"]["upstream"]
    assert upstream.endswith(":9091")
    assert f'address: "tcp://{CATALOG["vps_tailnet_ip"]}:9091/"' in text


def test_authelia_assets_are_mounted_and_configured():
    """Logo/favicon da marca: asset_path no YAML e o diretório montado no compose."""
    text = (AUTHELIA / "configuration.yml").read_text(encoding="utf-8")
    assert "theme: dark" in text
    # asset_path é do bloco `server:` do Authelia, não de topo.
    server = text.split("\nserver:", 1)[1].split("\nlog:", 1)[0]
    assert "  asset_path: '/config/assets/'" in server
    compose = COMPOSE.read_text(encoding="utf-8")
    authelia = compose.split("  authelia:", 1)[1].split("\n  headscale:", 1)[0]
    assert "./authelia/assets:/config/assets:ro" in authelia
    for name in ("logo.png", "favicon.ico"):
        assert (AUTHELIA / "assets" / name).is_file(), name


def test_authelia_forward_auth_is_on_vps_tailnet_ip():
    """O desktop chama o Authelia pelo IP da VPS na tailnet (grant tag:homedesktop -> tag:proxy:9091)."""
    assert CATALOG["authelia"]["upstream"] == f"{CATALOG['vps_tailnet_ip']}:9091"
    assert CATALOG["desktop_tailnet_ip"] == "192.0.2.8"


def test_authelia_listens_only_on_tailnet_ip():
    """Authelia escuta só no IP da tailnet (compose e configuration.yml), nunca em 0.0.0.0 nem
    loopback; a internet fica fechada pelo nftables (9091 fora das regras públicas)."""
    text = COMPOSE.read_text(encoding="utf-8")
    tailnet = CATALOG["vps_tailnet_ip"]
    assert "AUTHELIA_SERVER_ADDRESS: tcp://${VPS_TAILNET_IP" in text
    assert f"{tailnet}:9091" == CATALOG["authelia"]["upstream"]
    authelia = text.split("  authelia:", 1)[1].split("\n  headscale:", 1)[0]
    assert "0.0.0.0" not in authelia
    config = (AUTHELIA / "configuration.yml").read_text(encoding="utf-8")
    assert f'address: "tcp://{tailnet}:9091/"' in config
    nft = (HOST / "nftables" / "infra.nft").read_text(encoding="utf-8")
    public = [line for line in nft.splitlines() if "9091" in line]
    assert all("tailscale0" in line or line.strip().startswith("#") for line in public)


def test_caddy_vps_auth_upstream_is_authelia_tailnet_ip():
    """O Caddy da VPS (auth.) chama o Authelia pelo mesmo IP da tailnet que o forward_auth usa."""
    text = (HOST / "caddy" / "Caddyfile").read_text(encoding="utf-8")
    assert "reverse_proxy {$VPS_TAILNET_IP}:9091" in text
    assert CATALOG["authelia"]["upstream"] == f"{CATALOG['vps_tailnet_ip']}:9091"
    assert "127.0.0.1:9091" not in text


def test_caddy_vps_has_no_wildcard_and_no_desktop_secret():
    text = (HOST / "caddy" / "Caddyfile").read_text(encoding="utf-8")
    assert "*." not in text
    assert "app_gate" not in text


def test_caddy_uses_own_public_resolv_conf():
    """DNS-01 precisa do SOA: o DNS da tailnet responde NOTIMP, então o Caddy não usa o resolv.conf do host."""
    compose = COMPOSE.read_text(encoding="utf-8")
    assert "${MACHINE_CONFIG:?defina MACHINE_CONFIG}/caddy/resolv.conf:/etc/resolv.conf:ro" in compose
    caddy = compose.split("  caddy:", 1)[1].split("\n  authelia:", 1)[0]
    assert "${MACHINE_CONFIG:?defina MACHINE_CONFIG}/caddy/resolv.conf:/etc/resolv.conf:ro" in caddy
    resolv = (HOST / "caddy" / "resolv.conf").read_text(encoding="utf-8")
    assert "nameserver 1.1.1.1" in resolv
    assert "nameserver 1.0.0.1" in resolv
    assert "100.64." not in resolv


def test_caddy_vpn_site_allows_only_plan_paths():
    text = (HOST / "caddy" / "Caddyfile").read_text(encoding="utf-8")
    line = next(line for line in text.splitlines() if line.startswith("\t@headscale path"))
    allowed = set(line.split("path", 1)[1].split())
    assert allowed == {
        "/ts2021", "/key", "/machine/*", "/register/*", "/oidc/*", "/derp*",
        "/bootstrap-dns", "/health", "/apple*", "/windows*", "/generate_204",
    }


def test_caddy_blocks_api_metrics_debug_swagger():
    text = (HOST / "caddy" / "Caddyfile").read_text(encoding="utf-8")
    line = next(line for line in text.splitlines() if line.startswith("\t@blocked path"))
    assert set(line.split("path", 1)[1].split()) == {"/api/*", "/metrics", "/debug/*", "/swagger*"}


def test_headscale_config_matches_plan_values():
    text = (HOST / "headscale" / "config.yaml").read_text(encoding="utf-8")
    assert "listen_addr: 127.0.0.1:8080" in text
    assert "base_domain: ts.example.test" in text
    assert "allowed_groups:\n    - vpn" in text
    assert "urls: []" in text
    assert "register_cache_max_entries: 1024" in text
    assert "expiry: 180d" in text


def test_authelia_forward_auth_accepts_basic_and_bearer():
    text = (AUTHELIA / "configuration.yml").read_text(encoding="utf-8")
    block = text.split("HeaderAuthorization", 1)[1].split("CookieSession", 1)[0]
    schemes = re.findall(r"^\s+- (Basic|Bearer)$", block, re.MULTILINE)
    assert schemes == ["Basic", "Bearer"]
    assert "scheme_basic_cache_lifespan: 0" in block


def test_authelia_alerts_app_client_matches_plan():
    """App Alertas: cliente público, PKCE S256, PAR, form_post, sem openid."""
    client = _oidc_client("alerts-app")
    domain = CATALOG["domain"]
    assert client["public"] is True
    assert client["token_endpoint_auth_method"] == "none"
    assert client["require_pkce"] is True
    assert client["pkce_challenge_method"] == "S256"
    assert client["require_pushed_authorization_requests"] is True
    assert client["consent_mode"] == "explicit"
    assert client["authorization_policy"] == "admins_1fa"
    assert client["lifespan"] == "alerts_app"
    assert client["redirect_uris"] == [f"https://auth.{domain}/oauth2/app/alerts"]
    assert client["scopes"] == ["offline_access"]
    assert "openid" not in client["scopes"]
    assert "audience" not in client
    assert client["grant_types"] == ["authorization_code", "refresh_token"]
    assert client["response_types"] == ["code"]
    assert client["response_modes"] == ["form_post"]


def test_authelia_alerts_app_lifespan_refresh_is_30_days():
    text = (AUTHELIA / "configuration.yml").read_text(encoding="utf-8")
    block = text.split("alerts_app:", 1)[1].split("authorization_policies:", 1)[0]
    assert "refresh_token: 30d" in block
    assert "access_token: 1h" in block


def test_caddy_auth_bridge_turns_form_post_into_app_redirect():
    """A ponte fica no auth. e só para o caminho do app; o resto vai ao Authelia."""
    text = (HOST / "caddy" / "Caddyfile").read_text(encoding="utf-8")
    auth = text.split("auth.{$VPN_DOMAIN} {", 1)[1].split("\n}\n", 1)[0]
    bridge = auth.split("handle /oauth2/app/alerts {", 1)[1].split("\n\t}", 1)[0]
    assert "respond 303" in bridge
    assert "stream.redemoinho.alerts:/oauth2redirect?" in bridge
    assert "no-store" in bridge
    assert auth.index("handle /oauth2/app/alerts") < auth.index("reverse_proxy {$VPS_TAILNET_IP}:9091")
