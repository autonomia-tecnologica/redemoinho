"""Teste do `ensure_docker_chains` no bootstrap da VPS.

O firewall pode deixar o Docker sem a cadeia DOCKER-FORWARD; o `up` reinicia o daemon
uma vez e segue. Sem Docker/NAS/root: iptables, systemctl e docker são falsos no PATH.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

BOOTSTRAP = ROOT / "ansible" / "files" / "border-server" / "cloud-init" / "bootstrap.sh"


def _run(tmp_path: Path) -> subprocess.CompletedProcess:
    bindir = tmp_path / "bin"
    bindir.mkdir()
    marker = tmp_path / "chain"
    log = tmp_path / "log"
    (bindir / "iptables").write_text(
        "#!/usr/bin/env bash\n"
        'if [[ "$*" == *"-S DOCKER-FORWARD"* ]]; then\n'
        '  [[ -f "$CHAIN_MARKER" ]] && exit 0\n'
        '  exit 1\n'
        "fi\n"
        "exit 0\n",
        encoding="utf-8",
    )
    (bindir / "iptables-nft").write_text(
        "#!/usr/bin/env bash\n"
        'if [[ "$*" == *"-S DOCKER-FORWARD"* ]]; then\n'
        '  [[ -f "$CHAIN_MARKER" ]] && exit 0\n'
        '  exit 1\n'
        "fi\n"
        "exit 0\n",
        encoding="utf-8",
    )
    (bindir / "systemctl").write_text(
        "#!/usr/bin/env bash\n"
        f'echo "$*" >> "{log}"\n'
        '[[ "$*" == "restart docker" ]] && touch "$CHAIN_MARKER"\n'
        "exit 0\n",
        encoding="utf-8",
    )
    (bindir / "docker").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    for name in ("iptables", "iptables-nft", "systemctl", "docker"):
        (bindir / name).chmod(0o755)
    env = dict(os.environ)
    env.update(PATH=f"{bindir}{os.pathsep}{env['PATH']}", BOOTSTRAP_SOURCE_ONLY="1",
               CHAIN_MARKER=str(marker))
    return subprocess.run(
        ["bash", "-c", f'source "{BOOTSTRAP}"; ensure_docker_chains'],
        env=env, capture_output=True, text=True, check=False,
    )


def test_restarts_docker_when_chain_is_missing(tmp_path: Path) -> None:
    proc = _run(tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "restart docker" in (tmp_path / "log").read_text(encoding="utf-8")
    assert (tmp_path / "chain").is_file()


def test_does_not_restart_when_chain_exists(tmp_path: Path) -> None:
    (tmp_path / "chain").write_text("", encoding="utf-8")
    proc = _run(tmp_path)
    assert proc.returncode == 0, proc.stderr
    log = tmp_path / "log"
    assert not log.exists() or log.read_text(encoding="utf-8") == ""
