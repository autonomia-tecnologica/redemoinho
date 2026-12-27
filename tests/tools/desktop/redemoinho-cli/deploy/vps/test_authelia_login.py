"""Login do Authelia (no NAS, arch-328), sem máquina real.

- Troca de senha pelo portal desligada: authentication_backend.password_reset.disable: true
  (Authelia 4.39.28, config.template.yml). Chave no nível errado o Authelia não sobe.
- Login só com passkey desligado: webauthn.enable_passkey_login: false (padrão do Authelia é false;
  aqui fica explícito). O bloco webauthn continua: a passkey segue como 2º fator.
O arquivo tem template ({{ ... }}), então não é lido com yaml: confere-se por linha dentro do bloco.
Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/vps
"""

from __future__ import annotations

import re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]
REPO = ROOT

CONF = REPO / "services" / "local-server" / "authelia" / "configuration.yml"


def _block(text: str, top: str) -> list[str]:
    """Linhas do bloco de primeiro nível `top:` (até o próximo nível 0)."""
    lines = text.splitlines()
    out: list[str] = []
    inside = False
    for line in lines:
        if re.match(rf"^{re.escape(top)}:", line):
            inside = True
            continue
        if inside and line and not line.startswith((" ", "\t", "#")):
            break
        if inside:
            out.append(line)
    assert inside, f"bloco {top}: ausente"
    return out


def _sub(lines: list[str], name: str) -> list[str]:
    """Linhas do sub-bloco `name:` (indentação 2), até a próxima chave de mesmo nível."""
    out: list[str] = []
    inside = False
    for line in lines:
        if re.match(rf"^  {re.escape(name)}:", line):
            inside = True
            continue
        if inside and re.match(r"^  \S", line):
            break
        if inside:
            out.append(line)
    assert inside, f"sub-bloco {name}: ausente"
    return out


def test_troca_de_senha_pelo_portal_desligada() -> None:
    backend = _block(CONF.read_text(encoding="utf-8"), "authentication_backend")
    reset = _sub(backend, "password_reset")
    assert any(re.match(r"^    disable: true\s*(#.*)?$", l) for l in reset), reset


def test_login_so_com_passkey_desligado() -> None:
    webauthn = _block(CONF.read_text(encoding="utf-8"), "webauthn")
    assert any(re.match(r"^  enable_passkey_login: false\s*(#.*)?$", l) for l in webauthn), webauthn
    assert not any(re.match(r"^  enable_passkey_login: true", l) for l in webauthn)
