#!/usr/bin/env python3
"""Correlaciona o set antigo de ROMs de uma plataforma com o 1G1R curado.

Compara por CRC32 (não por nome) contra:
  - o zip curado do proper1g1r-collection (1 ROM por jogo, nome oficial);
  - o DAT completo do No-Intro (todas as regiões/revisões).

Buckets do relatório:
  curated   -> bate no 1G1R curado: o jogo fica, só muda de nome/arquivo.
  full-only -> jogo oficial, mas edição que o 1G1R não escolheu (perda aceita).
  no-match  -> não está no No-Intro (tradução, hack, não-licenciado, dump ruim).

Lida com:
  - ROMs soltas;
  - .zip (CRC do cabeçalho do zip; se não bater, tenta sem header de copiadora);
  - .7z (CRC dos entries via `7z l -slt`, só bruto — sem header).

Uso:
  python3 crc_match.py --platform-dir DIR --curated-zip ZIP --full-dat DAT \
      --prefix gb [--preserve 'Old-Towers.bin,SpaceTwins.gba'] [--out RELATORIO]

Não move nem apaga nada; só lê e escreve o relatório.
"""
import argparse
import glob
import io
import os
import re
import subprocess
import zipfile
import zlib

JUNK_EXTS = {'.txt', '.xml', '.html', '.htm', '.md', '.png', '.jpg', '.jpeg',
             '.pdf', '.nfo', '.dat', '.sfv', '.log'}
HEADER_SCAN = 1024  # procura header de copiadora até 1 KiB (512 é o comum)


def crc_hex(data):
    return format(zlib.crc32(data) & 0xffffffff, '08x')


def data_candidates(data, dat_sizes):
    """CRCs candidatos: bruto e sem um header de copiadora de tamanho plausível.

    O No-Intro não conta header de copiadora (.smc de SNES, .pce com header etc.).
    Um header plausível é a diferença entre o arquivo e um tamanho que existe no
    DAT, limitada a HEADER_SCAN bytes (pega 512 e casos como os 506 do PCE).
    """
    crcs = {crc_hex(data)}
    for target in dat_sizes:
        diff = len(data) - target
        if 0 < diff <= HEADER_SCAN:
            crcs.add(crc_hex(data[diff:]))
    return crcs


def dat_index(dat_path):
    content = open(dat_path, encoding='utf-8', errors='replace').read()
    crc_to_game, sizes = {}, set()
    for m in re.finditer(r'<game name="([^"]*)"[^>]*>(.*?)</game>', content, re.DOTALL):
        game, body = m.group(1), m.group(2)
        rom = re.search(r'<rom[^>]*>', body)
        if not rom:
            continue
        crc = re.search(r'crc="([0-9a-fA-F]+)"', rom.group(0))
        size = re.search(r'size="([0-9]+)"', rom.group(0))
        if crc:
            crc_to_game[crc.group(1).lower()] = game
        if size:
            sizes.add(int(size.group(1)))
    return crc_to_game, sizes


def curated_index(zip_path):
    """Abre cada .zip interno do zip de coleção e lê o CRC do(s) arquivo(s)."""
    crc_to_game, sizes = {}, set()
    with zipfile.ZipFile(zip_path) as z:
        for name in z.namelist():
            if not name.lower().endswith('.zip'):
                continue
            game = os.path.basename(name)[:-4]
            with z.open(name) as f:
                inner = io.BytesIO(f.read())
            with zipfile.ZipFile(inner) as iz:
                for info in iz.infolist():
                    if info.is_dir():
                        continue
                    crc_to_game[format(info.CRC, '08x')] = game
                    sizes.add(info.file_size)
    return crc_to_game, sizes


def entries_from_7z(path):
    r = subprocess.run(['7z', 'l', '-slt', path], capture_output=True,
                       text=True, check=True)
    cur = None
    for line in r.stdout.splitlines():
        if line.startswith('Path = '):
            cur = line[len('Path = '):]
        elif line.startswith('CRC = ') and cur:
            yield cur, line[len('CRC = '):].strip().lower(), None
            cur = None


def entries_from_zip(path):
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            yield info.filename, format(info.CRC, '08x'), info


def classify(candidates, curated, full):
    for crc in candidates:
        if crc in curated:
            return 'curated', crc, curated[crc]
    for crc in candidates:
        if crc in full:
            return 'full-only', crc, full[crc]
    return 'no-match', None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--platform-dir', required=True)
    ap.add_argument('--curated-zip', required=True)
    ap.add_argument('--full-dat', required=True)
    ap.add_argument('--prefix', required=True)
    ap.add_argument('--preserve', default='',
                    help='nomes de ROMs preservados à mão (homebrew), separados por vírgula')
    ap.add_argument('--out', default=None,
                    help='arquivo de relatório (default /tmp/<prefix>_crc_report.txt)')
    args = ap.parse_args()

    preserve = {p.strip() for p in args.preserve.split(',') if p.strip()}

    full, dat_sizes = dat_index(args.full_dat)
    curated, curated_sizes = curated_index(args.curated_zip)
    all_sizes = dat_sizes | curated_sizes
    print(f'DAT completo: {len(full)} jogos; curado 1G1R: {len(curated)} jogos')

    preserved, rows = [], []
    plat = args.platform_dir
    for path in sorted(glob.glob(os.path.join(plat, '*'))):
        name = os.path.basename(path)
        ext = os.path.splitext(name)[1].lower()
        if not os.path.isfile(path) or ext in JUNK_EXTS:
            continue
        if name in preserve:
            preserved.append(name)
            continue
        if ext == '.7z':
            for inner, crc, _ in entries_from_7z(path):
                bucket, hit, game = classify({crc}, curated, full)
                rows.append((name, inner, bucket, hit, game))
        elif ext == '.zip':
            for inner, crc, info in entries_from_zip(path):
                bucket, hit, game = classify({crc}, curated, full)
                if bucket == 'no-match' and info is not None:
                    # pode ter header de copiadora: recalcula sem ele
                    with zipfile.ZipFile(path) as z:
                        data = z.read(info)
                    bucket, hit, game = classify(data_candidates(data, all_sizes),
                                                 curated, full)
                rows.append((name, inner, bucket, hit, game))
        else:
            data = open(path, 'rb').read()
            bucket, hit, game = classify(data_candidates(data, all_sizes),
                                         curated, full)
            rows.append((name, name, bucket, hit, game))

    counts = {b: sum(1 for r in rows if r[2] == b)
              for b in ('curated', 'full-only', 'no-match')}
    out = args.out or f'/tmp/{args.prefix}_crc_report.txt'
    with open(out, 'w', encoding='utf-8') as f:
        f.write(f'# {args.prefix}: {len(rows)} entradas, '
                f'{counts["curated"]} curado, {counts["full-only"]} full-only, '
                f'{counts["no-match"]} sem match\n')
        if preserved:
            f.write(f'# preservados (homebrew, fora do match): {", ".join(preserved)}\n')
        for name, inner, bucket, hit, game in rows:
            target = game or ''
            f.write(f'{bucket}\t{name}\t{inner}\t{hit or ""}\t{target}\n')

    print(f'entradas: {len(rows)}')
    print(f'  curado 1G1R: {counts["curated"]}')
    print(f'  full-only (perda aceita): {counts["full-only"]}')
    print(f'  sem match: {counts["no-match"]}')
    if preserved:
        print(f'  preservados: {len(preserved)} -> {", ".join(preserved)}')
    print(f'relatório: {out}')


if __name__ == '__main__':
    main()
