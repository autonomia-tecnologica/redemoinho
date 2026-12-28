"""Testes de bin/iommu-groups.sh com um sysfs e um lspci falsos.

O script lê só o sysfs que recebe como argumento, então o teste monta os grupos num
diretório temporário e põe um `lspci` de stub na frente do PATH. Nada toca o kernel.

Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/desktop (venv de scratch; pytest não vem no sistema).
"""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

DESKTOP_PC = ROOT / "ansible" / "files" / "trusted-device"
SCRIPT = DESKTOP_PC / "bin" / "iommu-groups.sh"
VL805_BDF = "0000:06:00.0"
VL805_LINE = (
    "06:00.0 USB controller [0c03]: VIA Technologies, Inc. VL805/806 xHCI USB 3.0 "
    "Controller [1106:3483] (rev 01)"
)


def _stub(bindir: Path, name: str, body: str) -> None:
    path = bindir / name
    path.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _lspci_stub(bindir: Path, mapping: dict[str, str] | None = None) -> None:
    mapping = mapping or {}
    body = ['case "$*" in']
    for bdf, line in mapping.items():
        body.append(f'  *{bdf}*) echo "{line}" ;;')
    body.append('  *) echo "lspci $*" ;;')
    body.append("esac\n")
    _stub(bindir, "lspci", "\n".join(body))


def _fake_sysfs(tmp_path: Path, groups: dict[str, list[str]]) -> Path:
    sysfs = tmp_path / "sys"
    for group, bdfs in groups.items():
        for bdf in bdfs:
            (sysfs / "kernel" / "iommu_groups" / group / "devices" / bdf).mkdir(parents=True)
    return sysfs


def _run(sysfs: Path, bindir: Path, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PATH"] = f"{bindir}{os.pathsep}{os.environ['PATH']}"
    env.update(env_extra or {})
    return subprocess.run(
        ["bash", str(SCRIPT), str(sysfs)],
        env=env, capture_output=True, text=True, check=False,
    )


def test_lists_groups_in_numeric_order_with_devices(tmp_path):
    sysfs = _fake_sysfs(tmp_path, {
        "1": ["0000:00:02.0"],
        "0": ["0000:00:01.0"],
    })
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _stub(bindir, "lspci", 'echo "lspci $*"\n')

    proc = _run(sysfs, bindir)

    assert proc.returncode == 0, proc.stderr
    lines = proc.stdout.splitlines()
    assert "IOMMU Group 0:" in lines
    assert "IOMMU Group 1:" in lines
    assert lines.index("IOMMU Group 0:") < lines.index("IOMMU Group 1:")
    assert "\tlspci -nns 0000:00:01.0" in lines
    assert "\tlspci -nns 0000:00:02.0" in lines


def test_missing_groups_fails_with_message(tmp_path):
    sysfs = tmp_path / "sys"
    sysfs.mkdir()
    bindir = tmp_path / "bin"
    bindir.mkdir()

    proc = _run(sysfs, bindir)

    assert proc.returncode == 1
    assert proc.stdout == ""
    assert "sem grupos IOMMU" in proc.stderr


def test_empty_groups_dir_fails_with_message(tmp_path):
    sysfs = tmp_path / "sys"
    (sysfs / "kernel" / "iommu_groups").mkdir(parents=True)
    bindir = tmp_path / "bin"
    bindir.mkdir()

    proc = _run(sysfs, bindir)

    assert proc.returncode == 1
    assert proc.stdout == ""
    assert "sem grupos IOMMU" in proc.stderr


def test_reports_isolated_vl805(tmp_path):
    sysfs = _fake_sysfs(tmp_path, {"20": [VL805_BDF]})
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _lspci_stub(bindir, {VL805_BDF: VL805_LINE})

    proc = _run(sysfs, bindir)

    assert proc.returncode == 0, proc.stderr
    assert "VL805 (1106:3483) isolada no grupo 20" in proc.stdout.splitlines()
    assert proc.stderr == ""


def test_warns_when_vl805_is_not_alone(tmp_path):
    sysfs = _fake_sysfs(tmp_path, {"15": [VL805_BDF, "0000:02:00.0"]})
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _lspci_stub(bindir, {VL805_BDF: VL805_LINE})

    proc = _run(sysfs, bindir)

    assert proc.returncode == 1
    assert "VL805 (1106:3483) no grupo 15 com 2 dispositivos" in proc.stderr
    assert "sem isolamento" in proc.stderr
    assert "AVISO" not in proc.stdout


def test_warns_when_vl805_is_missing(tmp_path):
    sysfs = _fake_sysfs(tmp_path, {"1": ["0000:00:01.0"]})
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _lspci_stub(bindir)

    proc = _run(sysfs, bindir)

    assert proc.returncode == 0, proc.stderr
    assert "AVISO: VL805 (1106:3483) não encontrada" in proc.stderr


def test_vl805_id_can_be_overridden(tmp_path):
    sysfs = _fake_sysfs(tmp_path, {"7": ["0000:01:00.0"]})
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _lspci_stub(bindir, {"0000:01:00.0": "01:00.0 USB controller [0c03]: Outra [abcd:1234]"})

    proc = _run(sysfs, bindir, {"VL805_ID": "abcd:1234"})

    assert proc.returncode == 0, proc.stderr
    assert "VL805 (abcd:1234) isolada no grupo 7" in proc.stdout
