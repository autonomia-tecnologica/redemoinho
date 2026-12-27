"""Testes do filtro, do /api/apps e do front estático. Rodar: pytest services/local-server/apps"""

from __future__ import annotations

import json
import re
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import app  # noqa: E402

APPS = {
    "apps": [
        {"name": "radicale", "href": "https://radicale.x.test", "groups": ["admins", "guest"]},
        {"name": "vaultwarden", "href": "https://vault.x.test", "groups": ["admins", "guest"]},
        {"name": "filebrowser", "href": "https://files.x.test", "groups": ["admins", "guest"]},
        {"name": "adguard", "href": "https://adguard.x.test", "groups": ["admins"]},
        {"name": "at", "href": "https://at.x.test", "groups": ["admins"]},
    ],
}
# Remote-Groups que o Authelia devolve ao forward_auth do Caddy do NAS.
ADMIN = {"Remote-Groups": "admins,vpn"}
GUEST = {"Remote-Groups": "guest,vpn"}

# Serviços do catálogo núcleo (ansible/files/trusted-device/services.yaml) com SVG em static/icons/.
SERVICES = (
    "vaultwarden", "adguard", "uptime-kuma", "metrics",
    "ntfy", "radicale", "syncthing", "languagetool",
)
# Interface: a mesma família em brand/ui/ e no fim das linhas do portal.
UI_ICONS = ("search", "external-link", "chevron-right")


def names(header: str | None) -> set[str]:
    return {a["name"] for a in app.visible_apps(APPS, app.header_groups(header))}


def test_admin_sees_everything():
    assert names("admins,vpn") == {"radicale", "vaultwarden", "filebrowser", "adguard", "at"}


def test_friend_sees_only_guest_services():
    assert names("guest, vpn") == {"radicale", "vaultwarden", "filebrowser"}


def test_without_the_header_sees_nothing():
    """Sem Remote-Groups (acesso fora do Caddy do NAS): falha fechada."""
    assert names(None) == set()
    assert names("") == set()


def test_unknown_group_sees_nothing():
    assert names("vpn") == set()


def test_missing_files_fail_closed(tmp_path):
    assert app.load_json(tmp_path / "nao-existe.json", {}) == {}
    (tmp_path / "ruim.json").write_text("{não é json", encoding="utf-8")
    assert app.load_json(tmp_path / "ruim.json", {}) == {}


def _serve(data_dir: Path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(data_dir))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


def _get(url: str, headers: dict | None = None):
    try:
        resp = urlopen(Request(url, headers=headers or {}))
        return resp.status, resp.headers, resp.read().decode("utf-8")
    except HTTPError as err:
        return err.code, err.headers, err.read().decode("utf-8")


def _get_bytes(url: str, headers: dict | None = None):
    try:
        resp = urlopen(Request(url, headers=headers or {}))
        return resp.status, resp.headers, resp.read()
    except HTTPError as err:
        return err.code, err.headers, err.read()


def _with_data(tmp_path):
    (tmp_path / "apps.json").write_text(json.dumps(APPS), encoding="utf-8")
    return _serve(tmp_path)


# ---------------------------------------------------------------- /api/apps


def test_api_returns_filtered_json(tmp_path):
    server, url = _with_data(tmp_path)
    try:
        status, headers, body = _get(url + "api/apps", GUEST)
        assert status == 200 and headers["Content-Type"].startswith("application/json")
        assert headers["Cache-Control"] == "no-store"
        items = json.loads(body)["apps"]
        assert {i["name"] for i in items} == {"radicale", "vaultwarden", "filebrowser"}
        for i in items:
            assert set(i) == {"name", "label", "description", "href", "icon"}
            assert i["label"]  # cai no name sem label
        # Só os serviços que têm SVG da marca; filebrowser fica na letra.
        assert {i["name"]: i["icon"] for i in items} == {
            "radicale": "radicale", "vaultwarden": "vaultwarden", "filebrowser": None,
        }
        _, _, stranger = _get(url + "api/apps")
        assert json.loads(stranger) == {"apps": []}
    finally:
        server.shutdown()
        server.server_close()


def test_api_label_and_description_blank_count_as_missing():
    item = app.api_item({"name": "plainapp", "href": "https://b.test", "label": "  ", "description": ""})
    assert item == {"name": "plainapp", "label": "plainapp", "description": None,
                    "href": "https://b.test", "icon": None}
    item = app.api_item({"name": "x", "href": "https://x.test", "label": "X", "description": " Legendas "})
    assert item["label"] == "X" and item["description"] == "Legendas"


def test_api_icon_is_the_first_host_label():
    assert app.api_item({"name": "radicale", "href": "https://radicale.example.test"})["icon"] == "radicale"
    assert app.api_item({"name": "filebrowser", "href": "https://files.x.test"})["icon"] is None
    assert app.api_item({"name": "local", "href": "/sem-host"})["icon"] is None
    assert app.api_item({"name": "sem-link"})["icon"] is None


