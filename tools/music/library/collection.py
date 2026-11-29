#!/usr/bin/env python3
"""Monta o acervo completo: biblioteca.json + pastas canônicas sem áudio.

A biblioteca guarda **capa + chart/letra** de toda música que existe no
UltraStar. O áudio de karaokê fica só no sdcard; o áudio original ainda não
existe na biblioteca.

- toda pasta do UltraStar vira uma entrada, casada ou não com o mml;
- casada com o mml → nome canônico `{artista} - {título}`; as duplicatas são
  juntadas (o chart secundário vai para `Dados/biblioteca/catalogo/descartados/`);
- não casada → nome da pasta do UltraStar (bucket `fora do mml`);
- copia chart + uma capa, sem áudio;
- reescreve o cabeçalho do chart (metadados do mml quando há casamento);
- escreve `biblioteca.json` na raiz da biblioteca-mente, com o status de
  ranking de cada música (inclusive `fora do mml`) e os flags de karaokê/capa.

Uso:
    python3 collection.py            # dry-run: mostra o plano, não altera nada
    python3 collection.py --apply    # aplica renomes, cópias e escreve o JSON
    python3 collection.py --json-only [--apply]  # só regrava o JSON
"""
import collections
import glob
import json
import os
import re
import shutil
import sys
import unicodedata
from pathlib import Path

DEST = Path("/home/fulano/Músicas/Biblioteca")
AUDIO = Path("/home/fulano/Músicas/Audio")
BASE = Path("/home/user/Codes/home/Biblioteca/Música/Biblioteca")
DATA = Path("/home/fulano/Músicas/Dados/biblioteca")
CAT = DATA / "catalogo"
RANKING = BASE / "ranking.json"
LINKS = Path("/home/fulano/Músicas/Dados/spotdl/links.json")
SRC = Path("/run/media/desktop/ROMS/ultrastar-songs")
OUT = BASE / "biblioteca.json"
MAP = DATA / "mapa-pastas.json"
PRIMARIAS = DATA / "primarias.json"
PREV = json.load(open(PRIMARIAS)) if PRIMARIAS.exists() else {}
APPLY = "--apply" in sys.argv
JSON_ONLY = "--json-only" in sys.argv

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
AUDIO_EXT = {".mp3", ".ogg", ".opus", ".wav", ".m4a", ".flac", ".ape", ".alac"}
CAPA_ALTA = 1000  # lado mínimo (px) para a capa contar como alta resolução


