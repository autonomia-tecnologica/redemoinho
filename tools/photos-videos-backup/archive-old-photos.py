#!/usr/bin/env python3
"""Corrige o relógio errado da Nikon (+N dias, default 61) em JPG já
curados fora do raw_curados (pasta Images/<ano>/ ou subpastas tipo
"old"), copia pro HD de backup com a convenção do organize.py
(YYYY-MM-DDTHH-MM-SSZ.ext, data direto do EXIF, sem conversão de fuso) e
manda o original pra lixeira do sistema (gio trash) só depois de
confirmar que a cópia corrigida existe. Roda em --dry-run por padrão.
"""
import argparse
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

EXTS = {".jpg", ".jpeg"}


def read_exif_date(path: Path) -> str | None:
    out = subprocess.run(
        ["exiv2", "-g", "Exif.Photo.DateTimeOriginal", "-Pv", str(path)],
        capture_output=True, text=True,
    )
    val = out.stdout.strip()
    return val or None


def shift(exif_str: str, delta: timedelta) -> datetime:
    dt = datetime.strptime(exif_str, "%Y:%m:%d %H:%M:%S")
    return dt + delta


def iso_name(dt: datetime, ext: str, suffix: str = "") -> str:
    return dt.strftime("%Y-%m-%dT%H-%M-%SZ") + suffix + ext


def set_exif_date(path: Path, dt: datetime) -> None:
    stamp = dt.strftime("%Y:%m:%d %H:%M:%S")
    for tag in ("Exif.Image.DateTime", "Exif.Photo.DateTimeOriginal", "Exif.Photo.DateTimeDigitized"):
        subprocess.run(
            ["exiv2", "-M", f"set {tag} Ascii {stamp}", str(path)],
            check=True, capture_output=True, text=True,
        )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("--dst", type=Path, default=Path("/mnt/Backup/Media/Fotos"))
    ap.add_argument("--days", type=int, default=61)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--no-trash", action="store_true", help="não manda o original pra lixeira depois de copiar")
    args = ap.parse_args()

    delta = timedelta(days=args.days)
    files = sorted(p for p in args.src.iterdir() if p.is_file() and p.suffix.lower() in EXTS)
    if not files:
        print(f"Nada a fazer em {args.src}")
        return

    plan = []
    used_names = set(p.name for p in args.dst.glob("*")) if args.dst.exists() else set()
    for f in files:
        exif = read_exif_date(f)
        if not exif:
            print(f"PULANDO (sem Exif.Photo.DateTimeOriginal): {f.name}")
            continue
        new_dt = shift(exif, delta)
        base_name = iso_name(new_dt, f.suffix.lower())
        name = base_name
        n = 1
        while name in used_names:
            name = iso_name(new_dt, f.suffix.lower(), f"_{n}")
            n += 1
        used_names.add(name)
        plan.append((f, exif, new_dt, name))

    print(f"Total a corrigir: {len(plan)} de {len(files)}")
    for f, exif, new_dt, name in plan:
        print(f"  {f.name}  [{exif} -> {new_dt:%Y:%m:%d %H:%M:%S}]  -> {name}")

    if not args.apply:
        print("\n[dry-run] nada foi alterado. Rode com --apply pra executar.")
        return

    args.dst.mkdir(parents=True, exist_ok=True)
    errors = 0
    for f, exif, new_dt, name in plan:
        out = args.dst / name
        if out.exists():
            print(f"ERRO: destino já existe, pulando {f.name} -> {name}")
            errors += 1
            continue
        try:
            subprocess.run(["cp", "--preserve=all", str(f), str(out)], check=True)
            set_exif_date(out, new_dt)
            touch_stamp = new_dt.strftime("%Y-%m-%d %H:%M:%S")
            subprocess.run(["touch", "-d", touch_stamp, str(out)], check=True)
            if not out.exists() or out.stat().st_size == 0:
                raise RuntimeError("cópia vazia ou ausente")
        except Exception as e:  # noqa: BLE001
            print(f"ERRO ao processar {f.name}: {e}")
            errors += 1
            continue
        print(f"OK {f.name} -> {name}")
        if not args.no_trash:
            subprocess.run(["gio", "trash", str(f)], check=True)
            print(f"  original -> lixeira do sistema")

    print(f"Feito. {len(plan) - errors} corrigidos, {errors} erros.")


if __name__ == "__main__":
    main()
