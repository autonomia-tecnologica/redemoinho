"""Testes do build.py: geração, --check e falha de divergência."""

from __future__ import annotations

from pathlib import Path

import os

import pytest

import build
from conftest import write_inputs

REPO = Path(__file__).resolve().parents[4]
VERSIONED = REPO / "services" / "local-server" / "netmap" / "app" / "index.html"


def args(out: Path, tmp_path: Path) -> list[str]:
    catalog, people, vps = write_inputs(tmp_path)
    return ["--out", str(out), "--catalog", str(catalog), "--people", str(people), "--vps", str(vps)]


def test_generates_index_html(tmp_path):
    out = tmp_path / "out"
    assert build.main(args(out, tmp_path / "in")) == 0
    text = (out / "index.html").read_text(encoding="utf-8")
    assert text.startswith("<!doctype html>")
    assert "Mapa da rede" in text


def test_check_passes_after_generation(tmp_path, capsys):
    out = tmp_path / "out"
    base = args(out, tmp_path / "in")
    assert build.main(base) == 0
    capsys.readouterr()
    assert build.main(["--check", *base]) == 0
    assert "mapa em dia" in capsys.readouterr().out


def test_check_fails_when_file_is_stale(tmp_path, capsys):
    out = tmp_path / "out"
    base = args(out, tmp_path / "in")
    assert build.main(base) == 0
    target = out / "index.html"
    target.write_text(target.read_text(encoding="utf-8") + "\n<!-- antigo -->\n", encoding="utf-8")
    capsys.readouterr()
    assert build.main(["--check", *base]) == 1
    captured = capsys.readouterr()
    assert "mapa divergente" in captured.err
    assert "antigo" in captured.err


def test_check_fails_when_file_is_missing(tmp_path, capsys):
    assert build.main(["--check", *args(tmp_path / "out", tmp_path / "in")]) == 1
    assert "não existe" in capsys.readouterr().err


def test_invalid_input_exits_2(tmp_path, capsys):
    catalog, people, vps = write_inputs(tmp_path)
    catalog.write_text(catalog.read_text(encoding="utf-8").replace("port: 8096", "port: 49374"), encoding="utf-8")
    code = build.main(
        ["--out", str(tmp_path / "out"), "--catalog", str(catalog), "--people", str(people), "--vps", str(vps)]
    )
    assert code == 2
    assert "mapa inválido" in capsys.readouterr().err


def test_extra_catalog_merges_only_services(tmp_path):
    """`--extra-catalog` acrescenta a lista `services` sem trazer domínio nem nós do extra."""
    out = tmp_path / "out"
    base = args(out, tmp_path / "in")
    extra = tmp_path / "extra.yaml"
    extra.write_text(
        "services:\n"
        "  - name: extraapp\n"
        "    node: nas\n"
        "    host: extraapp\n"
        "    port: 8100\n"
        "    exposure: guest\n",
        encoding="utf-8",
    )
    assert build.main([*base, "--extra-catalog", str(extra)]) == 0
    text = (out / "index.html").read_text(encoding="utf-8")
    assert "extraapp" in text
    assert "example.test" in text


def test_extra_catalog_rejects_domain_or_nodes(tmp_path, capsys):
    base = args(tmp_path / "out", tmp_path / "in")
    extra = tmp_path / "extra.yaml"
    extra.write_text("domain: outro.test\nservices: []\n", encoding="utf-8")
    assert build.main([*base, "--extra-catalog", str(extra)]) == 2
    assert "só pode trazer `services`" in capsys.readouterr().err


def test_extra_catalog_rejects_duplicate_port(tmp_path, capsys):
    base = args(tmp_path / "out", tmp_path / "in")
    extra = tmp_path / "extra.yaml"
    extra.write_text(
        "services:\n  - name: extraapp\n    host: extraapp\n    port: 8096\n    exposure: guest\n",
        encoding="utf-8",
    )
    assert build.main([*base, "--extra-catalog", str(extra)]) == 2
    assert "já usada" in capsys.readouterr().err


@pytest.mark.skipif(
    not (VERSIONED.is_file() and os.environ.get("NETMAP_DATA")),
    reason="app/index.html é gerado no NAS; precisa de NETMAP_DATA",
)
def test_versioned_page_is_up_to_date():
    """O app/index.html do repo tem de refletir os YAMLs atuais (aceite do item 138)."""
    assert VERSIONED.is_file(), "rode python3 services/local-server/netmap/build.py"
    assert build.main(["--check", "--data", os.environ["NETMAP_DATA"], "--out", str(VERSIONED.parent)]) == 0
