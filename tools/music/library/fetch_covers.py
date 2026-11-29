"""Substitui as capas da biblioteca por capa quadrada de álbum.

Ordem de preferência (README, seção Capas): Cover Art Archive pelo
``mb.release_group`` do mml; depois Deezer; depois iTunes. Só aceita imagem
quadrada (aspecto 0,8-1,25) com lado >= 500 px.

O grupo de release é escolhido entre os que contêm a gravação do mml:
álbum > single > EP > outros, ignorando coletânea/ao vivo/remix/demo quando
existe alternativa; dentro do tipo, a primeira edição (menor ano).

Uso:
    python fetch_covers.py                # toda a biblioteca
    python fetch_covers.py --limit 5      # amostra
    python fetch_covers.py --only "Coldplay - Viva la vida" [--only ...]
    python fetch_covers.py --force        # refaz mesmo com cache ok
    python fetch_covers.py --dry-run      # só resolve grupos, não baixa

Cache: /home/fulano/Músicas/Dados/biblioteca/cover-fetch.json (retoma de onde parou).
Relatório: Dados/biblioteca/catalogo/capas-busca.tsv.
Backup das capas antigas: /home/fulano/Músicas/Dados/biblioteca/old-covers/<pasta>/<arquivo>.
"""

import argparse
import difflib
import io
import json
import os
import re
import shutil
import sqlite3
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

DEST = Path("/home/fulano/Músicas/Biblioteca")
HARNESS = Path(__file__).resolve().parent  # código e listagens (a mente)
DATA = Path("/home/fulano/Músicas/Dados/biblioteca")  # caches e backups (dados brutos)
DB = Path("/home/fulano/Músicas/Dados/musicbrainz/musicbrainz-20261024-102842.sqlite")
CACHE = DATA / "cover-fetch.json"
REPORT = Path("/home/fulano/Músicas/Dados/biblioteca/catalogo/capas-busca.tsv")
MIND = Path.home() / "Codes/home/Biblioteca/Música/Capas.md"  # listagem/índice (a mente)
MIND_JSON = Path.home() / "Codes/home/Biblioteca/Música/Biblioteca/biblioteca.json"
UA = "mml-covers/1.0 (local library; contact: local user)"
CAAS = 1.1  # Cover Art Archive pede ~1 req/s
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}
MIN_SIDE, MIN_RATIO, MAX_RATIO = 500, 0.8, 1.25
MAX_SIDE = 1400
EXCLUDED_SECONDARY = {1, 6, 7, 10}  # compilação, ao vivo, remix, demo
TYPE_RANK = {1: 0, 2: 1, 3: 2, 4: 3, 5: 4}  # álbum > single > EP > outros

