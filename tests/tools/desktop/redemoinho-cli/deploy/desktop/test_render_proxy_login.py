"""Tests for `proxy_login` and the antispoof of the Authelia routes (sec-206, item 590).

`json_body` swaps the body of the login POST by the Authelia group; `form_body` does it with an
urlencoded form for admins only (403 for anyone else, item 596); `basic` injects Authorization
from a file in /etc/caddy/creds. Every authelia route drops the client's Remote-* first. The
runtime proof (two Caddy containers) is in the item; here the generated Caddyfile is checked.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[5] / "tools" / "desktop" / "redemoinho-cli" / "deploy" / "desktop"))

import render  # noqa: E402
from catalog_fixtures import MINIMAL, write_catalog  # noqa: E402

MEDIA = """  - name: media
    host: media
    port: 8300
    exposure: guest
    auth_strip_headers: [Authorization]
    public_paths: [/System/Info/Public]
    proxy_login:
      type: json_body
      path: /Users/AuthenticateByName
      guest_body: {Username: guest, Pw: ""}
      admin_only_paths: [/Users/Password, /Users/*/Password]
      fixed_responses:
        - path: /Users/Public
          body: [{Name: Entrar, HasPassword: false}]
"""

ARR = """  - name: arr
    host: arr
    port: 8301
    exposure: admin
    proxy_login:
      type: basic
"""

INDEX = """  - name: index
    host: index
    port: 8303
    exposure: admin
    proxy_login:
      type: form_body
      path: /login
"""

BOOKS = """  - name: books
    host: books
    port: 8302
    exposure: guest
    bypass_paths: [/opds, /opds/*]
    proxy_login:
      type: basic
      guest_file: books-basic-guest
"""


def _render(tmp_path: Path, extra: str) -> str:
    data = render.load_catalog(write_catalog(tmp_path, MINIMAL + extra))
    return render.render_desktop_caddy(data)


def _site(text: str, host: str) -> str:
    return text.split(f"{host}.example.test {{", 1)[1].split("\n}\n", 1)[0]


def _load_error(tmp_path: Path, extra: str) -> str:
    with pytest.raises(render.CatalogError) as info:
        render.load_catalog(write_catalog(tmp_path, MINIMAL + extra))
    return str(info.value)


# ---------------------------------------------------------------- antispoof


def test_every_authelia_route_drops_client_remote_headers_before_anything(tmp_path):
    text = _render(tmp_path, MEDIA + ARR + INDEX)
    for host in ("adminapp", "pwa", "media", "arr", "index"):
        site = _site(text, host)
        route = site.split("route {\n", 1)[1]
        first = [line.strip() for line in route.splitlines()[:4]]
        assert first == [f"request_header -{h}" for h in ("Remote-User", "Remote-Groups",
                                                         "Remote-Name", "Remote-Email")], host
        assert route.index("request_header -Remote-Groups") < route.index("forward_auth")


def test_route_without_authelia_has_no_strip(tmp_path):
    site = _site(_render(tmp_path, ""), "webapp")
    assert "request_header" not in site and "route {" not in site


def test_bypass_drops_remote_headers_on_the_way_to_the_app(tmp_path):
    site = _site(_render(tmp_path, ""), "pwa")
    bypass = site.split("handle @pwa_bypass {", 1)[1].split("\n\t}\n", 1)[0]
    for header in ("Remote-User", "Remote-Groups", "Remote-Name", "Remote-Email"):
        assert f"header_up -{header}" in bypass


def _admin_regexp(site: str) -> re.Pattern:
    pattern = re.search(r"header_regexp Remote-Groups `([^`]+)`", site).group(1)
    return re.compile(pattern)


@pytest.mark.parametrize("groups", ["admins", "dev,admins", "admins,guest", "dev, admins ,vpn"])
def test_admin_group_matches_whole_item(tmp_path, groups):
    assert _admin_regexp(_site(_render(tmp_path, MEDIA), "media")).search(groups)


@pytest.mark.parametrize("groups", ["notadmins", "admins2", "guest", "", "guest,notadmins,vpn", "xadmins,guest"])
def test_admin_group_does_not_match_lookalikes(tmp_path, groups):
    assert not _admin_regexp(_site(_render(tmp_path, MEDIA), "media")).search(groups)


def test_glob_header_matcher_is_gone(tmp_path):
    assert "*admins*" not in _render(tmp_path, MEDIA + ARR + BOOKS)


# ---------------------------------------------------------------- json_body


def test_json_body_order_and_bodies(tmp_path):
    site = _site(_render(tmp_path, MEDIA), "media")
    order = [
        "request_header -Remote-User",
        "@media_fixed0 path /Users/Public",
        "@media_public path /System/Info/Public",
        "forward_auth 192.0.2.6:9091",
        "@media_admin_only {",
        "@media_login_admin {",
        "@media_login_guest {",
        "\t\t\treverse_proxy 127.0.0.1:8300\n\t\t}",
    ]
    positions = [site.index(item) for item in order]
    assert positions == sorted(positions)
    assert "set {file./etc/caddy/creds/media-login-admin.json}" in site
    assert 'set `{"Username":"guest","Pw":""}`' in site
    assert 'respond `[{"Name":"Entrar","HasPassword":false}]` 200' in site
    assert "header Content-Type application/json" in site


def test_json_body_login_matchers(tmp_path):
    site = _site(_render(tmp_path, MEDIA), "media")
    admin = site.split("@media_login_admin {", 1)[1].split("}", 1)[0]
    guest = site.split("@media_login_guest {", 1)[1].split("}", 1)[0]
    assert "method POST" in admin and "path /Users/AuthenticateByName" in admin
    assert "header_regexp Remote-Groups" in admin
    assert "method POST" in guest and "header_regexp" not in guest


def test_admin_only_paths_answer_403_to_non_admin(tmp_path):
    site = _site(_render(tmp_path, MEDIA), "media")
    block = site.split("@media_admin_only {", 1)[1].split("handle @media_admin_only {", 1)
    assert "path /Users/Password /Users/*/Password" in block[0]
    assert "not header_regexp Remote-Groups" in block[0]
    assert block[1].split("}", 1)[0].strip() == "respond 403"


def test_client_authorization_still_reaches_the_app(tmp_path):
    """The MediaBrowser Authorization of the client goes on: only stripped towards Authelia."""
    site = _site(_render(tmp_path, MEDIA), "media")
    after = site.split("forward_auth", 1)[1].split("\t\t\t}\n", 1)[1]
    assert "Authorization" not in after


def test_custom_admin_group_and_file(tmp_path):
    extra = MEDIA.replace("      type: json_body\n",
                          "      type: json_body\n      admin_group: staff\n      admin_file: m.json\n")
    site = _site(_render(tmp_path, extra), "media")
    assert "\\s*staff\\s*" in site and "{file./etc/caddy/creds/m.json}" in site


# ---------------------------------------------------------------- form_body


def _block(site: str, opener: str) -> str:
    return site.split(opener, 1)[1].split("\n\t\t\t}\n", 1)[0]


def test_form_body_admin_gets_file_and_others_get_403(tmp_path):
    site = _site(_render(tmp_path, INDEX), "index")
    admin = site.split("@index_login_admin {", 1)[1].split("}", 1)[0]
    denied = site.split("@index_login_denied {", 1)[1].split("}", 1)[0]
    for matcher in (admin, denied):
        assert "method POST" in matcher and "path /login" in matcher
    assert "\theader_regexp Remote-Groups" in admin and "not header_regexp" not in admin
    assert "not header_regexp Remote-Groups" in denied
    handle = _block(site, "handle @index_login_admin {")
    assert "request_header Content-Type application/x-www-form-urlencoded" in handle
    assert "set {file./etc/caddy/creds/index-login-admin.form}" in handle
    assert _block(site, "handle @index_login_denied {").strip() == "respond 403"
    assert site.count("index-login-admin.form") == 1, "the admin's form only in the admin handle"


def test_form_body_order(tmp_path):
    site = _site(_render(tmp_path, INDEX), "index")
    order = ["request_header -Remote-Groups", "forward_auth 192.0.2.6:9091", "@index_login_admin {",
             "@index_login_denied {", "handle @index_login_admin {", "handle @index_login_denied {",
             "\t\t\treverse_proxy 127.0.0.1:8303\n\t\t}"]
    positions = [site.index(item) for item in order]
    assert positions == sorted(positions)


# ---------------------------------------------------------------- basic


def test_basic_single_credential(tmp_path):
    site = _site(_render(tmp_path, ARR), "arr")
    fa = site.split("forward_auth", 1)[1].split("\t\t\t}\n", 1)
    assert "header_up -Authorization" in fa[0]
    assert "reverse_proxy 127.0.0.1:8301 {\n\t\t\t\theader_up Authorization {file./etc/caddy/creds/arr-basic}" in fa[1]
    assert "header_regexp" not in site


def test_basic_split_by_group_and_bypass_gets_guest(tmp_path):
    site = _site(_render(tmp_path, BOOKS), "books")
    bypass = site.split("handle @books_bypass {", 1)[1].split("\n\t}\n", 1)[0]
    assert "header_up Authorization {file./etc/caddy/creds/books-basic-guest}" in bypass
    assert "books-basic}" not in bypass
    route = site.split("route {", 1)[1]
    assert route.index("handle @books_admin {") < route.index("books-basic}") < route.index("books-basic-guest}")


# ---------------------------------------------------------------- validation


@pytest.mark.parametrize(
    ("extra", "needle"),
    [
        (ARR.replace("type: basic", "type: header"), "proxy_login.type"),
        (ARR.replace("type: basic", "type: basic\n      path: /x"), "chave desconhecida"),
        (INDEX.replace("path: /login", "path: /login\n      guest_body: {a: b}"), "chave desconhecida"),
        (INDEX.replace("      path: /login\n", ""), "caminhos com /"),
        (INDEX.replace("exposure: admin", "exposure: guest"), "form_body só vale com exposure admin"),
        (INDEX.replace("path: /login", "path: /login\n      admin_file: a/b"), "admin_file"),
        (INDEX.replace("    exposure: admin\n", "    exposure: admin\n    public_paths: [/login]\n"),
         "caminho aberto"),
        (MEDIA.replace("      guest_body: {Username: guest, Pw: \"\"}\n", ""), "guest_body"),
        (MEDIA.replace("Username: guest", "Username: \"{path}\""), "chave, crase"),
        (MEDIA.replace("Username: guest", "Username: \"a`b\""), "chave, crase"),
        (MEDIA.replace("path: /Users/AuthenticateByName", "path: Users"), "caminhos com /"),
        (MEDIA.replace("guest_body: {Username: guest, Pw: \"\"}", "guest_body: guest"), "mapa ou uma lista"),
        (MEDIA.replace("type: json_body", "type: json_body\n      admin_group: Admins"), "admin_group"),
        (MEDIA.replace("type: json_body", "type: json_body\n      admin_file: ../x"), "admin_file"),
        (MEDIA.replace("- path: /Users/Public", "- path: /System/Info/Public"), "caminho aberto"),
        (BOOKS.replace("      guest_file: books-basic-guest\n", ""), "guest_file"),
        (ARR.replace("exposure: admin", "exposure: guest"), "só vale com exposure admin"),
        (ARR + "    header_up:\n      Authorization: /run/x\n", "Authorization"),
        (ARR.replace("    exposure: admin\n", "    exposure: admin\n    login: app\n    note: app.\n"),
         "login authelia"),
    ],
)
def test_invalid_proxy_login_is_rejected(tmp_path, extra, needle):
    assert needle in _load_error(tmp_path, extra)


def test_proxy_login_on_local_service_is_rejected(tmp_path):
    text = MINIMAL.replace("    exposure: local\n", "    exposure: local\n    proxy_login:\n      type: basic\n")
    with pytest.raises(render.CatalogError, match="exposure local"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_remote_user_map_is_rejected(tmp_path):
    extra = ARR.replace("    proxy_login:\n      type: basic\n",
                        "    remote_user_map:\n      header: Remote-Groups\n")
    assert "use `proxy_login`" in _load_error(tmp_path, extra)
