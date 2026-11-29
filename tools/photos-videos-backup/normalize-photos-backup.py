#!/usr/bin/env python3
"""Normaliza nome de foto/vídeo já dentro do HD de backup (renomeia
*in-place*, recursivo, preserva subpasta) pra convenção
YYYY-MM-DDTHH-MM-SSZ.ext. Mesma regra do normalize-videos-backup.py.

Fonte da data, em ordem:
1. Foto: `Exif.Photo.DateTimeOriginal` (via exiv2). Vídeo: `creation_time`
   do container (via ffprobe). Datas-placeholder conhecidas (ex.
   2000:01:01, reset de fábrica) são tratadas como "sem data".
2. Data embutida no nome do arquivo — padrões `YYYYMMDD_HHMMSS` e
   `IMG-YYYYMMDD-WA` (WhatsApp, só data, sem hora).
Sem nenhuma das duas fontes: vai pra subpasta `Sem data/` na raiz do
`--src` (mesmo nome, sem renomear) pra avaliação manual.

Duplicata exata (mesmo sha256) é detectada antes de renomear: a segunda
cópia manda pra lixeira do sistema (`gio trash`) em vez de ganhar sufixo
`_N`. Rodar com --apply.
"""
import argparse
import hashlib
import re
import subprocess
from datetime import datetime
from pathlib import Path

ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}Z(_\d+)?\.[A-Za-z0-9]+$")
IMG_EXTS = {".jpg", ".jpeg", ".heic", ".png"}
VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".3gp", ".m4v", ".mts", ".mpg"}
DATE_TIME_RE = re.compile(r"(\d{4})[-:](\d{2})[-:](\d{2})[T ](\d{2}):(\d{2}):(\d{2})")
FILENAME_DATETIME_RE = re.compile(r"(?<!\d)(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})(?!\d)")
FILENAME_WA_RE = re.compile(r"IMG-(\d{4})(\d{2})(\d{2})-WA", re.I)
PLACEHOLDER_DATES = {(2000, 1, 1)}


def file_sha256(path: Path, chunk=1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            b = fh.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def exif_date(path: Path) -> datetime | None:
    out = subprocess.run(
        ["exiv2", "-g", "Exif.Photo.DateTimeOriginal", "-Pv", str(path)],
        capture_output=True, text=True,
    )
    val = out.stdout.strip()
    if not val:
        return None
    try:
        dt = datetime.strptime(val, "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None
    if (dt.year, dt.month, dt.day) in PLACEHOLDER_DATES:
        return None
    return dt


def ffprobe_date(path: Path) -> datetime | None:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format_tags=creation_time:stream_tags=creation_time",
         "-of", "default=nw=1", str(path)],
        capture_output=True, text=True,
    )
    for line in out.stdout.splitlines():
        m = DATE_TIME_RE.search(line)
        if m:
            y, mo, d, h, mi, s = m.groups()
            dt = datetime(int(y), int(mo), int(d), int(h), int(mi), int(s))
            if (dt.year, dt.month, dt.day) in PLACEHOLDER_DATES:
                return None
            return dt
    return None


def filename_date(name: str) -> datetime | None:
    m = FILENAME_DATETIME_RE.search(name)
    if m:
        y, mo, d, h, mi, s = (int(x) for x in m.groups())
        try:
            return datetime(y, mo, d, h, mi, s)
        except ValueError:
            return None
    m = FILENAME_WA_RE.search(name)
    if m:
        y, mo, d = (int(x) for x in m.groups())
        try:
            return datetime(y, mo, d)
        except ValueError:
            return None
    return None


def iso_name(dt: datetime, ext: str, suffix: str = "") -> str:
    return dt.strftime("%Y-%m-%dT%H-%M-%SZ") + suffix + ext


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("--no-date-dir", default="Sem data")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    sem_data_dir = args.src / args.no_date_dir
    files = sorted(
        p for p in args.src.rglob("*")
        if p.is_file() and p.suffix.lower() in IMG_EXTS | VIDEO_EXTS
        and args.no_date_dir not in p.relative_to(args.src).parts
    )

    # dedup exato por sha256 (mantém a primeira ocorrência, em ordem alfabética de caminho)
    seen_hash: dict[str, Path] = {}
    dupes = []
    uniq_files = []
    for f in files:
        digest = file_sha256(f)
        if digest in seen_hash:
            dupes.append((f, seen_hash[digest]))
        else:
            seen_hash[digest] = f
            uniq_files.append(f)

    used_per_dir: dict[Path, set[str]] = {}
    for f in uniq_files:
        used_per_dir.setdefault(f.parent, set()).update(
            p.name for p in f.parent.glob("*") if ISO_RE.match(p.name)
        )

    renames = []
    sem_data = []
    for f in uniq_files:
        ext = f.suffix.lower()
        if ISO_RE.match(f.name):
            continue
        dt = exif_date(f) if ext in IMG_EXTS else ffprobe_date(f)
        src_tag = "metadata"
        if dt is None:
            dt = filename_date(f.name)
            src_tag = "nome"
        if dt is None:
            sem_data.append(f)
            continue
        used = used_per_dir.setdefault(f.parent, set())
        name = iso_name(dt, ext)
        n = 1
        while name in used:
            name = iso_name(dt, ext, f"_{n}")
            n += 1
        used.add(name)
        renames.append((f, src_tag, dt, f.parent / name))

    print(f"Duplicata exata (vai pra lixeira): {len(dupes)}")
    for f, original in dupes:
        print(f"  {f.relative_to(args.src)}  (igual a {original.relative_to(args.src)})")
    print(f"\nCom data (renomeia): {len(renames)}")
    for f, src_tag, dt, out in renames:
        print(f"  [{src_tag:8}] {f.relative_to(args.src)}  ->  {out.relative_to(args.src)}")
    print(f"\nSem data nenhuma (vai pra '{args.no_date_dir}/'): {len(sem_data)}")
    for f in sem_data:
        print(f"  {f.relative_to(args.src)}")

    if not args.apply:
        print("\n[dry-run] nada foi alterado. Rode com --apply pra executar.")
        return

    errors = 0
    for f, original in dupes:
        subprocess.run(["gio", "trash", str(f)], check=True)
        print(f"OK (duplicata -> lixeira) {f.relative_to(args.src)}")

    for f, src_tag, dt, out in renames:
        if out.exists():
            print(f"ERRO: destino já existe, pulando {f.name} -> {out.name}")
            errors += 1
            continue
        f.rename(out)
        print(f"OK {f.relative_to(args.src)} -> {out.relative_to(args.src)}")

    if sem_data:
        sem_data_dir.mkdir(exist_ok=True)
        for f in sem_data:
            out = sem_data_dir / f.name
            if out.exists():
                print(f"ERRO: já existe em '{args.no_date_dir}/', pulando {f.name}")
                errors += 1
                continue
            f.rename(out)
            print(f"OK (sem data) {f.relative_to(args.src)} -> {args.no_date_dir}/{f.name}")

    print(f"Feito. {len(dupes) + len(renames) + len(sem_data) - errors} processados, {errors} erros.")


if __name__ == "__main__":
    main()
