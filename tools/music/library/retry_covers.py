#!/usr/bin/env python3
"""Segunda tentativa de capa para quem falhou na rodada principal.

Só mexe nas músicas que ficaram fora do quadrado. Tenta, nesta ordem:

1. outros grupos de release do MusicBrainz que contêm a gravação (CAA);
2. Deezer com artista/título limpos (sem "part.", "feat.", parênteses, "_");
3. iTunes em vários países (US, BR, JP, DE, PL).

Mantém o mesmo critério: quadrada (0,8-1,25) e lado >= 500. Se achar, grava
`<pasta>.jpg`, guarda a antiga em `old-covers/`, atualiza `#COVER` e o cache
`cover-fetch.json`. Se não achar, não mexe — o `fallback_covers.py` recorta.

Uso:
    python3 retry_covers.py            # mostra o que faria
    python3 retry_covers.py --apply
"""
import json
import re
import shutil
import sqlite3
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_covers as fc  # noqa: E402

BASE = fc.MIND_JSON.parent
CATALOGO = Path("/home/fulano/Músicas/Dados/biblioteca/catalogo")
DEST = fc.DEST
DATA = fc.DATA
CACHE = fc.CACHE
DB = fc.DB
APPLY = "--apply" in sys.argv

PAISES = ["US", "BR", "JP", "DE", "PL"]


def limpa_artista(a):
    a = re.sub(r"\((?:feat|ft|part|com|with)[^)]*\)", "", a, flags=re.I)
    a = re.sub(r"\b(?:part|feat|ft|featuring|with)\.?\s+.*$", "", a, flags=re.I)
    return a.strip(" -–—")


def limpa_titulo(t):
    t = t.replace("_", " ").strip()
    t = re.sub(r"\s*\([^)]*\)\s*$", "", t)
    return t.strip(" -–—")


def from_itunes_cc(artist, title, cc):
    """Igual ao from_itunes, mas consultando o país pedido de verdade."""
    import difflib
    import re
    import urllib.parse
    q = urllib.parse.urlencode({"term": f"{artist} {title}", "media": "music",
                                "entity": "song", "limit": "8", "country": cc})
    try:
        data = fc.get_json(f"https://itunes.apple.com/search?{q}")
    except Exception:
        return None, None
    na, nt = fc.comp(artist), fc.comp(title)
    best, best_score = None, 0.0
    for r in data.get("results", []):
        ra, rt = fc.comp(r.get("artistName")), fc.comp(r.get("trackName"))
        if not ra or not rt:
            continue
        score = difflib.SequenceMatcher(None, nt, rt).ratio() * 0.6 + \
            difflib.SequenceMatcher(None, na, ra).ratio() * 0.4
        if (nt in rt or rt in nt) and (na in ra or ra in na):
            score += 0.3
        if score > best_score:
            best, best_score = r, score
    if not best or best_score < 0.78:
        return None, None
    url = best.get("artworkUrl100") or ""
    for size in ("1200x1200", "600x600"):
        u = re.sub(r"\d+x\d+bb", f"{size}bb", url)
        try:
            raw = fc.get(u)
        except Exception:
            continue
        if fc.validate(raw):
            return raw, u
    return None, None


def variantes(artist, title):
    v = [(artist, title)]
    va, vt = limpa_artista(artist), limpa_titulo(title)
    if (va, vt) != (artist, title):
        v.append((va, vt))
    if " - " in title:
        partes = [p.strip() for p in title.split(" - ") if p.strip()]
        if len(partes) >= 2:
            v.append((artist, partes[0]))
            v.append((partes[0], partes[-1]))
    if " - " in artist:
        partes = [p.strip() for p in artist.split(" - ") if p.strip()]
        if len(partes) >= 2:
            v.append((partes[0], title))
            v.append((partes[-1], title))
            if " - " in title:
                v.append((partes[-1], limpa_titulo(title).split(" - ")[-1]))
    saida, vistos = [], set()
    for a, t in v:
        k = (a.lower(), t.lower())
        if a and t and k not in vistos:
            vistos.add(k)
            saida.append((a, t))
    return saida