def test_api_icon_falls_back_to_the_catalog_name_when_host_differs():
    """vault e status não têm SVG; o name do catálogo (vaultwarden, uptime-kuma) tem."""
    assert app.api_item({"name": "vaultwarden", "href": "https://vault.example.test"})["icon"] == "vaultwarden"
    assert app.api_item({"name": "uptime-kuma", "href": "https://status.example.test"})["icon"] == "uptime-kuma"


def test_api_item_for_suite_app_keeps_the_deep_link_and_derives_the_icon():
    """Item 184: redemoinho://<slug>; o host do link é o próprio slug."""
    entry = app.api_item({
        "name": "redemoinho", "href": "redemoinho://redemoinho", "groups": ["admins"],
        "label": "Redemoinho", "description": "App da casa",
    })
    assert entry == {
        "name": "redemoinho", "label": "Redemoinho", "description": "App da casa",
        "href": "redemoinho://redemoinho", "icon": None,
    }
    # App sem ícone no catálogo continua com o deep link e sem ícone.
    assert app.api_item({"name": "lauda", "href": "redemoinho://lauda"})["icon"] is None


def test_extension_icon_comes_from_the_data_dir_by_slug_only(tmp_path):
    """Ícone de extensão: DIR/icons/<slug>.svg; nome fora do padrão nunca sai da pasta."""
    (tmp_path / "icons").mkdir()
    (tmp_path / "icons" / "jellyfin.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "segredo.svg").write_text("<svg>fora</svg>", encoding="utf-8")
    assert app.api_item({"name": "jellyfin", "href": "https://jellyfin.x.test"}, tmp_path)["icon"] == "jellyfin"
    assert app.extension_icon(tmp_path, "../segredo") is None
    server, url = _with_data(tmp_path)
    try:
        status, headers, body = _get(url + "icons/jellyfin.svg")
        assert status == 200 and headers["Content-Type"] == "image/svg+xml" and body == "<svg/>"
        for bad in ("icons/..%2Fsegredo.svg", "icons/x/../../segredo.svg", "icons/Nao.svg"):
            assert _get(url + bad)[0] == 404, bad
    finally:
        server.shutdown()
        server.server_close()


def test_api_unavailable_without_data(tmp_path):
    server, url = _serve(tmp_path)
    try:
        status, _, body = _get(url + "api/apps", ADMIN)
        assert status == 503
        assert json.loads(body)["apps"] == []
    finally:
        server.shutdown()
        server.server_close()


# ---------------------------------------------------------------- front estático


def test_front_is_the_same_for_everyone(tmp_path):
    """A página não depende de quem pede: o filtro mora só no /api/apps."""
    server, url = _with_data(tmp_path)
    try:
        _, h1, admin = _get(url, ADMIN)
        _, _, stranger = _get(url)
        assert admin == stranger
        assert h1["Content-Type"].startswith("text/html") and h1["Cache-Control"] == "no-cache"
        assert "https://" not in admin  # nenhum app no HTML
    finally:
        server.shutdown()
        server.server_close()


def test_front_uses_linux_mono_and_switches_to_google_sans_on_android():
    """Item 229: o mesmo front; mono no desktop, Google Sans quando app.js vê Android."""
    js = (app.STATIC_DIR / "app.js").read_text(encoding="utf-8")
    css = (app.STATIC_DIR / "app.css").read_text(encoding="utf-8")
    assert 'if (IS_ANDROID) {' in js
    assert 'document.documentElement.classList.add("android");' in js
    assert (
        'font-family: "Hack Nerd Font Mono", "Noto Sans Mono", "monospace";'
        in css
    )
    assert (
        'html.android body { font-family: "Google Sans", Roboto, sans-serif; }'
        in css
    )


def test_page_csp_is_self_only_without_inline(tmp_path):
    server, url = _serve(tmp_path)
    try:
        _, headers, page = _get(url)
        csp = headers["Content-Security-Policy"]
        for directive in ("default-src 'none'", "script-src 'self'", "style-src 'self'",
                          "connect-src 'self'", "manifest-src 'self'", "worker-src 'self'",
                          "frame-ancestors 'none'"):
            assert directive in csp
        assert "unsafe" not in csp and "nonce" not in csp and "http" not in csp
        assert headers["X-Frame-Options"] == "DENY" and headers["X-Content-Type-Options"] == "nosniff"
        # nada inline nem externo no HTML
        assert re.findall(r"<script[^>]*>", page) == ['<script src="/app.js" defer>']
        assert "<style" not in page and 'style="' not in page
        assert not re.search(r"\son[a-z]+=", page)
        assert all(h.startswith("/") and not h.startswith("//")
                   for h in re.findall(r'(?:href|src)="([^"]+)"', page))
    finally:
        server.shutdown()
        server.server_close()


def test_static_files_are_served_without_data(tmp_path):
    server, url = _serve(tmp_path)
    try:
        for path, (_, ctype, cache) in app.STATIC_FILES.items():
            status, headers, body = _get_bytes(url + path.lstrip("/"))
            assert status == 200, path
            assert headers["Content-Type"] == ctype and headers["Cache-Control"] == cache
            assert body
        st, _, manifest = _get_bytes(url + "manifest.webmanifest")
        doc = json.loads(manifest)
        assert doc["display"] == "standalone" and doc["start_url"] == "/"
        assert {i["purpose"] for i in doc["icons"]} == {"any", "maskable"}
        for icon in doc["icons"]:
            _, _, png = _get_bytes(url + icon["src"].lstrip("/"))
            assert png[:8] == b"\x89PNG\r\n\x1a\n"
    finally:
        server.shutdown()
        server.server_close()


def test_service_icons_are_the_brand_svgs_in_static_files():
    expected = {f"/icons/{name}.svg" for name in SERVICES}
    assert len(expected) == 8
    assert expected <= set(app.STATIC_FILES)
    for path in expected:
        filename, ctype, cache = app.STATIC_FILES[path]
        assert filename == path.lstrip("/")
        assert ctype == "image/svg+xml"
        assert cache == "public, max-age=86400"
        assert "<svg" in (app.STATIC_DIR / filename).read_text(encoding="utf-8")


def test_ui_icons_are_the_brand_svgs_in_static_files():
    expected = {f"/icons/ui/{name}.svg" for name in UI_ICONS}
    assert expected <= set(app.STATIC_FILES)
    brand = Path(__file__).resolve().parents[3] / "brand" / "ui"
    for name in UI_ICONS:
        path = f"/icons/ui/{name}.svg"
        filename, ctype, cache = app.STATIC_FILES[path]
        assert filename == f"icons/ui/{name}.svg"
        assert ctype == "image/svg+xml"
        assert cache == "public, max-age=86400"
        assert (app.STATIC_DIR / filename).read_bytes() == (brand / f"{name}.svg").read_bytes()


def test_icon_is_served_and_unknown_or_traversal_is_404(tmp_path):
    server, url = _serve(tmp_path)
    try:
        status, headers, body = _get_bytes(url + "icons/radicale.svg")
        assert status == 200
        assert headers["Content-Type"] == "image/svg+xml"
        assert headers["Cache-Control"] == "public, max-age=86400"
        assert b"<svg" in body
        for path in ("icons/nao-existe.svg", "icons/../app.py"):
            status, headers, _ = _get(url + path)
            assert status == 404, path
            assert "script-src 'self'" in headers["Content-Security-Policy"]
    finally:
        server.shutdown()
        server.server_close()


def test_ui_icon_is_served(tmp_path):
    server, url = _serve(tmp_path)
    try:
        status, headers, body = _get_bytes(url + "icons/ui/external-link.svg")
        assert status == 200
        assert headers["Content-Type"] == "image/svg+xml"
        assert headers["Cache-Control"] == "public, max-age=86400"
        assert b'stroke="currentColor"' in body
    finally:
        server.shutdown()
        server.server_close()


def test_service_worker_csp_and_never_caches_the_api(tmp_path):
    server, url = _serve(tmp_path)
    try:
        _, headers, sw = _get(url + "sw.js")
        assert headers["Content-Security-Policy"] == "default-src 'none'; connect-src 'self'"
        shell = re.search(r"const SHELL = \[(.*?)\];", sw, re.S).group(1)
        assert "/api/" not in shell  # a lista é por pessoa: fora do cache do worker
        cached = set(re.findall(r'"(/[^"]*)"', shell))
        assert cached <= set(app.STATIC_FILES) and "/" in cached
    finally:
        server.shutdown()
        server.server_close()


def test_service_worker_caches_the_row_icons_for_offline(tmp_path):
    """Sem o SVG no SHELL, offline o mask-image falha e o currentColor pinta um quadrado cheio."""
    server, url = _serve(tmp_path)
    try:
        _, _, sw = _get(url + "sw.js")
        assert 'const VERSION = "2026-11-30.2";' in sw
        shell = re.search(r"const SHELL = \[(.*?)\];", sw, re.S).group(1)
        cached = set(re.findall(r'"(/[^"]*)"', shell))
        for path in ("/icons/ui/external-link.svg", "/icons/ui/chevron-right.svg"):
            assert path in cached, path
            assert path in app.STATIC_FILES, path
    finally:
        server.shutdown()
        server.server_close()


def test_unknown_paths_are_404(tmp_path):
    server, url = _serve(tmp_path)
    try:
        for path in ("nao-existe", "static/sw.js", "app.py", "..%2fapp.py", "icon-999.png", "api/apps/x"):
            status, headers, _ = _get(url + path)
            assert status == 404, path
            assert "script-src 'self'" in headers["Content-Security-Policy"]
    finally:
        server.shutdown()
        server.server_close()
