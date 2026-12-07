"""Confere que os arquivos escritos à mão da host/ batem com o catálogo.

- Authelia: os hosts da regra two_factor são exatamente os serviços exposure admin com
  login authelia (o forward_auth). Serviço com login oidc (Immich) não entra na regra.
- Authelia: o client OIDC `immich` bate com o catálogo (host, redirect URIs, policy
  admins_2fa com group:admins, client_secret_post, scopes).
- Caddy: o vpn. só libera os caminhos do plano; auth. aponta para o Authelia.
- Authelia: o client `alerts-app` (App Alertas) é público, com PKCE S256, PAR obrigatório,
  form_post e só os escopos do plano (sem openid); o forward-auth aceita Bearer.
- Caddy: a ponte `/oauth2/app/alerts` do auth. devolve 303 para stream.redemoinho.alerts.
Rodar: pytest ansible/scripts/vps/tests
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import render  # noqa: E402

HOST = Path(__file__).resolve().parents[1].parents[1] / "files" / "vps" / "host"
CATALOG = render.load_catalog(
    Path(__file__).resolve().parents[1].parents[1] / "files" / "desktop" / "services.yaml",
    Path(__file__).resolve().parents[1].parents[1] / "files" / "vps" / "people.yaml",
    Path(__file__).resolve().parents[1].parents[1] / "files" / "vps" / "vps.yaml",
)


def _access_rules() -> list[tuple[set[str], str]]:
    """(hosts, policy) de cada regra de access_control do Authelia."""
    text = (HOST / "authelia" / "configuration.yml").read_text(encoding="utf-8")
    rule = text.split("access_control:", 1)[1].split("identity_providers:", 1)[0]
    out = []
    for block in rule.split("- domain:")[1:]:
        hosts = set(re.findall(r"'([a-z]+|\*)\.\{\{ env \"VPN_DOMAIN\" \}\}'", block))
        policy = re.search(r"policy: (\w+)", block).group(1)
        out.append((hosts, policy))
    return out


def test_authelia_wildcard_two_factor_is_last_and_only_two_factor_rule():
    """Curinga *.dominio, só admins com 2FA, por último: serviço admin novo não pede deploy da VPS."""
    rules = _access_rules()
    assert rules[-1] == ({"*"}, "two_factor")
    assert [p for _, p in rules].count("two_factor") == 1
    text = (HOST / "authelia" / "configuration.yml").read_text(encoding="utf-8")
    block = text.split("'*.{{", 1)[1].split("identity_providers:", 1)[0]
    assert "'group:admins'" in block and "group:guest" not in block


def test_authelia_exceptions_match_catalog():
    """Antes do curinga, só as exceções: radicale (admin, um fator) e o que é guest com login authelia."""
    rules = _access_rules()
    exceptions = set().union(*(h for h, _ in rules[:-1]))
    guest_authelia = {
        s["host"] for s in CATALOG["services"]
        if s["exposure"] == "guest" and s["login"] == "authelia"
    }
    assert exceptions == {"radicale"} | guest_authelia
    assert all(p == "one_factor" for _, p in rules[:-1])


def test_authelia_guest_authelia_services_are_one_factor():
    """Todo guest com login authelia (Calibre e Jellyfin) tem regra one_factor própria."""
    rules = _access_rules()
    guest_authelia = {
        s["host"] for s in CATALOG["services"]
        if s["exposure"] == "guest" and s["login"] == "authelia"
    }
    assert guest_authelia == {"calibre", "jellyfin"}
    for host in guest_authelia:
        assert [(h, p) for h, p in rules if host in h] == [({host}, "one_factor")]


def test_authelia_calibre_one_factor_matches_guest_catalog():
    """Calibre (exposure guest, login authelia): one_factor para admins e guests."""
    rules = _access_rules()
    calibre_rules = [(h, p) for h, p in rules if "calibre" in h]
    assert calibre_rules == [({"calibre"}, "one_factor")]
    text = (HOST / "authelia" / "configuration.yml").read_text(encoding="utf-8")
    block = text.split("calibre.{{", 1)[1].split("- domain:", 1)[0]
    assert "'group:admins'" in block and "'group:guest'" in block


def test_authelia_jellyfin_one_factor_matches_catalog():
    """Jellyfin: guest com login authelia, one_factor para admins e guests."""
    rules = _access_rules()
    assert [(h, p) for h, p in rules if "jellyfin" in h] == [({"jellyfin"}, "one_factor")]
    text = (HOST / "authelia" / "configuration.yml").read_text(encoding="utf-8")
    block = text.split("jellyfin.{{", 1)[1].split("- domain:", 1)[0]
    assert "'group:admins'" in block and "'group:guest'" in block
    assert "policy: one_factor" in block


def test_authelia_two_factor_rule_excludes_oidc_services():
    """Immich (login oidc) não passa por forward_auth: não pode estar na regra two_factor."""
    text = (HOST / "authelia" / "configuration.yml").read_text(encoding="utf-8")
    rule = text.split("access_control:", 1)[1].split("identity_providers:", 1)[0]
    oidc = {s["host"] for s in CATALOG["services"] if s.get("login") == "oidc"}
    assert oidc == {"immich"}
    assert not any(f"{h}." in rule for h in oidc)


def test_catalog_default_login_is_authelia_and_exceptions_have_note():
    """Item 270: rota sem `login` vira authelia (o default) e a exceção diz o motivo no `note`.

    O conjunto two_factor não muda: as exceções (`oidc`, `app`, `none`) não entram na regra
    do curinga, e os serviços sem `login` continuam authelia como antes.
    """
    for svc in CATALOG["services"]:
        if svc["exposure"] in ("local", "internal"):
            assert "login" not in svc, svc["name"]
            continue
        assert svc["login"] in ("authelia", "oidc", "app", "none"), svc["name"]
        if svc["login"] != "authelia":
            assert svc.get("note", "").strip(), svc["name"]


def _oidc_client(client_id: str) -> dict:
    import yaml
    text = (HOST / "authelia" / "configuration.yml").read_text(encoding="utf-8")
    # Resolve o template como o Authelia faria: VPN_DOMAIN vira o domínio do catálogo e
    # cada `secret "<caminho>"` vira `SECRET:<caminho>` (o valor real não está no repo).
    flat = re.sub(r'\{\{\s*env "VPN_DOMAIN"\s*\}\}', CATALOG["domain"], text)
    flat = re.sub(r'\{\{\s*secret "([^"]+)"[^}]*\}\}', r"SECRET:\1", flat)
    data = yaml.safe_load(flat)
    clients = data["identity_providers"]["oidc"]["clients"]
    return next(c for c in clients if c["client_id"] == client_id)


def test_authelia_immich_client_matches_catalog():
    immich = next(s for s in CATALOG["services"] if s["name"] == "immich")
    client = _oidc_client("immich")
    domain = CATALOG["domain"]
    assert client["redirect_uris"] == [
        f"https://{immich['host']}.{domain}/auth/login",
        f"https://{immich['host']}.{domain}/user-settings",
        f"https://{immich['host']}.{domain}/api/oauth/mobile-redirect",
        "app.immich:///oauth-callback",
    ]
    assert client["scopes"] == ["openid", "profile", "email"]
    assert client["authorization_policy"] == "admins_2fa"
    assert client["token_endpoint_auth_method"] == "client_secret_post"
    assert client["public"] is False
    assert client["client_secret"] == "SECRET:/secrets/immich_oidc_client_secret_digest"


def test_authelia_immich_policy_is_two_factor_for_admins():
    text = (HOST / "authelia" / "configuration.yml").read_text(encoding="utf-8")
    block = text.split("admins_2fa:", 1)[1].split("clients:", 1)[0]
    assert "policy: two_factor" in block
    assert "'group:admins'" in block


def test_authelia_portal_port_matches_catalog():
    text = (HOST / "authelia" / "configuration.yml").read_text(encoding="utf-8")
    upstream = CATALOG["authelia"]["upstream"]
    assert upstream.endswith(":9091")
    assert f'address: "tcp://{CATALOG["vps_tailnet_ip"]}:9091/"' in text


def test_authelia_assets_are_mounted_and_configured():
    """Logo/favicon da marca: asset_path no YAML e o diretório montado no compose."""
    text = (HOST / "authelia" / "configuration.yml").read_text(encoding="utf-8")
    assert "theme: dark" in text
    # asset_path é do bloco `server:` do Authelia, não de topo.
    server = text.split("\nserver:", 1)[1].split("\nlog:", 1)[0]
    assert "  asset_path: '/config/assets/'" in server
    compose = (HOST / "compose.yaml").read_text(encoding="utf-8")
    authelia = compose.split("  authelia:", 1)[1].split("\n  headscale:", 1)[0]
    assert "./authelia/assets:/config/assets:ro" in authelia
    for name in ("logo.png", "favicon.ico"):
        assert (HOST / "authelia" / "assets" / name).is_file(), name


def test_authelia_forward_auth_is_on_vps_tailnet_ip():
    """O desktop chama o Authelia pelo IP da VPS na tailnet (grant tag:homedesktop -> tag:proxy:9091)."""
    assert CATALOG["authelia"]["upstream"] == f"{CATALOG['vps_tailnet_ip']}:9091"
    assert CATALOG["desktop_tailnet_ip"] == "192.0.2.8"


def test_authelia_listens_only_on_tailnet_ip():
    """Authelia escuta só no IP da tailnet (compose e configuration.yml), nunca em 0.0.0.0 nem
    loopback; a internet fica fechada pelo nftables (9091 fora das regras públicas)."""
    text = (HOST / "compose.yaml").read_text(encoding="utf-8")
    tailnet = CATALOG["vps_tailnet_ip"]
    assert "AUTHELIA_SERVER_ADDRESS: tcp://${VPS_TAILNET_IP" in text
    assert f"{tailnet}:9091" == CATALOG["authelia"]["upstream"]
    authelia = text.split("  authelia:", 1)[1].split("\n  headscale:", 1)[0]
    assert "0.0.0.0" not in authelia
    config = (HOST / "authelia" / "configuration.yml").read_text(encoding="utf-8")
    assert f'address: "tcp://{tailnet}:9091/"' in config
    nft = (HOST / "nftables" / "infra.nft").read_text(encoding="utf-8")
    public = [l for l in nft.splitlines() if "9091" in l]
    assert all("tailscale0" in l or l.strip().startswith("#") for l in public)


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
    compose = (HOST / "compose.yaml").read_text(encoding="utf-8")
    assert "./caddy/resolv.conf:/etc/resolv.conf:ro" in compose
    caddy = compose.split("  caddy:", 1)[1].split("\n  authelia:", 1)[0]
    assert "./caddy/resolv.conf:/etc/resolv.conf:ro" in caddy
    resolv = (HOST / "caddy" / "resolv.conf").read_text(encoding="utf-8")
    assert "nameserver 1.1.1.1" in resolv
    assert "nameserver 1.0.0.1" in resolv
    assert "100.64." not in resolv


def test_caddy_vpn_site_allows_only_plan_paths():
    text = (HOST / "caddy" / "Caddyfile").read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith("\t@headscale path"))
    allowed = set(line.split("path", 1)[1].split())
    assert allowed == {
        "/ts2021", "/key", "/machine/*", "/register/*", "/oidc/*", "/derp*",
        "/bootstrap-dns", "/health", "/apple*", "/windows*", "/generate_204",
    }


def test_caddy_blocks_api_metrics_debug_swagger():
    text = (HOST / "caddy" / "Caddyfile").read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith("\t@blocked path"))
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
    text = (HOST / "authelia" / "configuration.yml").read_text(encoding="utf-8")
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
    assert client["authorization_policy"] == "admins_2fa"
    assert client["lifespan"] == "alerts_app"
    assert client["redirect_uris"] == [f"https://auth.{domain}/oauth2/app/alerts"]
    assert client["scopes"] == ["offline_access"]
    assert "openid" not in client["scopes"]
    assert "audience" not in client
    assert client["grant_types"] == ["authorization_code", "refresh_token"]
    assert client["response_types"] == ["code"]
    assert client["response_modes"] == ["form_post"]


def test_authelia_alerts_app_lifespan_refresh_is_30_days():
    text = (HOST / "authelia" / "configuration.yml").read_text(encoding="utf-8")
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