j = json.load(open(BASE / "biblioteca.json", encoding="utf-8"))
cache = json.load(open(CACHE)) if CACHE.exists() else {}
db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True) if DB.exists() else None

alvos = []
for m in j["musicas"]:
    if m["capa"].get("quadrada"):
        continue
    alvos.append(m)

# o dump não tem índice em recording.gid: uma varredura só para todos os alvos
gids_alvo = set()
for m in alvos:
    rec = cache.get(m["karaoke"]["pasta_sdcard"]) or {}
    if isinstance(rec.get("recording"), str):
        gids_alvo.add(rec["recording"])
rec_ids = fc.recording_ids_by_gid(db, gids_alvo) if (db is not None and gids_alvo) else {}

print(f"{len(alvos)} capa(s) para tentar de novo")
resolvidas, linhas = 0, []
for i, m in enumerate(alvos, 1):
    pasta = m["pasta"]
    fonte = m["karaoke"]["pasta_sdcard"]
    rec = cache.get(fonte) or {}
    achado = None
    # 1) outros grupos do MusicBrainz
    if rec_ids and isinstance(rec.get("recording"), str) and rec["recording"] in rec_ids:
        grupos = fc.pick_groups(fc.groups_for_recording(db, rec_ids[rec["recording"]]))
        for g in grupos:
            if g["gid"] == rec.get("group"):
                continue
            raw, url = fc.from_caa_json(g["gid"])
            if raw and fc.validate(raw):
                achado = (raw, url, "caa", f'{g["name"]} / {g.get("year")}')
                break
    # 2) Deezer, 3) iTunes
    if not achado:
        for a, t in variantes(m["artista"], m["titulo"]):
            raw, url = fc.from_deezer(a, t)
            if raw and fc.validate(raw):
                achado = (raw, url, "deezer", f"{a} - {t}")
                break
        if not achado:
            for a, t in variantes(m["artista"], m["titulo"]):
                for cc in PAISES:
                    raw, url = from_itunes_cc(a, t, cc)
                    if raw and fc.validate(raw):
                        achado = (raw, url, "itunes", f"{a} - {t} ({cc})")
                        break
                if achado:
                    break
    if not achado:
        print(f"{i}/{len(alvos)} sem capa: {pasta}", flush=True)
        continue
    raw, url, fonte_tipo, nota = achado
    px = fc.measure(raw)
    print(f"{i}/{len(alvos)} OK {pasta}: {fonte_tipo} {px[0]}x{px[1]} [{nota}]", flush=True)
    if not APPLY:
        continue
    jpeg = fc.as_jpeg(raw)
    folder = DEST / pasta
    atual = fc.covers_in(folder)
    bak = DATA / "old-covers" / pasta
    for p in atual:
        bak.mkdir(parents=True, exist_ok=True)
        if not (bak / p.name).exists():
            shutil.copy2(p, bak / p.name)
    nome = f"{pasta}.jpg"
    tmp = folder / (nome + ".tmp")
    tmp.write_bytes(jpeg)
    tmp.replace(folder / nome)
    for p in atual:
        if p.name != nome:
            p.unlink()
    txt = next(iter(sorted(folder.glob("*.txt"))), None)
    if txt:
        fc.set_cover_header(txt, nome)
    rec.update(source=fonte_tipo, url=url, px=f"{px[0]}x{px[1]}", status="ok",
               note=f"retry: {nota}")
    cache[fonte] = rec
    resolvidas += 1
    linhas.append((pasta, fonte_tipo, f"{px[0]}x{px[1]}", nota, url))

if APPLY:
    json.dump(cache, open(CACHE, "w"), ensure_ascii=False, indent=1)
    with open(CATALOGO / "capas-retry.tsv", "w") as f:
        f.write("pasta\ttfonte\tpx\tnota\turl\n")
        for ln in linhas:
            f.write("\t".join(str(x) for x in ln) + "\n")
    print(f"\n{resolvidas} capa(s) resolvida(s); relatório em {CATALOGO}/capas-retry.tsv")
else:
    print("[dry] nada foi alterado.")
