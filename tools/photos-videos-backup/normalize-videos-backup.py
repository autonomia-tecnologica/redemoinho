#!/usr/bin/env python3
"""Normaliza nome de vídeo já dentro do HD de backup (renomeia *in-place*,
não copia nem mexe no Glacier) pra convenção YYYY-MM-DDTHH-MM-SSZ.ext.

Fonte da data, em ordem:
1. `creation_time` do container (via ffprobe, format_tags ou stream_tags) —
   valor usado como veio, só reformatado (sem conta de fuso, mesma regra já
   usada pro EXIF de imagem neste repositório).
2. Data embutida no próprio nome do arquivo (padrão `YYYYMMDD_HHMMSS`, ex.
   `20220424_112926.MP4`) — só quando o metadado falta.
**Não usa `mtime`** como fallback — pra boa parte destes arquivos o
`mtime` reflete a cópia pro HD de backup, não a captura original (checado
com o Fulano Exemplo em 15/10). Sem nenhuma das duas fontes: o arquivo vai pra
subpasta `Sem data/` (mesmo nome, sem renomear) pra avaliação manual.

Política de Glacier (decidida com o Fulano Exemplo, 15/10): renomear não apaga nem
sobrescreve o objeto já sincronizado com o nome antigo — o rclone sync usa
`--ignore-existing`/`copy`, nunca `sync` com delete. O nome antigo fica
órfão no Glacier; a limpeza dos órfãos fica pra quando os 180 dias da
Deep Archive passarem (sem multa de early deletion). Rodar com --apply.
"""
import argparse
import re
import subprocess
from datetime import datetime
from pathlib import Path

ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}Z(_\d+)?\.[A-Za-z0-9]+$")
DATE_TIME_RE = re.compile(r"(\d{4})[-:](\d{2})[-:](\d{2})[T ](\d{2}):(\d{2}):(\d{2})")
FILENAME_DATE_RE = re.compile(r"(?<!\d)(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})(?!\d)")


def filename_date(name: str) -> datetime | None:
    m = FILENAME_DATE_RE.search(name)
    if not m:
        return None
    y, mo, d, h, mi, s = (int(x) for x in m.groups())
    try:
        return datetime(y, mo, d, h, mi, s)
    except ValueError:
        return None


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
            return datetime(int(y), int(mo), int(d), int(h), int(mi), int(s))
    return None


def iso_name(dt: datetime, ext: str, suffix: str = "") -> str:
    return dt.strftime("%Y-%m-%dT%H-%M-%SZ") + suffix + ext


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("--no-date-dir", default="Sem data")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    files = sorted(p for p in args.src.iterdir() if p.is_file())
    used = set(p.name for p in files if ISO_RE.match(p.name))
    sem_data_dir = args.src / args.no_date_dir

    renames = []
    sem_data = []
    for f in files:
        if ISO_RE.match(f.name):
            continue
        dt = ffprobe_date(f)
        src_tag = "metadata"
        if dt is None:
            dt = filename_date(f.name)
            src_tag = "nome"
        if dt is None:
            sem_data.append(f)
            continue
        ext = f.suffix.lower() if f.suffix else ""
        name = iso_name(dt, ext)
        n = 1
        while name in used:
            name = iso_name(dt, ext, f"_{n}")
            n += 1
        used.add(name)
        renames.append((f, src_tag, dt, name))

    print(f"Com data (renomeia): {len(renames)}")
    for f, src_tag, dt, name in renames:
        print(f"  [{src_tag:8}] {f.name}  ->  {name}")
    print(f"\nSem data nenhuma (vai pra '{args.no_date_dir}/'): {len(sem_data)}")
    for f in sem_data:
        print(f"  {f.name}")

    if not args.apply:
        print("\n[dry-run] nada foi alterado. Rode com --apply pra executar.")
        return

    errors = 0
    for f, src_tag, dt, name in renames:
        out = f.parent / name
        if out.exists():
            print(f"ERRO: destino já existe, pulando {f.name} -> {name}")
            errors += 1
            continue
        f.rename(out)
        print(f"OK {f.name} -> {name}")

    if sem_data:
        sem_data_dir.mkdir(exist_ok=True)
        for f in sem_data:
            out = sem_data_dir / f.name
            if out.exists():
                print(f"ERRO: já existe em '{args.no_date_dir}/', pulando {f.name}")
                errors += 1
                continue
            f.rename(out)
            print(f"OK (sem data) {f.name} -> {args.no_date_dir}/{f.name}")

    print(f"Feito. {len(renames) + len(sem_data) - errors} processados, {errors} erros.")


if __name__ == "__main__":
    main()
