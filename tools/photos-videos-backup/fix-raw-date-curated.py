#!/usr/bin/env python3
"""Corrige o relógio errado da Nikon (14/10/2026): +61 dias nos NEF do
raw_curados (não toca nos .dng, já corretos). Renomeia symlink+xmp e
corrige exif:DateTimeOriginal dentro do xmp. Roda em --dry-run primeiro."""
import re
import sys
from datetime import timedelta
from pathlib import Path

SRC = Path("/run/media/desktop/Dados/Images/2026/raw_curados")
DELTA = timedelta(days=61)
NAME_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})(_\d+)?\.nef\.xmp$")
EXIF_RE = re.compile(r'(exif:DateTimeOriginal=")(\d{4}):(\d{2}):(\d{2}) (\d{2}:\d{2}:\d{2}(?:\.\d+)?)(")')

from datetime import datetime

def shift_filename_ts(ts_str: str) -> str:
    dt = datetime.strptime(ts_str, "%Y-%m-%d_%H-%M-%S")
    return (dt + DELTA).strftime("%Y-%m-%d_%H-%M-%S")

def shift_exif(match: re.Match) -> str:
    y, mo, d, hms = match.group(2), match.group(3), match.group(4), match.group(5)
    hms_main = hms.split(".")[0]
    frac = hms.split(".")[1] if "." in hms else None
    dt = datetime.strptime(f"{y}-{mo}-{d} {hms_main}", "%Y-%m-%d %H:%M:%S")
    new_dt = dt + DELTA
    new_hms = new_dt.strftime("%H:%M:%S") + (f".{frac}" if frac else "")
    new_date = new_dt.strftime("%Y:%m:%d")
    return f'{match.group(1)}{new_date} {new_hms}{match.group(6)}'

def main():
    dry = "--apply" not in sys.argv
    xmps = sorted(p for p in SRC.glob("*.nef.xmp"))
    plan = []
    seen_new = {}
    for xmp in xmps:
        m = NAME_RE.match(xmp.name)
        if not m:
            print(f"PULANDO (nome fora do padrão): {xmp.name}")
            continue
        old_ts, suffix = m.group(1), m.group(2) or ""
        new_ts = shift_filename_ts(old_ts)
        new_base = new_ts + suffix
        old_base = old_ts + suffix
        nef = SRC / f"{old_base}.nef"
        if not nef.exists():
            print(f"ERRO: falta o .nef pra {xmp.name}")
            continue
        new_nef = SRC / f"{new_base}.nef"
        new_xmp = SRC / f"{new_base}.nef.xmp"
        if new_base in seen_new:
            print(f"COLISÃO: {old_base} e {seen_new[new_base]} viram ambos {new_base}")
            continue
        seen_new[new_base] = old_base
        plan.append((nef, xmp, new_nef, new_xmp))

    print(f"Total a corrigir: {len(plan)} de {len(xmps)}")
    for nef, xmp, new_nef, new_xmp in plan[:5]:
        print(f"  {nef.name} -> {new_nef.name}")
    print("  ...")

    if dry:
        print("\n[dry-run] nada foi alterado. Rode com --apply pra executar.")
        return

    errors = 0
    for nef, xmp, new_nef, new_xmp in plan:
        if new_nef.exists() or new_xmp.exists():
            print(f"ERRO: destino já existe pra {nef.name}, pulando")
            errors += 1
            continue
        target = nef.readlink()
        xmp_text = xmp.read_text(encoding="utf-8")
        new_text, n = EXIF_RE.subn(shift_exif, xmp_text)
        if n == 0:
            print(f"AVISO: não achei exif:DateTimeOriginal em {xmp.name}")
        new_xmp.write_text(new_text, encoding="utf-8")
        new_nef.symlink_to(target)
        nef.unlink()
        xmp.unlink()
    print(f"Feito. {len(plan) - errors} corrigidos, {errors} erros.")

if __name__ == "__main__":
    main()
