#!/usr/bin/env python3
"""Último recurso para capa: recorta a capa antiga em quadrado.

Roda **depois** do `fetch_covers.py`, para as músicas em que nenhuma fonte
devolveu capa de álbum. Pega a imagem que o chart já cita, recorta o centro em
quadrado (o caso típico é thumbnail 1280x720 do YouTube) e grava como
`<pasta>.jpg`, atualizando o `#COVER`. Guarda a antiga em
`/home/fulano/Músicas/Dados/biblioteca/old-covers/`.

Não mexe em capa que já está dentro da tolerância (0,8-1,25).

Uso:
    python3 fallback_covers.py            # mostra o que faria
    python3 fallback_covers.py --apply    # recorta e atualiza os charts
"""
import json
import re
import shutil
import sys
from pathlib import Path

from PIL import Image

BASE = Path("/home/user/Codes/home/Biblioteca/Música/Biblioteca")
DEST = Path("/home/fulano/Músicas/Biblioteca")
BACKUP = Path("/home/fulano/Músicas/Dados/biblioteca/old-covers")
IMG = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
APPLY = "--apply" in sys.argv

j = json.load(open(BASE / "biblioteca.json", encoding="utf-8"))


def chart_of(folder):
    return next(iter(sorted(folder.glob("*.txt"))), None)


def set_cover(txt, nome):
    raw = txt.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig", "replace")
    novo, n = re.subn(r"^#COVER:.*?$", f"#COVER:{nome}", text, count=1, flags=re.M)
    if n == 0:
        return
    txt.write_bytes((("﻿" if bom else "") + novo).encode("utf-8"))


alvos = []
for m in j["musicas"]:
    capa = m["capa"]
    if not capa.get("existe") or not capa.get("arquivo"):
        continue
    px = capa.get("px") or ""
    try:
        w, h = (int(x) for x in px.lower().split("x"))
    except ValueError:
        continue
    if w and h and 0.8 <= w / h <= 1.25:
        continue
    alvos.append((m["pasta"], capa["arquivo"], w, h))

print(f"{len(alvos)} capa(s) fora do quadrado")
for pasta, arq, w, h in alvos[:20]:
    print(f"  {pasta}: {arq} ({w}x{h})")

if not APPLY:
    print("[dry] nada foi alterado.")
    sys.exit(0)

ok = 0
for pasta, arq, w, h in alvos:
    folder = DEST / pasta
    src = folder / arq
    if not src.is_file():
        print("  FALTA", pasta, arq)
        continue
    try:
        im = Image.open(src).convert("RGB")
    except Exception as e:
        print("  ERRO", pasta, e)
        continue
    w, h = im.size
    side = min(w, h)
    im = im.crop(((w - side) // 2, (h - side) // 2,
                  (w - side) // 2 + side, (h - side) // 2 + side))
    if side > 1400:
        im = im.resize((1400, 1400), Image.LANCZOS)
    bak = BACKUP / pasta
    bak.mkdir(parents=True, exist_ok=True)
    if not (bak / src.name).exists():
        shutil.copy2(src, bak / src.name)
    nome = f"{pasta}.jpg"
    dst = folder / nome
    im.save(dst, "JPEG", quality=92, optimize=True)
    if src.name != nome:
        src.unlink()
    txt = chart_of(folder)
    if txt:
        set_cover(txt, nome)
    ok += 1

print(f"{ok} capa(s) recortada(s)")
