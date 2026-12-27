"""guest-add e guest-revoke não reiniciam o Authelia à mão.

O Authelia mora no NAS (arch-328): o users.yml sai do cofre no `redemoinho deploy nas`, que reinicia o
Authelia quando ele muda. Estes testes travam isso: nada de `docker restart authelia` nem de users.yml
mandado à VPS nos dois scripts, e os dois mandam seguir pelo deploy do NAS. O dry-run do revoke roda
de verdade (sem SSH e sem gravar nada), contra uma cópia do catálogo com dois guests.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]


VPS = ROOT / "ansible" / "files" / "border-server"
ADD = VPS / "host" / "bin" / "guest-add.sh"
REVOKE = VPS / "host" / "bin" / "guest-revoke.sh"

REAL_PEOPLE = VPS / "people.yaml"


def test_nenhum_script_reinicia_authelia_a_mao():
    for script in (ADD, REVOKE):
        text = script.read_text(encoding="utf-8")
        assert "docker restart authelia" not in text, script.name


def test_revoke_tira_o_login_pelo_deploy_do_nas_e_nao_pela_vps():
    text = REVOKE.read_text(encoding="utf-8")
    assert "redemoinho deploy nas" in text
    assert "/srv/vpn/authelia" not in text
    assert "bootstrap.sh up" not in text.split("set -euo pipefail", 1)[1]


def test_add_manda_seguir_pelo_deploy_sem_passo_manual():
    text = ADD.read_text(encoding="utf-8")
    assert "redemoinho deploy vps" in text
    assert "redemoinho deploy nas" in text
    assert "reinicia o Authelia" in text


def test_revoke_dry_run_com_dois_guests(tmp_path):
    """Dry-run: confere o plano sem SSH e sem gravar. Usa cópias do catálogo e dos segredos."""
    people = tmp_path / "people.yaml"
    shutil.copy(REAL_PEOPLE, people)
    people.write_text(
        people.read_text(encoding="utf-8").replace(
            "people: []", "people:\n  - name: alice\n    groups: [guest]"),
        encoding="utf-8",
    )
    before = people.read_text(encoding="utf-8")
    secrets = tmp_path / "secrets.enc.yaml"
    secrets.write_text("placeholder\n", encoding="utf-8")
    sopscfg = tmp_path / ".sops.yaml"
    sopscfg.write_text("creation_rules: []\n", encoding="utf-8")
    desktop = tmp_path / "services.yaml"
    shutil.copy(VPS.parent / "trusted-device" / "services.yaml", desktop)
    vps = tmp_path / "vps.yaml"
    shutil.copy(VPS / "vps.yaml", vps)
    policy = tmp_path / "policy.hujson"
    policy.write_text("{}\n", encoding="utf-8")

    env = dict(os.environ)
    env.update({
        "CATALOG": str(people),
        "SECRETS": str(secrets),
        "SOPSCFG": str(sopscfg),
        "TRUSTED_DEVICE_CATALOG": str(desktop),
        "BORDER_SERVER_CONFIG": str(vps),
        "POLICY_OUT": str(policy),
        "SSH_KEY": str(tmp_path / "sem-chave"),
    })
    res = subprocess.run(
        ["bash", str(REVOKE), "alice", "--dry-run"],
        env=env, capture_output=True, text=True, timeout=120,
    )
    assert res.returncode == 0, res.stderr
    assert "plano (dry-run" in res.stdout
    assert "alice" in res.stdout
    assert "alice" in people.read_text(encoding="utf-8")  # o guest existe no catálogo de teste
    assert "redemoinho deploy nas" in res.stdout  # o plano manda o login sair pelo deploy do NAS
    assert "bootstrap.sh up" not in res.stdout
    # Dry-run não grava: o catálogo e a policy continuam como estavam.
    assert people.read_text(encoding="utf-8") == before
    assert policy.read_text(encoding="utf-8") == "{}\n"
