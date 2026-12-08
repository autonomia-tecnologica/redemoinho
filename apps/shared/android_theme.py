"""Artefato Android gerado para os builds dos APKs da suíte.

O dono é `apps/brand-generator/theme/make_theme.py`: ele escreve `brand/dist/android/` com `Luna.java` e
`values/colors.xml` (só o tema escuro). Aqui só se localiza esse artefato e se copia para o
diretório temporário do build; se ele ainda não existe, o gerador roda uma vez.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

APPS = Path(__file__).resolve().parent.parent
ROOT = APPS.parent
BRAND = ROOT / "brand"
ARTIFACT = BRAND / "dist" / "android"
PACKAGE = ("stream", "redemoinho", "luna")
FILES = ("Luna.java", "values/colors.xml")


def ensure() -> Path:
    """Confere o artefato; se faltar, chama o dono (`apps/brand-generator/theme/make_theme.py`)."""
    missing = [name for name in FILES if not (ARTIFACT / name).is_file()]
    if missing:
        subprocess.run([sys.executable, str(BRAND / "theme" / "make_theme.py")], check=True)
        missing = [name for name in FILES if not (ARTIFACT / name).is_file()]
    if missing:
        sys.exit("tema Android ausente: rode `python3 apps/brand-generator/theme/make_theme.py` (falta "
                 + ", ".join(missing) + ")")
    return ARTIFACT


def copy(res: Path, src: Path) -> None:
    """Copia as cores escuras para `res/` e `Luna.java` para `stream.redemoinho.luna`."""
    artifact = ensure()
    target = res / "values"
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(artifact / "values" / "colors.xml", target / "colors.xml")
    target = src.joinpath(*PACKAGE)
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(artifact / "Luna.java", target / "Luna.java")
