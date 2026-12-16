"""Redemoinho onboarding: the documented path must name every stage.

The app cannot reach the API without enrollment, and enrollment depends on
desktop approval. This test locks the runbook that separates DNS, port, TLS and
approval failures, so the docs do not describe `sign` as certificate delivery
again and keep the single `approve` command.
"""

from __future__ import annotations

from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parents[3]
DOC = ROOT / "docs/apps/redemoinho-enrollment.md"
APPS = ROOT / "docs/apps/apps.md"
ENROLL = ROOT / "docs/apps/redemoinho-pki.md"
API = ROOT / "docs/ansible/vps/host/api.md"


def test_onboarding_lists_the_stages_and_the_checks():
    text = DOC.read_text(encoding="utf-8")
    for token in (
        "POST /api/enroll",
        "GET /api/enroll/<nonce>",
        "/approve",
        "getent hosts api.",
        "nc -vz api.",
        "8710",
        "admin.py approve",
    ):
        assert token in text, token


def test_apps_index_links_the_onboarding():
    assert "redemoinho-enrollment.md" in APPS.read_text(encoding="utf-8")


def test_sign_is_not_described_as_delivery():
    text = ENROLL.read_text(encoding="utf-8")
    assert "não entrega o certificado ao aparelho" in text
    assert "admin.py approve" in text
    assert "redemoinho-enrollment.md" in text


def test_api_doc_keeps_the_approval_command():
    text = API.read_text(encoding="utf-8")
    assert "/api/enroll/<nonce>/approve" in text
    assert "admin.pem" in text
    assert "redemoinho-enrollment.md" in text
