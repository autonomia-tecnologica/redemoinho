"""Fixture comum do render da VPS: os nomes reais são valor da instância, nunca do repo.

O deploy passa `BORDER_SERVER_ADMIN_USERS`/`BORDER_SERVER_GUEST_USERS` do `instance/redemoinho.yaml` ao render por
ambiente (`VPN_ADMIN_USERS_JSON`/`VPN_GUEST_USERS_JSON`). Aqui os testes fazem o mesmo com nomes
de exemplo, para o `people.yaml` público poder ficar sem nome.
"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def house_users(monkeypatch):
    monkeypatch.setenv("VPN_ADMIN_USERS_JSON", '["fulano"]')
    monkeypatch.setenv("VPN_GUEST_USERS_JSON", '["joao"]')