_last_caa = 0.0


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\(.*?\)|\[.*?\]", "", s)
    s = re.sub(r"\b(feat|ft|featuring|with)\b.*$", "", s)
    s = re.sub(r"&", " and ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s[4:] if s.startswith("the ") else s


def comp(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", norm(s))


def get(url: str, timeout: int = 40) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def get_json(url: str):
    return json.loads(get(url).decode("utf-8", "replace"))


def caa_get(url: str) -> bytes | None:
    global _last_caa
    wait = CAAS - (time.time() - _last_caa)
    if wait > 0:
        time.sleep(wait)
    try:
        return get(url)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    finally:
        _last_caa = time.time()


# -- MusicBrainz local dump ------------------------------------------------------------

def load_recording_ids() -> dict[tuple[str, int], str]:
    songs = json.load(open(DATA / "songs.json"))
    return {(s["decade"], s["rank"]): s["gid"] for s in songs if s.get("gid")}


def recording_ids_by_gid(db, gids: set[str]) -> dict[str, int]:
    """Uma varredura só: ``gid -> id interno`` (gid não tem índice no dump)."""
    try:  # chamada repetida na mesma conexão não pode reanexar o banco w
        db.execute("DETACH DATABASE w")
    except sqlite3.OperationalError:
        pass
    db.execute("ATTACH ':memory:' AS w")
    db.execute("CREATE TABLE w.wanted (gid TEXT PRIMARY KEY)")
    db.executemany("INSERT OR IGNORE INTO w.wanted VALUES (?)", [(g,) for g in gids])
    cur = db.execute("SELECT r.gid, r.id FROM recording r JOIN w.wanted w ON w.gid = r.gid")
    out = dict(cur.fetchall())
    cur.close()
    return out


def groups_for_recording(db, rec_id: int) -> list[dict]:
    rows = db.execute(
        "SELECT g.gid, g.name, g.type, m.first_release_year, "
        "       GROUP_CONCAT(s.secondary_type) "
        "FROM track t JOIN medium md ON md.id = t.medium "
        "JOIN release r ON r.id = md.release JOIN release_group g ON g.id = r.release_group "
        "LEFT JOIN release_group_meta m ON m.id = g.id "
        "LEFT JOIN release_group_secondary_type_join s ON s.release_group = g.id "
        "WHERE t.recording = ? GROUP BY g.id", (rec_id,)).fetchall()
    out = []
    for ggid, name, typ, year, sec in rows:
        out.append(dict(gid=ggid, name=name, type=typ, year=year,
                        secondary=[int(x) for x in (sec or "").split(",") if x]))
    return out


def pick_groups(groups: list[dict]) -> list[dict]:
    def key(g):
        return (TYPE_RANK.get(g["type"], 5), g["year"] or 9999, g["gid"])
    clean = [g for g in groups if not (set(g["secondary"]) & EXCLUDED_SECONDARY)]
    if not clean:
        clean = groups
    # primeira edição dentro do tipo: o ano já ordena; grupos sem ano vão para o fim
    clean = sorted(clean, key=key)
    rest = sorted([g for g in groups if g not in clean], key=key)
    return clean + rest


# -- fontes de capa --------------------------------------------------------------------

def from_caa(group_gid: str) -> tuple[bytes | None, str | None]:
    """Capa frontal do grupo direto do CAA (1200 px, 500 px na falta)."""
    for size in ("1200", "500"):
        url = f"https://coverartarchive.org/release-group/{group_gid}/front-{size}"
        try:
            raw = caa_get(url)
        except Exception:
            return None, None
        if raw and validate(raw):
            return raw, url
    return None, None


def caa_json_get(url: str):
    global _last_caa
    wait = CAAS - (time.time() - _last_caa)
    if wait > 0:
        time.sleep(wait)
    try:
        return get_json(url)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    finally:
        _last_caa = time.time()


def from_caa_json(group_gid: str) -> tuple[bytes | None, str | None]:
    """Capa frontal pelo JSON do grupo (thumbnails 1200/500 — mais confiável que /front-N)."""
    try:
        data = caa_json_get(f"https://coverartarchive.org/release-group/{group_gid}")
    except Exception:
        return None, None
    if not data:
        return None, None
    images = [i for i in data.get("images", []) if i.get("approved") is not False]
    fronts = [i for i in images if i.get("front") or "Front" in (i.get("types") or [])]
    for img in fronts or images:
        for key in ("1200", "500"):
            url = (img.get("thumbnails") or {}).get(key)
            if not url:
                continue
            try:
                raw = get(url)
            except Exception:
                continue
            if raw and validate(raw):
                return raw, url
    return None, None


def from_deezer(artist: str, title: str) -> tuple[bytes | None, str | None]:
    q = urllib.parse.urlencode({"q": f"{artist} {title}", "limit": "10"})
    try:
        data = get_json(f"https://api.deezer.com/search?{q}")
    except Exception:
        return None, None
    na, nt = comp(artist), comp(title)
    best, best_score = None, 0.0
    for r in data.get("data", []):
        ra, rt = comp(r.get("artist", {}).get("name")), comp(r.get("title"))
        if not ra or not rt:
            continue
        score = difflib.SequenceMatcher(None, nt, rt).ratio() * 0.6 + \
            difflib.SequenceMatcher(None, na, ra).ratio() * 0.4
        if (nt in rt or rt in nt) and (na in ra or ra in na):
            score += 0.3
        if score > best_score:
            best, best_score = r, score
    if not best or best_score < 0.75:
        return None, None
    url = best.get("album", {}).get("cover_xl")
    if not url:
        return None, None
    try:
        raw = get(url)
    except Exception:
        return None, None
    return (raw, url) if validate(raw) else (None, None)


def from_itunes(artist: str, title: str, countries: list[str]) -> tuple[bytes | None, str | None]:
    cc = "BR" if "BR" in countries else (
        "MX" if any(c in ("MX", "ES", "AR", "CO", "CL", "PE") for c in countries) else "US")
    q = urllib.parse.urlencode({"term": f"{artist} {title}", "media": "music",
                                "entity": "song", "limit": "8", "country": cc})
    try:
        data = get_json(f"https://itunes.apple.com/search?{q}")
    except Exception:
        return None, None
    na, nt = comp(artist), comp(title)
    best, best_score = None, 0.0
    for r in data.get("results", []):
        ra, rt = comp(r.get("artistName")), comp(r.get("trackName"))
        if not ra or not rt:
            continue
        score = difflib.SequenceMatcher(None, nt, rt).ratio() * 0.6 + \
            difflib.SequenceMatcher(None, na, ra).ratio() * 0.4
        if (nt in rt or rt in nt) and (na in ra or ra in na):
            score += 0.3
        if score > best_score:
            best, best_score = r, score
    if not best or best_score < 0.75:
        return None, None
    url = best.get("artworkUrl100") or ""
    for size in ("1200x1200", "600x600"):
        u = re.sub(r"\d+x\d+bb", f"{size}bb", url)
        try:
            raw = get(u)
        except Exception:
            continue
        if validate(raw):
            return raw, u
    return None, None


# -- imagem ----------------------------------------------------------------------------

def measure(raw: bytes) -> tuple[int, int] | None:
    try:
        with Image.open(io.BytesIO(raw)) as im:
            return im.size
    except Exception:
        return None


def validate(raw: bytes) -> bool:
    size = measure(raw)
    if not size:
        return False
    w, h = size
    return min(w, h) >= MIN_SIDE and MIN_RATIO <= w / h <= MAX_RATIO


def as_jpeg(raw: bytes) -> bytes:
    with Image.open(io.BytesIO(raw)) as im:
        im = im.convert("RGB")
        w, h = im.size
        if max(w, h) > MAX_SIDE:
            k = MAX_SIDE / max(w, h)
            im = im.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
        out = io.BytesIO()
        im.save(out, "JPEG", quality=92, optimize=True)
        return out.getvalue()


# -- biblioteca ------------------------------------------------------------------------

def song_entries() -> list[dict]:
    """Uma entrada por música do acervo (biblioteca.json é o norte)."""
    j = json.load(open(MIND_JSON))
    out = []
    for m in j["musicas"]:
        r = m["ranking"]
        out.append({
            "dir": m["karaoke"]["pasta_sdcard"],   # chave de cache / fonte
            "folder": m["pasta"],                  # pasta canônica no destino
            "artist": m["artista"], "title": m["titulo"],
            "country": m["pais"], "countries": m["paises"],
            "match": ({"decade": r["decada"], "rank": r["rank"]}
                      if r["no_mml"] and r["decada"] else None),
        })
    return out


def covers_in(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXT)


def cover_header(txt: Path) -> str | None:
    try:
        text = txt.read_bytes().decode("utf-8-sig", "replace")
    except Exception:
        return None
    m = re.search(r"^#COVER:(.+?)\s*$", text, re.M)
    return m.group(1) if m else None


def set_cover_header(txt: Path, name: str) -> None:
    raw = txt.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig", "replace")
    new, n = re.subn(r"^#COVER:.*?$", f"#COVER:{name}", text, count=1, flags=re.M)
    if not n:
        # sem #COVER: entra logo depois de #TITLE (ou no começo do cabeçalho)
        lines = text.splitlines()
        pos = next((i + 1 for i, ln in enumerate(lines)
                    if ln.upper().startswith("#TITLE")), 0)
        lines.insert(pos, f"#COVER:{name}")
        new = "\n".join(lines) + ("\n" if text.endswith("\n") else "")
    if new != text:
        txt.write_bytes((("﻿" if bom else "") + new).encode("utf-8"))


def resolve_gid(entry: dict, rec_ids: dict, mb) -> tuple[str | None, str]:
    m = entry.get("match") or {}
    gid = rec_ids.get((m.get("decade"), m.get("rank")))
    if gid:
        return gid, "songs.json"
    info = mb.recording_info(entry["artist"], entry["title"])
    return (info["recording"], "dump") if info else (None, "sem match")


def write_mind(cache: dict) -> None:
    """Índice de proveniência das capas na biblioteca-mente (home)."""
    rows = sorted(cache.values(), key=lambda r: (r.get("folder") or "").lower())
    ok = [r for r in rows if r.get("status") == "ok"]
    by_src = {}
    for r in ok:
        by_src[r.get("source")] = by_src.get(r.get("source"), 0) + 1
    out = [
        "# Capas da biblioteca de música",
        "",
        f"Índice de proveniência das capas, gerado por "
        f"`tools/music/library/fetch_covers.py` em {time.strftime('%d/%m/%Y %H:%M')}.",
        "As imagens ficam na biblioteca de mídia, em "
        "`/home/fulano/Músicas/Biblioteca/<pasta>/<pasta>.jpg`.",
        "",
        "Ordem de fonte: Cover Art Archive (release group do MusicBrainz: álbum > single > EP,",
        "primeira edição; coletânea/ao vivo/remix/demo só na falta de alternativa), depois",
        "Deezer e iTunes. Critério: capa quadrada (aspecto 0,8–1,25) com lado ≥ 500 px.",
        "",
        f"Total com capa: {len(ok)}"
        + (f" — " + ", ".join(f"{k}: {v}" for k, v in sorted(by_src.items())) if by_src else ""),
        "",
        "| pasta | fonte | link | resolução | álbum/grupo (ano) |",
        "|---|---|---|---|---|",
    ]
    for r in ok:
        group = ""
        if r.get("source") == "caa" and r.get("group_name"):
            group = str(r["group_name"])
            if r.get("group_year"):
                group += f" ({r['group_year']})"
        link = r.get("url") or ""
        out.append(f"| {r.get('folder','')} | {r.get('source','')} | {link} | "
                   f"{r.get('px','')} | {group} |")
    MIND.parent.mkdir(parents=True, exist_ok=True)
    MIND.write_text("\n".join(out) + "\n", encoding="utf-8")


def px_of(rec: dict) -> tuple[int, int]:
    try:
        a, b = (rec.get("px") or "0x0").split("x")
        return int(a), int(b)
    except ValueError:
        return 0, 0


def upgrade_lowres(cache: dict) -> int:
    """Refaz pelo JSON do CAA as capas que saíram abaixo de 1000 px, quando há 1200."""
    n = 0
    for folder_name, rec in sorted(cache.items()):
        if rec.get("status") != "ok" or rec.get("source") != "caa" or not rec.get("group"):
            continue
        w, h = px_of(rec)
        if min(w, h) >= 1000:
            continue
        raw, url = from_caa_json(rec["group"])
        size = measure(raw) if raw else None
        if not size or min(size) <= min(w, h):
            continue
        folder = DEST / (rec.get("folder") or folder_name)
        name = f"{folder.name}.jpg"
        jpeg = as_jpeg(raw)
        tmp = folder / (name + ".tmp")
        tmp.write_bytes(jpeg)
        tmp.replace(folder / name)
        txt = next(iter(sorted(folder.glob("*.txt"))), None)
        if txt:
            set_cover_header(txt, name)
        rec.update(url=url, px="x".join(map(str, measure(jpeg) or (0, 0))),
                   note="refeita em 1200 (JSON do CAA)")
        n += 1
        print(f"upgrade {folder_name}: {w}x{h} -> {rec['px']}", flush=True)
    return n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", action="append", default=[])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--upgrade-lowres", action="store_true")
    args = ap.parse_args()

    sys.path.insert(0, "/home/user/Codes/my-music-library/src")
    from my_music_library.services.mblocal import MusicBrainzLocal

    rec_ids = load_recording_ids()
    entries = [e for e in song_entries()
               if not args.only or e["dir"] in set(args.only) or e["folder"] in set(args.only)]
    if args.limit:
        entries = entries[:args.limit]
    cache = json.load(open(CACHE)) if CACHE.exists() else {}
    if args.upgrade_lowres:
        n = upgrade_lowres(cache)
        json.dump(cache, open(CACHE, "w"), ensure_ascii=False, indent=1)
        write_mind(cache)
        print(f"capas melhoradas: {n}")
        return 0
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    mb = MusicBrainzLocal(DB)
    old_root = DATA / "old-covers"
    rows = []
    done = skipped = failed = 0

    resolved = []
    for e in entries:
        gid, gid_src = resolve_gid(e, rec_ids, mb)
        resolved.append((e, gid, gid_src))
    rec_index = recording_ids_by_gid(db, {g for _, g, _ in resolved if g})
    groups_cache: dict[str, list[dict]] = {}

    for i, (entry, gid, gid_src) in enumerate(resolved, 1):
        folder = DEST / entry["folder"]
        prev = cache.get(entry["dir"]) or {}
        if prev.get("status") == "ok" and not args.force:
            prev["folder"] = entry["folder"]
            skipped += 1
            rows.append(prev)
            continue
        if gid and gid not in groups_cache:
            groups_cache[gid] = (pick_groups(groups_for_recording(db, rec_index[gid]))
                                 if gid in rec_index else [])
        groups = groups_cache.get(gid, []) if gid else []
        result = dict(folder=entry["folder"], artist=entry["artist"], title=entry["title"],
                      recording=gid, gid_source=gid_src,
                      group=groups[0]["gid"] if groups else None,
                      group_name=groups[0]["name"] if groups else None,
                      group_year=groups[0]["year"] if groups else None,
                      secondary=groups[0]["secondary"] if groups else None,
                      source=None, url=None, px=None, old_px=None, status="no-group",
                      note="")
        current = covers_in(folder)
        if current:
            result["old_px"] = "x".join(map(str, measure(current[0].read_bytes()) or (0, 0)))
        if args.dry_run:
            result["status"] = "dry-run" if groups else "no-group"
            cache[entry["dir"]] = result
            rows.append(result)
            print(f"{i}/{len(entries)} {entry['dir']}: {result['group_name']} "
                  f"({result['group_year']}, sec={result['secondary']})")
            continue

        raw, url = None, None
        for g in groups:
            raw, url = from_caa(g["gid"])
            if raw:
                result.update(group=g["gid"], group_name=g["name"], group_year=g["year"],
                              secondary=g["secondary"], source="caa", url=url)
                break
        if raw is None:
            raw, url = from_deezer(entry["artist"], entry["title"])
            if raw:
                result.update(source="deezer", url=url)
        if raw is None:
            countries = entry.get("countries") or ([entry["country"]] if entry.get("country") else [])
            raw, url = from_itunes(entry["artist"], entry["title"], countries)
            if raw:
                result.update(source="itunes", url=url)
        if raw is None:
            result["status"] = "failed"
            failed += 1
            cache[entry["dir"]] = result
            rows.append(result)
            print(f"{i}/{len(entries)} FALHOU {entry['dir']}", flush=True)
            continue

        old_size = measure(current[0].read_bytes()) if current else None
        new_size = measure(raw)
        if (old_size and new_size and MIN_RATIO <= old_size[0] / old_size[1] <= MAX_RATIO
                and min(old_size) >= MIN_SIDE and min(old_size) >= min(new_size)):
            # já era capa quadrada maior: não degrada
            result.update(status="ok", source="atual", url=None,
                          px="x".join(map(str, old_size)),
                          note="capa anterior mantida (quadrada e maior)")
            cache[entry["dir"]] = result
            rows.append(result)
            print(f"{i}/{len(entries)} {entry['dir']}: mantida {result['px']}", flush=True)
            continue

        # nome canônico da capa: <pasta>.jpg (o #COVER é reescrito)
        txt = next(iter(sorted(folder.glob("*.txt"))), None)
        name = f"{folder.name}.jpg"
        # backup de todas as capas antigas, fora da pasta da música
        bak = old_root / folder.name
        for p in current:
            bak.mkdir(parents=True, exist_ok=True)
            if not (bak / p.name).exists():
                shutil.copy2(p, bak / p.name)
            if p.name != name:
                p.unlink()
        target = folder / name
        tmp = folder / (name + ".tmp")
        jpeg = as_jpeg(raw)
        tmp.write_bytes(jpeg)
        tmp.replace(target)
        if txt:
            set_cover_header(txt, name)
        result.update(status="ok", px="x".join(map(str, measure(jpeg) or (0, 0))))
        cache[entry["dir"]] = result
        rows.append(result)
        done += 1
        if done % 10 == 0:
            json.dump(cache, open(CACHE, "w"), ensure_ascii=False, indent=1)
        print(f"{i}/{len(entries)} {entry['dir']}: {result['source']} {result['px']} "
              f"(era {result['old_px']})", flush=True)

    json.dump(cache, open(CACHE, "w"), ensure_ascii=False, indent=1)
    cols = ["folder", "artist", "title", "recording", "gid_source", "group", "group_name",
            "group_year", "secondary", "source", "px", "old_px", "status", "note"]
    with open(REPORT, "w") as f:
        f.write("\t".join(cols) + "\n")
        for r in rows:
            f.write("\t".join("" if r.get(c) is None else str(r.get(c)) for c in cols) + "\n")
    write_mind(cache)
    print(f"\nok {done} | pulados {skipped} | falhas {failed} | total {len(entries)}")
    print(f"relatório: {REPORT}")
    print(f"índice na mente: {MIND}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
