"""Declaração do serviço do painel: compose, Dockerfile e README.

O deploy é do Fulano; esta suíte só confere que o que vai para a VPS bate com o
`vps.yaml`, que a CA entra somente leitura e que nada abre porta sem TLS.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

PAINEL = Path(__file__).resolve().parent
VPS = PAINEL.parents[1]
VPS = yaml.safe_load((VPS / "vps.yaml").read_text(encoding="utf-8"))


def _compose() -> dict:
    return yaml.safe_load((PAINEL / "compose.yaml").read_text(encoding="utf-8"))


def _service() -> dict:
    return _compose()["services"]["painel"]


def test_compose_bind_and_port_match_vps_yaml():
    service = _service()
    assert service["environment"]["PAINEL_BIND"].startswith("${VPS_TAILNET_IP")
    assert service["environment"]["PAINEL_PORT"] == str(VPS["painel"]["port"])
    assert int(service["environment"]["PAINEL_PORT"]) == VPS["painel"]["port"]
    assert service["network_mode"] == "host"
    assert "ports" not in service


def test_ca_and_revocation_are_mounted_read_only_and_data_is_writable():
    volumes = _service()["volumes"]
    assert "${SECRETS_ROOT:-/etc/infra/secrets}/painel:/certs:ro" in volumes
    assert "${VPN_ROOT:-/srv/vpn}/painel:/data" in volumes


def test_tokens_come_from_env_file_outside_the_repo():
    service = _service()
    assert service["env_file"] == "${SECRETS_ROOT:-/etc/infra/secrets}/painel/upstream.env"
    text = (PAINEL / "compose.yaml").read_text(encoding="utf-8")
    assert "TK_" not in text and "token=" not in text.lower()


def test_container_is_not_root_and_has_no_extra_privilege():
    service = _service()
    assert service["cap_drop"] == ["ALL"]
    assert service["security_opt"] == ["no-new-privileges:true"]
    assert service["read_only"] is True
    assert service["mem_limit"]
    dockerfile = (PAINEL / "Dockerfile").read_text(encoding="utf-8")
    assert "USER panel" in dockerfile
    assert "--gid 10002" in dockerfile and "--uid 10002" in dockerfile


def test_image_tag_is_exact_and_no_python_dependency_is_installed():
    service = _service()
    assert service["image"] == "infra/painel:0.1.0"
    dockerfile = (PAINEL / "Dockerfile").read_text(encoding="utf-8")
    assert "pip install" not in dockerfile
    # -I tiraria a pasta do script do sys.path e quebraria os imports irmãos.
    assert '"-B", "/opt/panel/panel.py"' in dockerfile
    assert '"-I"' not in dockerfile
    for module in ("panel.py", "csr.py", "limit.py", "store.py", "upstream.py"):
        assert module in dockerfile


def test_sources_stay_under_the_source_file_limit():
    for path in sorted(PAINEL.glob("*.py")):
        assert len(path.read_text(encoding="utf-8").splitlines()) <= 600, path.name


def test_readme_documents_contract_and_deploy():
    text = (PAINEL.parents[3] / "docs/ansible/files/vps/host/panel.md").read_text(encoding="utf-8")
    for route in (
        "GET /api/status",
        "GET /api/alerts",
        "POST /api/enroll",
        "GET /api/enroll/<nonce>",
        "POST /api/enroll/<nonce>/approve",
    ):
        assert route in text, route
    assert "docker compose -f /srv/infra/host/panel/compose.yaml up -d --build" in text
    assert "panel_enroll.py sign" in text
    assert "revoked.txt" in text
    assert "\u2014" not in text and "–" not in text


def test_openapi_style_status_and_alert_fields_match_readme():
    text = (PAINEL.parents[3] / "docs/ansible/files/vps/host/panel.md").read_text(encoding="utf-8")
    for field in ('"nas"', '"services"', '"updated_at"', '"title"', '"message"', '"level"', '"at"'):
        assert field in text, field
    assert not re.search(r"\bopenapi\b", text, re.I)
