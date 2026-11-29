#!/usr/bin/env python3
"""Arquiva foto+vídeo misturados numa pasta local pro HD de backup, na
convenção do organize.py (YYYY-MM-DDTHH-MM-SSZ.ext). JPG vai pra
--dst-photos usando Exif.Photo.DateTimeOriginal (sem conversão de fuso,
mesma regra do pipeline do Takeout). Vídeo vai pra --dst-videos usando o
`creation_time` do container (via ffprobe) — já vem em UTC verdadeiro, ao
contrário do EXIF de imagem. Suporta deslocamento de relógio (--days,
default 0) pros dois casos; em vídeo o reescrever do metadado usa
`ffmpeg -c copy` (remux, sem recodificar). Roda em --dry-run por padrão;
só manda o original pra lixeira (`gio trash`) depois de confirmar a
cópia.
"""
import argparse
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

IMG_EXTS = {".jpg", ".jpeg"}
VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".3gp", ".m4v", ".mts", ".mpg"}


def read_exif_date(path: Path) -> str | None:
    out = subprocess.run(
        ["exiv2", "-g", "Exif.Photo.DateTimeOriginal", "-Pv", str(path)],
        capture_output=True, text=True,
    )
    return out.stdout.strip() or None


def read_video_date(path: Path) -> datetime | None:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format_tags=creation_time", "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True,
    )
    val = out.stdout.strip()
    if not val:
        return None
    return datetime.strptime(val.split(".")[0], "%Y-%m-%dT%H:%M:%S")


def iso_name(dt: datetime, ext: str, suffix: str = "") -> str:
    return dt.strftime("%Y-%m-%dT%H-%M-%SZ") + suffix + ext


def set_exif_date(path: Path, dt: datetime) -> None:
    stamp = dt.strftime("%Y:%m:%d %H:%M:%S")
    for tag in ("Exif.Image.DateTime", "Exif.Photo.DateTimeOriginal", "Exif.Photo.DateTimeDigitized"):
        subprocess.run(["exiv2", "-M", f"set {tag} Ascii {stamp}", str(path)], check=True, capture_output=True, text=True)


def remux_with_date(src: Path, out: Path, dt: datetime) -> None:
    stamp = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-c", "copy", "-metadata", f"creation_time={stamp}", str(out)],
        check=True,
    )


def unique_name(dt: datetime, ext: str, used: set[str]) -> str:
    name = iso_name(dt, ext)
    n = 1
    while name in used:
        name = iso_name(dt, ext, f"_{n}")
        n += 1
    used.add(name)
    return name


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("--dst-photos", type=Path, default=Path("/mnt/Backup/Media/Fotos"))
    ap.add_argument("--dst-videos", type=Path, default=Path("/mnt/Backup/Media/Vídeos"))
    ap.add_argument("--days", type=int, default=0)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--no-trash", action="store_true")
    args = ap.parse_args()

    delta = timedelta(days=args.days)
    files = sorted(p for p in args.src.iterdir() if p.is_file())
    used_fotos = set(p.name for p in args.dst_photos.glob("*")) if args.dst_photos.exists() else set()
    used_videos = set(p.name for p in args.dst_videos.glob("*")) if args.dst_videos.exists() else set()

    plan = []
    for f in files:
        ext = f.suffix.lower()
        if ext in IMG_EXTS:
            exif = read_exif_date(f)
            if not exif:
                print(f"PULANDO (sem Exif.Photo.DateTimeOriginal): {f.name}")
                continue
            dt = datetime.strptime(exif, "%Y:%m:%d %H:%M:%S") + delta
            name = unique_name(dt, ext, used_fotos)
            plan.append((f, "foto", dt, args.dst_photos / name))
        elif ext in VIDEO_EXTS:
            dt0 = read_video_date(f)
            if dt0 is None:
                print(f"PULANDO (sem creation_time): {f.name}")
                continue
            dt = dt0 + delta
            name = unique_name(dt, ext, used_videos)
            plan.append((f, "video", dt, args.dst_videos / name))
        else:
            print(f"PULANDO (não é mídia): {f.name}")

    print(f"Total a arquivar: {len(plan)} de {len(files)}")
    for f, kind, dt, out in plan:
        print(f"  [{kind}] {f.name} -> {out}")

    if not args.apply:
        print("\n[dry-run] nada foi alterado. Rode com --apply pra executar.")
        return

    args.dst_photos.mkdir(parents=True, exist_ok=True)
    args.dst_videos.mkdir(parents=True, exist_ok=True)
    errors = 0
    for f, kind, dt, out in plan:
        if out.exists():
            print(f"ERRO: destino já existe, pulando {f.name} -> {out.name}")
            errors += 1
            continue
        try:
            if kind == "foto":
                subprocess.run(["cp", "--preserve=all", str(f), str(out)], check=True)
                if delta:
                    set_exif_date(out, dt)
                subprocess.run(["touch", "-d", dt.strftime("%Y-%m-%d %H:%M:%S"), str(out)], check=True)
            else:
                if delta:
                    remux_with_date(f, out, dt)
                else:
                    subprocess.run(["cp", "--preserve=all", str(f), str(out)], check=True)
                subprocess.run(["touch", "-d", dt.strftime("%Y-%m-%d %H:%M:%S"), str(out)], check=True)
            if not out.exists() or out.stat().st_size == 0:
                raise RuntimeError("cópia vazia ou ausente")
        except Exception as e:  # noqa: BLE001
            print(f"ERRO ao processar {f.name}: {e}")
            errors += 1
            continue
        print(f"OK [{kind}] {f.name} -> {out}")
        if not args.no_trash:
            subprocess.run(["gio", "trash", str(f)], check=True)
            print("  original -> lixeira do sistema")

    print(f"Feito. {len(plan) - errors} arquivados, {errors} erros.")


if __name__ == "__main__":
    main()
