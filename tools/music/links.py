#!/usr/bin/env python3
"""Links de Spotify, YouTube Music e clipe do YouTube para a biblioteca.

- Spotify: campo `url` das listas `.spotdl` já resolvidas.
- YouTube Music: a URL que o spotdl escolheu ao baixar (log do download).
- Clipe: busca no YouTube (`ytsearch1`) por `{artista} {título} official video`.

A saída é `links.json`, com uma entrada por pasta da `biblioteca.json`; o
`collection.py` mescla esse arquivo no norte. Links que faltam são preenchidos por
busca: YouTube Music por busca simples, clipe por busca com "official video".

Uso:
    python3 links.py --extract          # só lê listas e logs (sem rede)
    python3 links.py --clips            # busca os clipes que faltam
    python3 links.py --clips --limit 20 --parallel 4
    python3 links.py --status
"""
import argparse
import concurrent.futures
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
from pathlib import Path

BIBLIOTECA = Path("/home/user/Codes/home/Biblioteca/Música/Biblioteca/biblioteca.json")
ESTADO = Path("/home/fulano/Músicas/Dados/spotdl")
SAIDA = ESTADO / "links.json"
LOGS = [ESTADO / "baixada.log", ESTADO / "download-antecipado.log"]
YTDLP = shutil.which("yt-dlp") or "yt-dlp"
PARALELO = 4
SALVAR_A_CADA = 25

_trava = threading.Lock()


