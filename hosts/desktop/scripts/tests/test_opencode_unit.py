"""Testes da unit do servidor do OpenCode (hosts/desktop/systemd/opencode.service, ).

Só leitura do arquivo: a unit sobe o servidor no login quando ele não estiver de pé. Nada aqui
reinicia nem derruba o servidor que a sessão atual está usando.

Rodar: pytest hosts/desktop/scripts/tests (venv de scratch; pytest não vem no sistema).
"""

from __future__ import annotations

from pathlib import Path

DESKTOP_PC = Path(__file__).resolve().parents[2]
UNIT = DESKTOP_PC / "systemd" / "opencode.service"
README = DESKTOP_PC.parents[1] / "docs" / "hosts" / "desktop" / "README.md"


def _lines() -> list[str]:
    return UNIT.read_text(encoding="utf-8").splitlines()


def _directives(name: str) -> list[str]:
    prefix = f"{name}="
    return [l.strip() for l in _lines() if l.strip().startswith(prefix)]


def test_unit_exists_and_is_readable():
    assert UNIT.is_file()
    assert UNIT.read_text(encoding="utf-8").strip()


def test_unit_has_the_three_sections():
    text = UNIT.read_text(encoding="utf-8")
    assert "[Unit]" in text
    assert "[Service]" in text
    assert "[Install]" in text


def test_unit_is_oneshot_that_stays_up():
    assert _directives("Type") == ["Type=oneshot"]
    assert _directives("RemainAfterExit") == ["RemainAfterExit=yes"]
    assert _directives("WantedBy") == ["WantedBy=default.target"]


def test_unit_starts_the_opencode_server_from_home():
    assert _directives("ExecStart") == ["ExecStart=%h/.opencode/bin/opencode service start"]


def test_unit_guards_with_status_so_it_never_restarts_a_live_server():
    condition = _directives("ExecCondition")
    assert len(condition) == 1
    assert "opencode service status" in condition[0]


def test_unit_never_restarts_stops_or_kills():
    """ExecStart/ExecCondition não derrubam o que já roda: nada de restart, stop nem kill."""
    for directive in _directives("ExecStart") + _directives("ExecCondition"):
        for forbidden in ("restart", "stop", "kill"):
            assert forbidden not in directive, (forbidden, directive)


def test_unit_has_no_secret_value():
    """A senha continua no service.json do OpenCode; a unit não carrega segredo nenhum."""
    text = UNIT.read_text(encoding="utf-8")
    for forbidden in ("password", "OPENCODE_AUTHZ", "Basic ", "token"):
        assert forbidden not in text, forbidden


def test_unit_uses_home_specifier_only():
    """A home aparece só como %h; nada de /home/ fixo no arquivo."""
    assert "/home/" not in UNIT.read_text(encoding="utf-8")


def test_readme_cites_the_unit():
    assert "systemd/opencode.service" in README.read_text(encoding="utf-8")
