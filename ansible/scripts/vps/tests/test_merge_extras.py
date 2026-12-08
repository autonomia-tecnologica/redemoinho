"""Testes do merge dos fragmentos de mídia no Authelia da VPS."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(SCRIPTS))

import merge_extras  # noqa: E402

# No comment marker on purpose: insertion is found by structure (the wildcard rule and the
# clients key), and presence is found by domain/client_id, not by a string marker.
CORE = """\
access_control:
  default_policy: deny
  rules:
    - domain:
        - 'radicale.{{ env "VPN_DOMAIN" }}'
      subject:
        - 'group:admins'
      policy: one_factor
    # Curinga: tudo o que não casou acima é admin com 2FA.
    - domain:
        - '*.{{ env "VPN_DOMAIN" }}'
      subject:
        - 'group:admins'
      policy: two_factor

identity_providers:
  oidc:
    clients:
      - client_id: headscale
        client_name: Headscale
"""

ACCESS = """\
rules:
  # Guest app
  - domain:
      - 'guestapp.{{ env "VPN_DOMAIN" }}'
    subject:
      - 'group:admins'
      - 'group:guest'
    policy: one_factor
"""

CLIENTS = """\
clients:
  # OIDC app
  - client_id: oidcapp
    client_name: OIDC app
    redirect_uris:
      - 'https://oidcapp.{{ env "VPN_DOMAIN" }}/auth/login'
"""

MEDIA_ACCESS = """\
rules:
  - domain:
      - 'books.{{ env "VPN_DOMAIN" }}'
    subject:
      - 'group:admins'
      - 'group:guest'
    policy: one_factor
  - domain:
      - 'streaming.{{ env "VPN_DOMAIN" }}'
    subject:
      - 'group:admins'
      - 'group:guest'
      - 'group:vpn'
    policy: one_factor
"""

MEDIA_CLIENTS = """\
clients:
  - client_id: photos
    client_name: Photos
    redirect_uris:
      - 'https://photos.{{ env "VPN_DOMAIN" }}/auth/login'
      - 'app.photos:///oauth-callback'
"""


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_media_rules_go_before_wildcard_and_clients_after_core(tmp_path: Path) -> None:
    access = _write(tmp_path, "access.yml", ACCESS)
    clients = _write(tmp_path, "clients.yml", CLIENTS)

    out = merge_extras.merge(CORE, str(access), str(clients))

    access_pos = out.index("guestapp.")
    wildcard_pos = out.index("*.{{ env")
    assert access_pos < wildcard_pos
    assert out.count("client_id: headscale") == 1
    assert out.count("client_id: oidcapp") == 1
    assert out.index("client_id: headscale") < out.index("client_id: oidcapp")


def test_core_that_already_has_the_media_items_is_unchanged(tmp_path: Path) -> None:
    # This is the deploy failure: the core already carries books/streaming and the Photos client.
    core = merge_extras.merge(CORE, str(_write(tmp_path, "a.yml", MEDIA_ACCESS)),
                              str(_write(tmp_path, "c.yml", MEDIA_CLIENTS)))
    again = merge_extras.merge(core, str(tmp_path / "a.yml"), str(tmp_path / "c.yml"))
    assert again == core
    assert again.count("books.") == 1
    assert again.count("streaming.") == 1
    assert again.count("client_id: photos") == 1


def test_merge_is_idempotent(tmp_path: Path) -> None:
    access = _write(tmp_path, "access.yml", MEDIA_ACCESS)
    clients = _write(tmp_path, "clients.yml", MEDIA_CLIENTS)
    once = merge_extras.merge(CORE, str(access), str(clients))
    twice = merge_extras.merge(once, str(access), str(clients))
    assert twice == once


def test_core_with_access_but_no_client_adds_only_the_client(tmp_path: Path) -> None:
    core = merge_extras.merge(CORE, str(_write(tmp_path, "a.yml", MEDIA_ACCESS)),
                              str(_write(tmp_path, "empty.yml", "clients:\n")))
    out = merge_extras.merge(core, str(_write(tmp_path, "a.yml", MEDIA_ACCESS)),
                             str(_write(tmp_path, "c.yml", MEDIA_CLIENTS)))
    assert out.count("books.") == 1
    assert out.count("client_id: photos") == 1


def test_missing_wildcard_fails_closed(tmp_path: Path) -> None:
    access = _write(tmp_path, "access.yml", ACCESS)
    clients = _write(tmp_path, "clients.yml", CLIENTS)
    core = "access_control:\n  rules:\n    - domain:\n        - 'radicale.{{ env \"VPN_DOMAIN\" }}'\n"
    with pytest.raises(merge_extras.MergeError, match="curinga"):
        merge_extras.merge(core, str(access), str(clients))


def test_missing_clients_key_fails_closed(tmp_path: Path) -> None:
    access = _write(tmp_path, "access.yml", ACCESS)
    clients = _write(tmp_path, "clients.yml", CLIENTS)
    core = CORE.split("identity_providers:")[0]
    with pytest.raises(merge_extras.MergeError, match="clients"):
        merge_extras.merge(core, str(access), str(clients))


def test_real_core_merges_and_is_idempotent(tmp_path: Path) -> None:
    core_path = REPO / "files" / "vps" / "host" / "authelia" / "configuration.yml"
    if not core_path.is_file():
        pytest.skip("núcleo público ausente")
    access = _write(tmp_path, "access.yml", MEDIA_ACCESS)
    clients = _write(tmp_path, "clients.yml", MEDIA_CLIENTS)
    core = core_path.read_text(encoding="utf-8")
    once = merge_extras.merge(core, str(access), str(clients))
    twice = merge_extras.merge(once, str(access), str(clients))
    assert twice == once
    assert once.count("client_id: photos") >= 1
    assert "books." in once and "streaming." in once