# ---------------- normalização (igual ao collection.py) ----------------
def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\(.*?\)|\[.*?\]", "", s)
    s = re.sub(r"\b(feat|ft|featuring|with)\b.*$", "", s)
    s = re.sub(r"&", " and ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s[4:] if s.startswith("the ") else s


def comp(s):
    return re.sub(r"[^a-z0-9]", "", norm(s))


def sem_sufixo(titulo):
    return re.split(r"\s+[-–—]\s+", titulo, maxsplit=1)[0]


def chave(artista, titulo):
    return comp(artista) + "|" + comp(sem_sufixo(titulo))


# ---------------- biblioteca ----------------
def carregar_biblioteca():
    d = json.load(open(BIBLIOTECA, encoding="utf-8"))
    return d["musicas"]


def indice_biblioteca(musicas):
    indice = {}
    for m in musicas:
        indice.setdefault(chave(m.get("artista", ""), m.get("titulo", "")), m["pasta"])
    return indice


def achar_pasta(artista, titulo, indice):
    k = chave(artista, titulo)
    if k in indice:
        return indice[k]
    alvo_a, alvo_t = comp(artista), comp(sem_sufixo(titulo))
    for k, pasta in indice.items():
        ka, kt = k.split("|", 1)
        if alvo_t == kt and alvo_a and (alvo_a in ka or ka in alvo_a):
            return pasta
    return None


# ---------------- listas do spotdl ----------------
def carregar_listas():
    """song_id → dados da música resolvida, deduplicado."""
    musicas = {}
    for arquivo in sorted(ESTADO.glob("lote-*.spotdl")):
        try:
            for m in json.load(open(arquivo, encoding="utf-8")):
                sid = m.get("song_id") or m.get("url")
                if sid and sid not in musicas:
                    musicas[sid] = m
        except Exception:
            continue
    return musicas


def pares_log():
    """(título impresso, URL) de todos os logs de download."""
    pares = []
    for caminho in LOGS:
        if not caminho.is_file():
            continue
        texto = caminho.read_text(encoding="utf-8", errors="replace")
        texto = re.sub(r"\s+", " ", texto)
        pares += re.findall(r'Downloaded "(.*?)":? (https?://\S+)', texto)
    return pares


def url_musica(url):
    """Normaliza para music.youtube.com — o mesmo ID toca nos dois domínios."""
    m = re.search(r"(?:v=|youtu\.be/)([A-Za-z0-9_-]{6,})", url)
    return f"https://music.youtube.com/watch?v={m.group(1)}" if m else url


# ---------------- extração ----------------
def carregar_saida():
    if SAIDA.is_file():
        try:
            d = json.load(open(SAIDA, encoding="utf-8"))
            if isinstance(d.get("musicas"), dict):
                return d
        except Exception:
            pass
    return {"gerado_em": None, "musicas": {}}


def salvar(d):
    d["gerado_em"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    musicas = d["musicas"]
    d["resumo"] = {
        "total_biblioteca": len(musicas),
        "com_spotify": sum(1 for m in musicas.values() if m.get("spotify")),
        "com_youtube_music": sum(1 for m in musicas.values() if m.get("youtube_music")),
        "com_clipe": sum(1 for m in musicas.values() if m.get("youtube_clip")),
    }
    tmp = SAIDA.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, SAIDA)


def extrair():
    musicas = carregar_biblioteca()
    indice = indice_biblioteca(musicas)
    saida = carregar_saida()
    registros = saida["musicas"]

    for m in musicas:
        registros.setdefault(m["pasta"], {
            "artista": m.get("artista", ""),
            "titulo": m.get("titulo", ""),
            "spotify": "",
            "youtube_music": "",
            "youtube_music_origem": "",
            "youtube_clip": "",
            "youtube_clip_titulo": "",
            "youtube_clip_canal": "",
            "youtube_clip_suspeito": False,
        })

    # Spotify — e mapa título do log → pasta
    mapa_log = {}
    sem_spotify = 0
    for m in carregar_listas().values():
        artista, titulo = m.get("artist", ""), m.get("name", "")
        pasta = achar_pasta(artista, titulo, indice)
        if not pasta:
            sem_spotify += 1
            continue
        reg = registros[pasta]
        if not reg.get("spotify"):
            reg["spotify"] = m.get("url") or ""
        mapa_log.setdefault(norm(f"{artista} - {titulo}"), pasta)
        mapa_log.setdefault(comp(f"{artista} - {titulo}"), pasta)

    # YouTube Music — o link que o spotdl escolheu
    achados = 0
    for titulo_log, url in pares_log():
        pasta = mapa_log.get(norm(titulo_log)) or mapa_log.get(comp(titulo_log))
        if not pasta:
            continue
        reg = registros[pasta]
        if not reg.get("youtube_music"):
            reg["youtube_music"] = url_musica(url)
            reg["youtube_music_origem"] = "spotdl"
            achados += 1

    salvar(saida)
    print(
        f"extração: {len(registros)} músicas na saída, "
        f"{achados} links de YouTube Music do log, {sem_spotify} sem casar com a biblioteca"
    )
    return saida


# ---------------- busca no YouTube ----------------
def buscar_youtube(consulta, timeout=90):
    cmd = [
        YTDLP, "--flat-playlist", "--no-warnings", "--ignore-errors",
        "--print", "%(id)s|%(title)s|%(channel)s", f"ytsearch1:{consulta}",
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None
    linha = next((l for l in r.stdout.splitlines() if l.strip()), "")
    if not linha:
        return None
    partes = linha.split("|", 2)
    if len(partes) < 3 or not partes[0].strip():
        return None
    return {
        "id": partes[0].strip(),
        "titulo": partes[1].strip(),
        "canal": partes[2].strip(),
    }


def buscar_uma(reg):
    """Completa YouTube Music e/ou clipe de uma música."""
    artista, titulo = reg.get("artista", ""), reg.get("titulo", "")
    if not artista or not titulo:
        return None
    resultado = {}
    if not reg.get("youtube_music"):
        r = buscar_youtube(f"{artista} {titulo}")
        if r:
            resultado["youtube_music"] = f"https://music.youtube.com/watch?v={r['id']}"
            resultado["youtube_music_origem"] = "busca"
    if not reg.get("youtube_clip"):
        r = buscar_youtube(f"{artista} {titulo} official video")
        if r:
            resultado["youtube_clip"] = f"https://www.youtube.com/watch?v={r['id']}"
            resultado["youtube_clip_titulo"] = r["titulo"]
            resultado["youtube_clip_canal"] = r["canal"]
            resultado["youtube_clip_suspeito"] = bool(
                comp(artista) not in comp(r["titulo"])
                and comp(artista) not in comp(r["canal"])
            )
    return resultado


def clipes(limite=None, paralelo=PARALELO, forcar=False):
    saida = carregar_saida()
    registros = saida["musicas"]
    alvos = [
        (pasta, reg) for pasta, reg in registros.items()
        if reg.get("artista") and reg.get("titulo")
        and (forcar or not reg.get("youtube_clip") or not reg.get("youtube_music"))
    ]
    if limite:
        alvos = alvos[:limite]
    print(f"clipes: {len(alvos)} músicas para completar (paralelo {paralelo})")
    feitos = 0
    sem_resultado = []
    trava = threading.Lock()

    def trabalhar(item):
        pasta, reg = item
        try:
            res = buscar_uma(reg)
        except Exception as e:
            return pasta, None, str(e)
        return pasta, res, None

    with concurrent.futures.ThreadPoolExecutor(max_workers=paralelo) as pool:
        futuros = [pool.submit(trabalhar, a) for a in alvos]
        for futuro in concurrent.futures.as_completed(futuros):
            pasta, res, erro = futuro.result()
            with trava:
                reg = registros.get(pasta)
                if reg is not None and res:
                    reg.update(res)
                if not res:
                    sem_resultado.append((pasta, erro or "sem resultado"))
                feitos += 1
                if feitos % SALVAR_A_CADA == 0:
                    salvar(saida)
                    print(f"  {feitos}/{len(alvos)} — salvando", flush=True)

    saida["sem_resultado"] = [p for p, _ in sem_resultado][:500]
    salvar(saida)
    com_clipe = sum(1 for m in registros.values() if m.get("youtube_clip"))
    com_music = sum(1 for m in registros.values() if m.get("youtube_music"))
    print(
        f"clipes prontos: {com_clipe}/{len(registros)}; "
        f"YouTube Music: {com_music}/{len(registros)}; "
        f"sem resultado nesta rodada: {len(sem_resultado)}"
    )


def status():
    saida = carregar_saida()
    musicas = saida.get("musicas", {})
    print(f"links.json: {len(musicas)} músicas")
    for campo in ("spotify", "youtube_music", "youtube_clip"):
        print(f"  com {campo}: {sum(1 for m in musicas.values() if m.get(campo))}")
    sus = sum(1 for m in musicas.values() if m.get("youtube_clip_suspeito"))
    print(f"  clipes suspeitos (para auditar): {sus}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--extract", action="store_true")
    ap.add_argument("--clips", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--parallel", type=int, default=PARALELO)
    ap.add_argument("--force", action="store_true", help="refaz clipes já existentes")
    args = ap.parse_args()

    if args.extract or not (args.clips or args.status):
        extrair()
    if args.clips:
        extrair()
        clipes(args.limit, args.parallel, args.force)
    if args.status:
        status()


if __name__ == "__main__":
    main()
