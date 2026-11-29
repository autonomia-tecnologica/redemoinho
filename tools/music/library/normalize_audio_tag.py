#!/usr/bin/env python3
"""Troca a tag antiga #MP3 pela tag padrão #AUDIO em todos os charts.

O formato UltraStar atual não usa mais `#MP3`. Regra:

- `#MP3:x` sem `#AUDIO` -> vira `#AUDIO:x`;
- chart com as duas -> a linha `#MP3` sai e fica só a `#AUDIO`;
- o valor, o encoding e os fins de linha não são tocados.

Roda na biblioteca por padrão; `--source` inclui a fonte UltraStar do HD.

Uso:
    python3 normalize_audio_tag.py              # só conta (biblioteca)
    python3 normalize_audio_tag.py --apply
    python3 normalize_audio_tag.py --source --apply
"""
import re
import sys
from pathlib import Path

DEST = Path("/home/fulano/Músicas/Biblioteca")
SRC = Path("/run/media/desktop/ROMS/ultrastar-songs")
APPLY = "--apply" in sys.argv
RAIZES = [DEST] + ([SRC] if "--source" in sys.argv else [])

BOM = b"\xef\xbb\xbf"
MP3 = re.compile(rb"^#MP3\s*:", re.I)
AUD = re.compile(rb"^#AUDIO\s*:", re.I)


def corpo(ln: bytes):
    return ln[len(BOM):] if ln.startswith(BOM) else ln


def normaliza(raw: bytes):
    linhas = raw.splitlines(keepends=True)
    # só o cabeçalho: para no primeiro verso/nota
    fim = len(linhas)
    for i, ln in enumerate(linhas):
        if not corpo(ln).startswith(b"#") and ln.strip():
            fim = i
            break
    tem_audio = any(AUD.match(corpo(ln)) for ln in linhas[:fim])
    saida, mudou, tirou, virou = [], False, 0, 0
    for i, ln in enumerate(linhas):
        c = corpo(ln)
        if i < fim and MP3.match(c):
            mudou = True
            if tem_audio:
                tirou += 1
                continue
            pref = ln[:len(BOM)] if ln.startswith(BOM) else b""
            ln = pref + MP3.sub(b"#AUDIO:", c, count=1)
            virou += 1
            tem_audio = True
        saida.append(ln)
    return b"".join(saida), mudou, tirou, virou


total = mud = 0
for raiz in RAIZES:
    n_mud = n_tirou = n_virou = 0
    for p in raiz.iterdir():
        if not p.is_dir() or p.name.startswith("_"):
            continue
        for txt in p.glob("*.txt"):
            total += 1
            raw = txt.read_bytes()
            novo, mudou, tirou, virou = normaliza(raw)
            if not mudou:
                continue
            n_mud += 1
            n_tirou += tirou
            n_virou += virou
            if APPLY:
                txt.write_bytes(novo)
    mud += n_mud
    print(f"{raiz}: {n_mud} chart(s) com #MP3 "
          f"({n_virou} viraram #AUDIO, {n_tirou} linha(s) #MP3 removida(s))"
          + ("" if APPLY else "  [dry]"))

print(f"total: {mud} de {total} chart(s)")
if not APPLY:
    print("nada foi alterado; rode com --apply.")
