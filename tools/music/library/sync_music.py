#!/usr/bin/env python3
"""Copia o áudio original da biblioteca para `music/` no cartão (só recebe).

`music/` é para ouvir: uma pasta por música (`Artista - Título`) com o `.opus`
completo, a capa e a letra (`.lrc`, `.letra.txt`). O karaokê (mp3 sem voz, chart)
fica em `ultrastar-songs/` e não passa por aqui (ver `sync_sdcard.py`).

O cartão nunca é lido de volta para a biblioteca. Copia o que falta ou difere
(tamanho); apaga só com `--prune`. Nome que o exFAT não aceita (`? : " * < > | \\`)
troca o caractere por `_` e entra na lista do fim.

Uso:
    python3 sync_music.py                   # relatório
    python3 sync_music.py --apply           # copia o que falta ou difere
    python3 sync_music.py --apply --prune   # e apaga do cartão o que saiu da biblioteca
    python3 sync_music.py --dest /pasta     # outro destino (padrão: <cartão>/music)
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

BASE = Path("/home/user/Codes/home/Biblioteca/Música/Biblioteca")
LIBRARY = Path("/home/fulano/Músicas/Biblioteca")
CARD = Path("/run/media/desktop/ROMS")
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}
FORBIDDEN = re.compile(r'[<>:"/\\|?*]')


def safe(name):
    return FORBIDDEN.sub("_", name).rstrip(" .")


def listening_files(folder, pasta):
    """Arquivos de uma pasta da biblioteca que vão para `music/`."""
    keep = []
    for f in sorted(folder.iterdir()):
        if not f.is_file():
            continue
        low = f.name.lower()
        if low.endswith((".instrumental.opus", ".vocals.opus")):
            continue
        if f.suffix.lower() == ".opus" or f.suffix.lower() in IMG_EXT \
                or low.endswith((".lrc", ".letra.txt")):
            keep.append(f)
    return keep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="copia o que falta ou difere")
    ap.add_argument("--prune", action="store_true", help="apaga do destino o que saiu da biblioteca")
    ap.add_argument("--dest", help="pasta de destino (padrão: <cartão>/music)")
    args = ap.parse_args()

    dest = Path(args.dest) if args.dest else CARD / "music"
    if not (args.dest or CARD.is_dir()):
        sys.exit(f"cartão não montado em {CARD}")

    data = json.load(open(BASE / "biblioteca.json", encoding="utf-8"))
    plan, renamed, wanted = [], [], set()
    for m in data["musicas"]:
        if not m["audio_original"]["existe"]:
            continue
        pasta = m["pasta"]
        folder = LIBRARY / pasta
        if not folder.is_dir():
            continue
        target = safe(pasta)
        if target != pasta:
            renamed.append((pasta, target))
        wanted.add(target)
        for f in listening_files(folder, pasta):
            name = safe(f.name)
            wanted.add(f"{target}/{name}")
            out = dest / target / name
            if not out.is_file() or out.stat().st_size != f.stat().st_size \
                    or abs(out.stat().st_mtime - f.stat().st_mtime) > 2:
                plan.append((f, out))  # tag nova muda a data, não o tamanho

    size = sum(f.stat().st_size for f, _ in plan)
    print(f"destino: {dest}")
    print(f"a copiar: {len(plan)} arquivo(s), {size / 2**30:.2f} GiB")

    extras = []
    if dest.is_dir():
        for p in sorted(dest.iterdir()):
            if p.is_dir() and p.name not in wanted:
                extras.append(p)
            elif p.is_dir():
                extras += [f for f in p.iterdir() if f"{p.name}/{f.name}" not in wanted]
    print(f"no destino fora da biblioteca: {len(extras)}")
    print(f"nomes trocados para o exFAT: {len(renamed)}")
    for a, b in renamed:
        print(f"    {a}  →  {b}")

    if not args.apply:
        return
    done = 0
    for f, out in plan:
        out.parent.mkdir(parents=True, exist_ok=True)
        part = out.with_name(out.name + ".part")
        shutil.copy2(f, part)  # guarda a data da biblioteca, para comparar depois
        if part.stat().st_size != f.stat().st_size:
            part.unlink()
            print(f"ERRO de tamanho: {f}")
            continue
        part.replace(out)
        done += 1
        if done % 200 == 0:
            print(f"  {done}/{len(plan)}", flush=True)
    print(f"copiados: {done}/{len(plan)}")
    if args.prune:
        for p in extras:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
        print(f"apagados: {len(extras)}")


if __name__ == "__main__":
    main()