# ---------------- normalização ----------------
def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\(.*?\)|\[.*?\]", "", s)
    s = re.sub(r"\b(feat|ft|featuring|with)\b.*$", "", s)
    s = re.sub(r"&", " and ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s[4:] if s.startswith("the ") else s


def comp(s):
    return re.sub(r"[^a-z0-9]", "", norm(s))


def safe_name(n):
    n = re.sub(r"[/\\]+", "-", n)
    n = re.sub(r"[\x00-\x1f]", "", n)
    return n.strip().strip(".").strip()


# ---------------- mml ----------------
mml = {}
for x in json.load(open(RANKING))["songs"]:
    cand = {"decade": f"Anos {x['decade']}", "x": x}
    for k in ((norm(x.get("artist")), norm(x.get("title"))),
              (comp(x.get("artist")), comp(x.get("title")))):
        if k not in mml or (x.get("decade_rank") or 10**9) < (mml[k]["x"].get("decade_rank") or 10**9):
            mml[k] = cand


def mml_entry(s):
    m = s.get("match")
    if m:
        e = mml.get((norm(m.get("anmar")), norm(m.get("tmar")))) or \
            mml.get((comp(m.get("anmar")), comp(m.get("tmar"))))
        if e:
            return e
    return mml.get((s["na"], s["nt"])) or mml.get((s["ca"], s["ct"]))


# ---------------- gênero / idioma ----------------
GENRE_RULES = [
    ("metal", "Metal"), ("punk", "Punk"), ("hip hop", "Hip-Hop/Rap"), ("rap", "Hip-Hop/Rap"),
    ("sertanejo", "Sertanejo"), ("mpb", "MPB"), ("bossa", "MPB"), ("samba", "Samba/Pagode"),
    ("pagode", "Samba/Pagode"), ("choro", "Samba/Pagode"), ("reggae", "Reggae"),
    ("gospel", "Gospel"), ("christian", "Gospel"), ("country", "Country"), ("folk", "Folk"),
    ("jazz", "Jazz"), ("blues", "Blues"), ("reggaeton", "Latin"), ("salsa", "Latin"),
    ("bachata", "Latin"), ("cumbia", "Latin"), ("latin", "Latin"),
    ("r&b", "R&B/Soul"), ("soul", "R&B/Soul"), ("funk", "Funk"), ("disco", "Disco/Dance"),
    ("house", "Eletrônico/Dance"), ("techno", "Eletrônico/Dance"), ("electronic", "Eletrônico/Dance"),
    ("edm", "Eletrônico/Dance"), ("dance", "Eletrônico/Dance"), ("synth", "Eletrônico/Dance"),
    ("rock", "Rock"), ("pop", "Pop"), ("infantil", "Infantil/Trilha"), ("soundtrack", "Infantil/Trilha"),
    ("anime", "Infantil/Trilha"), ("musical", "Infantil/Trilha"),
]


def broad_genre(mb_genres, chart_genre):
    for g in list(mb_genres or []) + ([chart_genre] if chart_genre else []):
        gl = (g or "").lower()
        if not gl or gl in ("none", "other", "slow"):
            continue
        for key, val in GENRE_RULES:
            if key in gl:
                return val
    return "Outros"


LANGN = {"english": "Inglês", "inglês": "Inglês", "portuguese": "Português", "portugues": "Português",
         "português": "Português", "potuguese": "Português", "portuguee": "Português",
         "spanish": "Espanhol", "español": "Espanhol", "espanol": "Espanhol",
         "german": "Alemão", "deutsch": "Alemão", "japanese": "Japonês", "korean": "Coreano",
         "french": "Francês", "italian": "Italiano", "polish": "Polonês", "dutch": "Holandês",
         "finnish": "Finlandês", "norwegian": "Norueguês", "swedish": "Sueco",
         "estonian": "Estoniano", "ukrainian": "Ucraniano", "russian": "Russo"}
COUNTRY_LANG = {"BR": "Português", "PT": "Português", "US": "Inglês", "GB": "Inglês", "AU": "Inglês",
                "CA": "Inglês", "IE": "Inglês", "NZ": "Inglês", "ES": "Espanhol", "MX": "Espanhol",
                "AR": "Espanhol", "CL": "Espanhol", "CO": "Espanhol", "PE": "Espanhol", "UY": "Espanhol",
                "DE": "Alemão", "AT": "Alemão", "FR": "Francês", "IT": "Italiano", "SE": "Sueco",
                "NO": "Norueguês", "DK": "Dinamarquês", "FI": "Finlandês", "NL": "Holandês",
                "PL": "Polonês", "RU": "Russo", "UA": "Ucraniano", "JP": "Japonês", "KR": "Coreano"}
PT = set("a o e de que do da em um uma para com nao não os as dos das se na me te ele ela "
         "voce você eu amor coracao coração dia noite sempre nunca tudo nada".split())
EN = set("the a an and of to in on you i me my we he she it is are was were ".split() +
         "love cry gone last one more time tonight heart".split())
ES = set("el la los las un una de del en con sin que se mi tu su usted ella baila sola vida amor "
         "corazon corazón me llevo llevó".split())


def title_lang(title):
    toks = re.findall(r"[a-záéíóúâêôãõçñ]+", (title or "").lower())
    p = sum(t in PT for t in toks)
    e = sum(t in EN for t in toks)
    s = sum(t in ES for t in toks)
    if e >= 2 and e > p and e > s:
        return "Inglês"
    if s >= 2 and s > p and s > e:
        return "Espanhol"
    return None


def norm_lang(v):
    if not v:
        return ""
    for part in re.split(r"[,/;]", v):
        k = part.strip().lower()
        if k in LANGN:
            return LANGN[k]
    return v.strip()


def fix_language(chart_lang, title, countries, side):
    cl = norm_lang(chart_lang)
    c0 = (countries or [""])[0]
    br = c0 == "BR" or side == "national"
    tl = title_lang(title)
    if br:
        if cl == "Espanhol" and tl != "Português":
            return cl
        if tl == "Inglês":
            return "Inglês"
        return "Português"
    if cl:
        return cl
    return COUNTRY_LANG.get(c0, "Inglês")


# ---------------- chart ----------------
MANAGED = {"ARTIST", "TITLE", "YEAR", "COUNTRY", "SIDE", "GENRE", "LANGUAGE", "COVER"}


def read_chart(path):
    raw = open(path, "rb").read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    return raw.decode("utf-8-sig", "replace"), bom


def parse_header(text):
    h = {}
    for line in text.splitlines():
        if not line.startswith("#"):
            break
        i = line.find(":")
        if i > 1:
            h[line[1:i].strip().upper()] = line[i + 1:].strip()
    return h


def rewrite_chart(text, new):
    lines = text.splitlines(keepends=True)
    out, seen = [], set()
    for line in lines:
        body = line.rstrip("\r\n")
        nl = line[len(body):] or "\n"
        if not body.startswith("#"):
            out.append(line)
            continue
        i = body.find(":")
        key = body[1:i].strip().upper() if i > 1 else ""
        if key not in MANAGED:
            out.append(line)
            continue
        seen.add(key)
        val = new.get(key)
        if val is None or val == "":
            out.append(line)
        else:
            out.append(f"#{key}:{val}{nl}")
    insert = []
    for k in ("ARTIST", "TITLE", "YEAR", "COUNTRY", "SIDE", "GENRE", "LANGUAGE", "COVER"):
        if k not in seen and new.get(k):
            insert.append(f"#{k}:{new[k]}\n")
    pos = 0
    while pos < len(out) and out[pos].startswith("#"):
        pos += 1
    return "".join(out[:pos] + insert + out[pos:])


def chart_in(folder):
    if not os.path.isdir(folder):
        return ""
    txts = sorted(f for f in os.listdir(folder) if f.lower().endswith(".txt"))
    return txts[0] if txts else ""


def images_in(folder):
    if not os.path.isdir(folder):
        return []
    return sorted(f for f in os.listdir(folder) if os.path.splitext(f)[1].lower() in IMG_EXT)


def image_px(path):
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size
    except Exception:
        return (0, 0)


# ---------------- dados ----------------
songs = json.load(open(DATA / "ultrastar2.json"))
covers_meta = {r["dir"]: r for r in json.load(open(DATA / "covers.json"))}
audio_meta = json.load(open(DATA / "audio_meta.json"))
lfm = json.load(open(DATA / "lfm_unmatched.json")) if (DATA / "lfm_unmatched.json").exists() else {}
cover_fetch = json.load(open(DATA / "cover-fetch.json")) if (DATA / "cover-fetch.json").exists() else {}
links_meta = (json.load(open(LINKS, encoding="utf-8")).get("musicas") or {}) if LINKS.exists() else {}

present = {p.name for p in DEST.iterdir() if p.is_dir() and not p.name.startswith("_")}


def cover_of_source(dirname):
    """Melhor capa disponível na pasta do UltraStar (chart manda)."""
    p = SRC / dirname
    if not p.is_dir():
        return ""
    imgs = images_in(p)
    if not imgs:
        return ""
    txt = chart_in(p)
    if txt:
        cov = parse_header(read_chart(p / txt)[0]).get("COVER")
        if cov in imgs:
            return cov
    meta = covers_meta.get(dirname) or {}
    if meta.get("cover") in imgs:
        return meta["cover"]
    return max(imgs, key=lambda f: (image_px(p / f)[0] * image_px(p / f)[1], os.path.getsize(p / f)))


def cover_quality(dirname):
    """(quadrada, lado_min, área) da capa da fonte, para escolher a primária."""
    cov = cover_of_source(dirname)
    if not cov:
        return (False, 0, 0)
    w, h = image_px(SRC / dirname / cov)
    if not w or not h:
        return (False, 0, 0)
    return (0.8 <= w / h <= 1.25 and min(w, h) >= 500, min(w, h), w * h)


def source_audio(dirname):
    """Áudio que o chart da fonte manda tocar (não o primeiro da pasta)."""
    p = SRC / dirname
    if not p.is_dir():
        return ""
    arquivos = os.listdir(p)
    txt = chart_in(p)
    if txt:
        h = parse_header(read_chart(p / txt)[0])
        ref = h.get("MP3") or h.get("AUDIO") or ""
        if ref in arquivos:
            return ref
        ci = {f.lower(): f for f in arquivos}
        if ref and ref.lower() in ci:
            return ci[ref.lower()]
    return next((f for f in arquivos if os.path.splitext(f)[1].lower() in AUDIO_EXT), "")


def chart_lines(dirname):
    p = SRC / dirname
    txt = chart_in(p)
    if not txt:
        return 0
    try:
        return sum(1 for ln in open(p / txt, encoding="utf-8-sig", errors="replace")
                   if ln.strip() and not ln.startswith("#"))
    except Exception:
        return 0


# ---------------- áudio original (árvore do spotdl) ----------------
def indice_audio():
    """Indexa `/home/fulano/Músicas/Audio`: artista → músicas e arquivos irmãos."""
    indice = collections.defaultdict(list)
    if not AUDIO.is_dir():
        return indice
    for caminho in sorted(AUDIO.rglob("*")):
        if not caminho.is_file() or caminho.suffix.lower() not in AUDIO_EXT:
            continue
        irmaos = {}
        for irmao in caminho.parent.iterdir():
            if irmao.is_file() and irmao.stem == caminho.stem:
                irmaos.setdefault(irmao.suffix.lower(), irmao)
        indice[comp(caminho.relative_to(AUDIO).parts[0])].append({
            "titulo": caminho.stem, "audio": caminho, "irmaos": irmaos,
        })
    return indice


def _sem_sufixo(titulo):
    """Título sem sufixo de versão: `X - Remastered 2015` → `X`."""
    return re.split(r"\s+[-–—]\s+", titulo, maxsplit=1)[0]


def achar_audio(artista, titulo, indice):
    """Música da árvore de áudio que corresponde a este artista/título."""
    alvo = comp(artista)
    candidatos = list(indice.get(alvo, []))
    if not candidatos:
        for chave, lista in indice.items():
            if alvo and (alvo in chave or chave in alvo):
                candidatos += lista
    titulos = {comp(titulo), comp(_sem_sufixo(titulo))}
    for c in candidatos:
        do_arquivo = {comp(c["titulo"]), comp(_sem_sufixo(c["titulo"]))}
        if titulos & do_arquivo:
            return c
    return None


rows = []
for s in songs:
    e = mml_entry(s)
    if e:
        x = e["x"]
        pasta = safe_name(f"{x.get('artist') or s['artist']} - {x.get('title') or s['title']}")
        countries = x.get("countries") or ([x["country"]] if x.get("country") else [])
        side = x.get("side") or ""
        artist = x.get("artist") or s["artist"]
        title = x.get("title") or s["title"]
        year = x.get("year") or s.get("year") or ""
        genre = broad_genre((x.get("mb") or {}).get("genres") or [], s.get("genre"))
        language = fix_language(s.get("language"), title, countries, side)
        m = s.get("match") or {}
        bucket = "título incerto" if s.get("tier") == "TÍTULO (artista incerto)" else \
            ("biblioteca (curada)" if x.get("curated") else "cauda longa")
        ranking = {
            "no_mml": True,
            "fora_do_mml": False,
            "bucket": bucket,
            "decada": e["decade"],
            "rank": m.get("rank") or x.get("decade_rank"),
            "curada": bool(x.get("curated")),
            "score": x.get("score"),
            "match": s.get("tier"),
            "mb_release_group": (x.get("mb") or {}).get("release_group"),
            "mb_recording": (x.get("mb") or {}).get("recording"),
        }
    else:
        pasta = safe_name(s["dir"])
        countries = [c for c in (s.get("country") or "").split(",") if c]
        side = ""
        artist, title = s["artist"], s["title"]
        year = s.get("year") or ""
        genre = broad_genre([], s.get("genre"))
        language = norm_lang(s.get("language"))
        ranking = {"no_mml": False, "fora_do_mml": True, "bucket": "fora do mml",
                   "decada": None, "rank": None, "curada": False, "score": None,
                   "match": None, "mb_release_group": None, "mb_recording": None}
    try:
        year = int(year)
    except (TypeError, ValueError):
        pass
    rows.append({
        "pasta": pasta, "fonte": s["dir"], "artist": artist, "title": title,
        "year": year, "countries": countries, "side": side, "genre": genre,
        "language": language, "ranking": ranking, "chart_genre": s.get("genre"),
        "origin": s.get("origin") or "",
    })

# agrupa pelo nome final; escolhe a primária
by = collections.defaultdict(list)
for r in rows:
    by[r["pasta"]].append(r)


def primary_key(r):
    return (r["fonte"] == PREV.get(r["pasta"]),
            (DEST / r["pasta"]).is_dir() or r["fonte"] in present,
            cover_quality(r["fonte"]), chart_lines(r["fonte"]), r["fonte"])


groups = []
for pasta, group in sorted(by.items()):
    group = sorted(group, key=primary_key, reverse=True)
    groups.append((pasta, group[0], group[1:]))

# plano
plan_rename = []
plan_dup = []
plan_new = []
for pasta, pri, rest in groups:
    if pri["fonte"] in present and pri["fonte"] != pasta:
        plan_rename.append((pri["fonte"], pasta))
    elif pasta not in present:
        plan_new.append(pasta)
    for r in rest:
        if r["fonte"] in present and r["fonte"] != pasta:
            plan_dup.append(r["fonte"])

print(f"charts: {len(songs)}  músicas finais: {len(groups)}")
print(f"  renomear: {len(plan_rename)}   duplicatas a juntar: {len(plan_dup)}   novas: {len(plan_new)}")
print(f"  por bucket: {dict(collections.Counter(p['ranking']['bucket'] for _, p, _ in groups))}")
for old, new in plan_rename[:8]:
    print(f"    {old!r}  ->  {new!r}")
if plan_dup:
    print("  duplicatas:", plan_dup[:8])

if not APPLY and not JSON_ONLY:
    print("\n[dry] nada foi alterado. Rode com --apply.")
    sys.exit(0)

# ---------------- aplicação ----------------
if not JSON_ONLY:
    if plan_dup:
        (CAT / "descartados").mkdir(parents=True, exist_ok=True)
    for old in plan_dup:
        src = DEST / old
        dst = CAT / "descartados" / old
        if src.is_dir() and not dst.exists():
            shutil.move(str(src), str(dst))
    for old, new in plan_rename:
        src, dst = DEST / old, DEST / new
        if src.is_dir() and src != dst:
            if not dst.exists():
                os.rename(src, dst)
            else:
                # alvo já existe (colisão inesperada): junta o que falta e remove
                for f in src.iterdir():
                    if not (dst / f.name).exists():
                        shutil.move(str(f), str(dst / f.name))
                src.rmdir()

    for pasta, pri, rest in groups:
        folder = DEST / pasta
        folder.mkdir(parents=True, exist_ok=True)
        src_dir = SRC / pri["fonte"]
        src_txt = chart_in(src_dir)
        # chart: copia o da fonte só se a pasta não tiver um
        if not chart_in(folder) and src_txt:
            shutil.copy2(src_dir / src_txt, folder / f"{pasta}.txt")
        # capa: mantém a que já está; senão copia a melhor da fonte
        imgs = images_in(folder)
        if not imgs:
            cov = cover_of_source(pri["fonte"])
            if cov:
                ext = os.path.splitext(cov)[1].lower()
                shutil.copy2(src_dir / cov, folder / f"{pasta}{ext}")
                imgs = [f"{pasta}{ext}"]
        # nome canônico da capa e uma capa só
        if imgs:
            cov = imgs[0]
            # prioriza a capa que o chart já cita, se existir
            txt = chart_in(folder)
            if txt:
                cited = parse_header(read_chart(folder / txt)[0]).get("COVER")
                if cited in imgs:
                    cov = cited
            target = folder / f"{pasta}{os.path.splitext(cov)[1].lower()}"
            if (folder / cov) != target:
                if target.exists():
                    (folder / cov).unlink()
                else:
                    os.rename(folder / cov, target)
            for extra in images_in(folder):
                if extra != target.name:
                    bak = DATA / "old-covers" / pasta
                    bak.mkdir(parents=True, exist_ok=True)
                    if not (bak / extra).exists():
                        shutil.copy2(folder / extra, bak / extra)
                    (folder / extra).unlink()

        # reescreve o chart com o cabeçalho canônico
        txt = chart_in(folder)
        if txt:
            # se o chart não tem o nome canônico, renomeia
            want = f"{pasta}.txt"
            if txt != want:
                os.rename(folder / txt, folder / want)
                txt = want
            text, bom = read_chart(folder / txt)
            new = {"COVER": f"{pasta}{os.path.splitext(images_in(folder)[0])[1].lower()}"
                   if images_in(folder) else ""}
            if not pri["ranking"]["fora_do_mml"]:
                new.update({
                    "ARTIST": pri["artist"], "TITLE": pri["title"],
                    "YEAR": str(pri["year"]) if pri["year"] else "",
                    "COUNTRY": ",".join(pri["countries"]),
                    "SIDE": pri["side"], "GENRE": pri["genre"], "LANGUAGE": pri["language"],
                })
            out = rewrite_chart(text, new)
            with open(folder / txt, "w", encoding="utf-8-sig" if bom else "utf-8", newline="") as f:
                f.write(out)

    json.dump({r["fonte"]: p for p, pri, rest in groups for r in [pri] + rest},
              open(MAP, "w"), ensure_ascii=False, indent=1)
    json.dump({p: pri["fonte"] for p, pri, rest in groups},
              open(PRIMARIAS, "w"), ensure_ascii=False, indent=1)

# ---------------- JSON ----------------
# Tracks recorded in the previous biblioteca.json. Only the origin and the
# "original recording" flag are kept from it; file existence always comes from disk.
PREV_FAIXAS = {}
if OUT.exists():
    try:
        PREV_FAIXAS = {m["pasta"]: m.get("faixas") or {}
                       for m in json.load(open(OUT, encoding="utf-8")).get("musicas", [])}
    except (OSError, ValueError, KeyError):
        PREV_FAIXAS = {}


def faixas_de(pasta, folder, karaoke_audio=""):
    """Full, instrumental and vocals files of one song (listening/karaoke split).

    The original karaoke audio (the mp3 the UltraStar chart cites, no vocals) is the
    instrumental when there is no `<pasta>.instrumental.opus`; it keeps its own name
    so the chart still resolves it, and `origem` says it came from the karaoke.
    """
    previous = PREV_FAIXAS.get(pasta) or {}
    tracks = {}
    for key, filename in (("completo", f"{pasta}.opus"),
                          ("instrumental", f"{pasta}.instrumental.opus"),
                          ("vocals", f"{pasta}.vocals.opus")):
        exists = (folder / filename).is_file()
        old = previous.get(key) or {}
        origem = old.get("origem") if exists else None
        if key == "instrumental" and not exists and karaoke_audio \
                and (folder / karaoke_audio).is_file():
            exists, filename, origem = True, karaoke_audio, "karaokê original"
        tracks[key] = {
            "existe": exists,
            "arquivo": filename if exists else "",
            "origem": origem,
            "gravacao_original": old.get("gravacao_original") if exists else None,
        }
    return tracks


indice_arvore = indice_audio()
musicas = []
for pasta, pri, rest in groups:
    folder = DEST / pasta
    imgs = images_in(folder)
    cov = imgs[0] if imgs else ""
    px = image_px(folder / cov) if cov else (0, 0)
    quadrada = bool(px[0] and 0.8 <= px[0] / px[1] <= 1.25)
    alta_resolucao = bool(px[0] and px[1] and min(px) >= CAPA_ALTA)
    chart = chart_in(folder)
    linhas = 0
    if chart:
        try:
            linhas = sum(1 for ln in open(folder / chart, encoding="utf-8-sig", errors="replace")
                         if ln.strip() and not ln.startswith("#"))
        except Exception:
            pass
    a = audio_meta.get(pri["fonte"]) or {}
    listeners = (lfm.get(pri["fonte"]) or {}).get("listeners")

    achado = achar_audio(pri["artist"], pri["title"], indice_arvore)
    audio_original = {"existe": False, "arquivo": "", "formato": "",
                      "nota": "ainda não baixado"}
    letra = {"existe": False, "arquivo": "", "formato": "",
             "sincronizada": False, "origem": None}
    cdg = {"existe": False, "arquivo": ""}
    if achado:
        audio = achado["audio"]
        audio_original = {
            "existe": True,
            "arquivo": str(audio.relative_to(AUDIO)),
            "formato": audio.suffix.lower().lstrip("."),
        }
        for ext, sincronizada in ((".lrc", True), (".txt", False)):
            if ext in achado["irmaos"]:
                letra = {
                    "existe": True,
                    "arquivo": str(achado["irmaos"][ext].relative_to(AUDIO)),
                    "formato": ext.lstrip("."),
                    "sincronizada": sincronizada,
                    "origem": "lrclib",
                }
                break
        if ".cdg" in achado["irmaos"]:
            cdg = {"existe": True, "arquivo": str(achado["irmaos"][".cdg"].relative_to(AUDIO))}
    # CDG também pode estar na pasta do UltraStar (karaokê original)
    if not cdg["existe"]:
        achado_cdg = next(iter(sorted((SRC / pri["fonte"]).glob("*.cdg"))), None)
        if achado_cdg:
            cdg = {"existe": True, "arquivo": f"sdcard/{pri['fonte']}/{achado_cdg.name}"}

    faltando = [nome for nome, ok in (
        ("capa_alta", alta_resolucao),
        ("audio", audio_original["existe"]),
        ("ultrastar", bool(chart)),
        ("letra", letra["existe"]),
    ) if not ok]

    link = links_meta.get(pasta) or {}

    musicas.append({
        "pasta": pasta,
        "artista": pri["artist"],
        "titulo": pri["title"],
        "ano": pri["year"],
        "pais": pri["countries"][0] if pri["countries"] else "",
        "paises": pri["countries"],
        "lado": pri["side"],
        "genero": pri["genre"],
        "idioma": pri["language"],
        "origem_ultrastar": pri["origin"],
        "ranking": pri["ranking"],
        "karaoke": {
            "existe": True,
            "onde": "sdcard",
            "pasta_sdcard": pri["fonte"],
            "fontes": [pri["fonte"]] + [r["fonte"] for r in rest],
            "audio": source_audio(pri["fonte"]),
            "duracao_s": round(a["duration"], 1) if a.get("duration") else None,
            "bitrate_kbps": round(a["bit_rate"] / 1000) if a.get("bit_rate") else None,
        },
        "capa": {
            "existe": bool(cov),
            "arquivo": cov,
            "px": f"{px[0]}x{px[1]}" if px[0] else "",
            "quadrada": quadrada,
            "alta_resolucao": alta_resolucao,
            "fonte": ((cover_fetch.get(pri["fonte"]) or {}).get("source")
                      or ("ultrastar" if (cover_fetch.get(pri["fonte"]) or {}).get("status") == "failed"
                          or not quadrada else "atual")),
            "url": (cover_fetch.get(pri["fonte"]) or {}).get("url"),
        },
        "ultrastar": {"existe": bool(chart), "arquivo": chart, "linhas": linhas},
        "letra": letra,
        "audio_original": audio_original,
        "cdg": cdg,
        "faixas": faixas_de(pasta, folder, source_audio(pri["fonte"])),
        "completude": {"completa": not faltando, "faltando": faltando},
        "links": {
            "spotify": link.get("spotify") or "",
            "youtube_music": link.get("youtube_music") or "",
            "youtube_clip": link.get("youtube_clip") or "",
            "youtube_clip_titulo": link.get("youtube_clip_titulo") or "",
            "youtube_clip_canal": link.get("youtube_clip_canal") or "",
        },
        "lastfm_listeners": listeners,
    })

bucket = collections.Counter(m["ranking"]["bucket"] for m in musicas)
out = {
    "gerado_em": __import__("time").strftime("%Y-%m-%dT%H:%M:%S"),
    "norte": True,
    "fonte": {
        "biblioteca": str(DEST),
        "audio": str(AUDIO),
        "ultrastar": str(SRC),
        "ranking": str(RANKING),
    },
    "criterios": {
        "capa_alta": f"lado mínimo {CAPA_ALTA} px",
        "capa_quadrada": "proporção entre 0,8 e 1,25",
        "completa": "capa alta + áudio + UltraStar + letra (CDG é opcional)",
    },
    "total": len(musicas),
    "resumo": {
        "com_karaoke": sum(1 for m in musicas if m["karaoke"]["existe"]),
        "com_capa": sum(1 for m in musicas if m["capa"]["existe"]),
        "capa_quadrada": sum(1 for m in musicas if m["capa"]["quadrada"]),
        "capa_alta": sum(1 for m in musicas if m["capa"]["alta_resolucao"]),
        "com_audio_original": sum(1 for m in musicas if m["audio_original"]["existe"]),
        "com_ultrastar": sum(1 for m in musicas if m["ultrastar"]["existe"]),
        "com_letra": sum(1 for m in musicas if m["letra"]["existe"]),
        "com_cdg": sum(1 for m in musicas if m["cdg"]["existe"]),
        "com_completo": sum(1 for m in musicas if m["faixas"]["completo"]["existe"]),
        "com_instrumental": sum(1 for m in musicas if m["faixas"]["instrumental"]["existe"]),
        "com_vocals": sum(1 for m in musicas if m["faixas"]["vocals"]["existe"]),
        "com_instrumental_e_vocals": sum(
            1 for m in musicas
            if m["faixas"]["instrumental"]["existe"] and m["faixas"]["vocals"]["existe"]),
        "com_spotify": sum(1 for m in musicas if m["links"]["spotify"]),
        "com_youtube_music": sum(1 for m in musicas if m["links"]["youtube_music"]),
        "com_clipe": sum(1 for m in musicas if m["links"]["youtube_clip"]),
        "completas": sum(1 for m in musicas if m["completude"]["completa"]),
        "fora_do_mml": sum(1 for m in musicas if m["ranking"]["fora_do_mml"]),
        "faltando": dict(collections.Counter(
            c for m in musicas for c in m["completude"]["faltando"])),
        "por_bucket": dict(bucket),
    },
    "musicas": musicas,
}
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print(f"\nbiblioteca.json: {len(musicas)} músicas em {OUT}")
print(f"resumo: {out['resumo']}")
