"""Firewall da VPS: ruleset, reversor do prepare e ordem do deploy.

- Estático: sem `?*` (não casa interface), sem meter `ct count`, `ssh.nft` incluído dentro da
  chain, nftables só habilitado no boot em confirm-firewall (não no prepare), o prepare arma o
  reversor antes de carregar, o deploy só confirma depois de um ssh novo.
- Laboratório (só se houver unshare/nft/ip/nsenter e userns): carrega o ruleset de verdade num
  netns de usuário e confere o que cada cliente alcança nos dois estados e depois do reversor.
Rodar: pytest ansible/scripts/vps/tests
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

VPS = Path(__file__).resolve().parents[3] / "files" / "vps"
NFT = VPS / "host" / "nftables" / "infra.nft"
BOOT = VPS / "cloud-init" / "bootstrap.sh"
DEPLOY = Path(__file__).resolve().parents[1] / "deploy.sh"
LAB = Path(__file__).resolve().parent / "nft_lab.py"


def _func(text: str, name: str) -> str:
    m = re.search(rf"^{name}\(\) \{{\n(.*?)^\}}\n", text, re.S | re.M)
    assert m, f"função {name} não encontrada"
    return m.group(1)


def test_scripts_parse_with_bash_n():
    for path in (BOOT, DEPLOY):
        subprocess.run(["bash", "-n", str(path)], check=True)


def test_nft_has_no_question_mark_wildcard_and_no_ct_count_meter():
    text = NFT.read_text(encoding="utf-8")
    assert '"?*"' not in text
    assert "ct count" not in text


def test_nft_includes_ssh_rule_inside_input_chain():
    text = NFT.read_text(encoding="utf-8")
    chain = text.split("chain input {", 1)[1].split("chain forward", 1)[0]
    assert 'include "/etc/infra/nftables/ssh.nft"' in chain
    assert "define ssh_iface" not in text


def test_prepare_arms_revert_before_loading_and_does_not_enable_at_boot():
    prepare = _func(BOOT.read_text(encoding="utf-8"), "prepare")
    arm = prepare.index("nft_arm_revert")
    load = prepare.index("nft -f /etc/nftables.conf")
    assert arm < load, "o reversor tem de ser armado antes do nft -f"
    assert "systemctl enable nftables" not in prepare


def test_prepare_loads_firewall_last_to_shorten_revert_window():
    prepare = _func(BOOT.read_text(encoding="utf-8"), "prepare")
    assert prepare.index("nft -f /etc/nftables.conf") > prepare.index("infra-sync.timer")


def test_confirm_cancels_revert_and_enables_boot():
    confirm = _func(BOOT.read_text(encoding="utf-8"), "confirm_firewall")
    assert "nft_stop_revert" in confirm
    assert "systemctl enable nftables" in confirm


def test_lock_ssh_writes_tailnet_rule_not_define():
    text = BOOT.read_text(encoding="utf-8")
    lock = _func(text, "lock_ssh")
    assert 'iifname "tailscale0" tcp dport 22 accept' in lock
    assert "define " not in lock


def test_deploy_confirms_only_after_fresh_ssh_and_before_secrets():
    text = DEPLOY.read_text(encoding="utf-8")
    body = text.split('  deploy)', 1)[1].split('  join)', 1)[0]
    prep = body.index("bootstrap.sh prepare")
    fresh = body.index("ConnectTimeout")
    confirm = body.index("bootstrap.sh confirm-firewall")
    secrets = body.index("put_secrets")
    assert prep < fresh < confirm < secrets


def test_bootstrap_dispatches_confirm_firewall():
    text = BOOT.read_text(encoding="utf-8")
    assert "confirm-firewall) confirm_firewall ;;" in text


def _userns_lab_available() -> bool:
    if not all(shutil.which(t) for t in ("unshare", "nft", "ip", "nsenter")):
        return False
    r = subprocess.run(["unshare", "-rn", "true"], capture_output=True)
    return r.returncode == 0


needs_lab = pytest.mark.skipif(not _userns_lab_available(),
                               reason="precisa de unshare -rn, nft, ip e nsenter")


def _stage(tmp_path: Path, state: str) -> Path:
    """Copia o ruleset real para tmp, com o include apontando para um ssh.nft do estado."""
    d = tmp_path / state
    d.mkdir()
    rule = {"pre": "tcp dport 22 accept",
            "post": 'iifname "tailscale0" tcp dport 22 accept'}[state]
    (d / "ssh.nft").write_text(rule + "\n", encoding="utf-8")
    body = NFT.read_text(encoding="utf-8").replace("/etc/infra/nftables/", f"{d}/")
    out = d / "infra.nft"
    out.write_text(body, encoding="utf-8")
    subprocess.run(["unshare", "-rn", "nft", "-c", "-f", str(out)], check=True,
                   capture_output=True)
    return out


def _lab(ruleset: Path, revert: bool = False) -> dict:
    cmd = ["unshare", "-rn", sys.executable, "-I", str(LAB), str(ruleset)]
    if revert:
        cmd.append("--revert")
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


@needs_lab
def test_lab_pre_lock_opens_ssh_on_any_interface(tmp_path):
    res = _lab(_stage(tmp_path, "pre"))
    assert res["public"]["22"] == "open"
    assert res["public"]["80"] == "open"
    assert res["public"]["443"] == "open"
    assert res["tailnet"]["22"] == "open"


@needs_lab
def test_lab_post_lock_closes_public_ssh_keeps_tailnet(tmp_path):
    res = _lab(_stage(tmp_path, "post"))
    assert res["public"]["22"] == "dropped"
    assert res["public"]["80"] == "open"
    assert res["tailnet"]["22"] == "open"


@needs_lab
def test_lab_revert_reopens_everything(tmp_path):
    res = _lab(_stage(tmp_path, "pre"), revert=True)
    assert res["public"] == {"22": "open", "80": "open", "443": "open"}
