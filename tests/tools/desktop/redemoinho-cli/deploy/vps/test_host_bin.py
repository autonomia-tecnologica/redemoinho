"""Testes de host/bin: headscale-oidc.sh, a guarda que religa o OIDC do Headscale (arch-328).

O Headscale sobe sem o OIDC quando o Authelia do NAS ainda não responde (boot da VPS); a guarda o
reinicia uma vez quando o emissor volta. `curl` e `docker` falsos (CURL, DOCKER) registram as chamadas
e devolvem o código HTTP escolhido pelo teste. Sem VPS, sem rede.
Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/vps
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
SCRIPT = ROOT / "ansible" / "files" / "border-server" / "host" / "bin" / "headscale-oidc.sh"


def _fakes(tmp_path: Path, callback: str, discovery: str) -> dict:
    log = tmp_path / "calls.log"
    curl = tmp_path / "curl"
    curl.write_text(
        "#!/usr/bin/env bash\n"
        f'printf "curl %s\\n" "$*" >> "{log}"\n'
        'case "$*" in\n'
        f'  *oidc/callback*) printf "{callback}" ;;\n'
        f'  *openid-configuration*) printf "{discovery}" ;;\n'
        "esac\n",
        encoding="utf-8",
    )
    docker = tmp_path / "docker"
    docker.write_text(f'#!/usr/bin/env bash\nprintf "docker %s\\n" "$*" >> "{log}"\n', encoding="utf-8")
    curl.chmod(0o755)
    docker.chmod(0o755)
    return {"CURL": str(curl), "DOCKER": str(docker), "log": log}


def _run(tmp_path: Path, callback: str, discovery: str, *args: str, domain: str = "example.test"):
    fakes = _fakes(tmp_path, callback, discovery)
    env = {"PATH": "/usr/bin:/bin", "CURL": fakes["CURL"], "DOCKER": fakes["DOCKER"], "VPN_DOMAIN": domain}
    res = subprocess.run(["bash", str(SCRIPT), *args], env=env, capture_output=True, text=True, check=False)
    calls = fakes["log"].read_text(encoding="utf-8").splitlines() if fakes["log"].exists() else []
    return res, calls


def test_restarts_once_when_oidc_is_off_and_the_issuer_answers(tmp_path):
    res, calls = _run(tmp_path, "404", "200")
    assert res.returncode == 0, res.stderr
    assert "docker restart headscale" in calls
    discovery = next(c for c in calls if "openid-configuration" in c)
    # O discovery passa pelo Caddy local (o mesmo caminho do Headscale), não pela internet.
    assert "--resolve auth.example.test:443:127.0.0.1" in discovery


def test_does_nothing_while_oidc_is_active(tmp_path):
    res, calls = _run(tmp_path, "400", "200")
    assert res.returncode == 0, res.stderr
    assert not any(c.startswith("docker") for c in calls)
    assert not any("openid-configuration" in c for c in calls)


def test_waits_while_the_nas_issuer_is_down(tmp_path):
    res, calls = _run(tmp_path, "404", "502")
    assert res.returncode == 0, res.stderr
    assert not any(c.startswith("docker") for c in calls)
    assert "próxima rodada" in res.stdout


def test_does_nothing_when_headscale_is_down(tmp_path):
    res, calls = _run(tmp_path, "000", "200")
    assert res.returncode == 0, res.stderr
    assert not any(c.startswith("docker") for c in calls)


def test_dry_run_never_restarts(tmp_path):
    res, calls = _run(tmp_path, "404", "200", "--dry-run")
    assert res.returncode == 0, res.stderr
    assert not any(c.startswith("docker") for c in calls)
    assert "reiniciaria" in res.stdout


def test_refuses_a_missing_or_odd_domain(tmp_path):
    for domain in ("", "a b", "x;rm"):
        res, calls = _run(tmp_path, "404", "200", domain=domain)
        assert res.returncode == 1, domain
        assert calls == []


def test_headscale_starts_without_the_issuer():
    """Sem isso o boot da VPS trava: o emissor (NAS) é alcançado pela tailnet que o Headscale coordena."""
    config = (ROOT / "ansible" / "files" / "border-server" / "host" / "headscale" / "config.yaml").read_text(encoding="utf-8")
    assert "only_start_if_oidc_is_available: false" in config
