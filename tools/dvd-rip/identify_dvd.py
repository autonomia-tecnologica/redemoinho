#!/usr/bin/env python3
"""Identifica as músicas de um DVD de coletânea pelo áudio.

Fluxo (determinístico, sem OCR):
  1. enumera os títulos (PGCs) do DVD com ffprobe;
  2. define os pontos de cada música (título do DVD ou corte por silêncio);
  3. extrai uma amostra de áudio de cada trecho com ffmpeg;
  4. reconhece a música com shazamio (cliente open source do Shazam);
  5. se o Shazam falhar, transcreve a letra com Whisper e a casa com as
     músicas do artista do encarte (--hints); só aceita com correspondência
     segura, senão grava a letra e deixa "não identificada";
  6. grava o resultado em JSON e TSV.

Cada amostra é reduzida a mono SEM misturar canal vazio (ver
mono_do_canal_forte): disco de karaokê/coletânea costuma ter a música em um
canal só.

Por padrão cada título do DVD = uma música. Se o DVD tiver um título longo
com várias músicas (show/coletânea sem capítulos), use --split-silence, ou
deixe --max-track cortar automaticamente títulos acima de 15 min.

Exemplos:
  identify_dvd.py /dev/sr0
  identify_dvd.py /run/media/desktop/DVD/VIDEO_TS --out /tmp/dvd-id
  identify_dvd.py /dev/sr0 --titles 1-14
  identify_dvd.py /dev/sr0 --sample-at 60
  identify_dvd.py /dev/sr0 --split-silence --max-track 900
  identify_dvd.py --tracks pasta/ --hints encarte.tsv --titles 13,32,51

Requisitos: ffmpeg/ffprobe e os pacotes Python shazamio e faster-whisper.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import time

SAMPLE_SECONDS = 20.0
PROBE_TIMEOUT = 60
EXTRACT_TIMEOUT = 60
SILENCE_NOISE = "-35dB"
SILENCE_MIN = 2.0
MIN_SEGMENT = 30.0


def run(cmd: list[str], timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def ffprobe_duration(src: str, title: int) -> float | None:
    try:
        p = run(
            ["ffprobe", "-v", "error", "-f", "dvdvideo", "-title", str(title),
             "-show_entries", "format=duration", "-of", "csv=p=0", src],
            PROBE_TIMEOUT,
        )
        d = float(p.stdout.strip())
    except (ValueError, subprocess.TimeoutExpired):
        return None
    return d if d > 0 else None


ARQUIVOS: dict[int, str] = {}   # nº da faixa -> arquivo (modo --tracks)


def listar_faixas(pasta: str) -> list[tuple[int, float]]:
    """Faixas já cortadas: arquivos `NN.<ext>` (ex.: 13.mka) numa pasta."""
    out = []
    for nome in sorted(os.listdir(pasta)):
        m = re.fullmatch(r"(\d+)\.(mka|mkv|mp3|opus|flac|wav|m4a|ogg)", nome)
        if not m:
            continue
        caminho = os.path.join(pasta, nome)
        p = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "csv=p=0", caminho], PROBE_TIMEOUT)
        try:
            d = float(p.stdout.strip())
        except ValueError:
            continue
        ARQUIVOS[int(m.group(1))] = caminho
        out.append((int(m.group(1)), d))
    return out


def ler_dicas(caminho: str | None) -> dict[int, list[str]]:
    """TSV do encarte (`nº<TAB>artista<TAB>título opcional`) -> {nº: [artistas]}.
    `Bryan Adams e Celine Dion` vira dois artistas."""
    dicas: dict[int, list[str]] = {}
    if not caminho:
        return dicas
    with open(caminho, encoding="utf-8") as fh:
        for linha in fh:
            campos = linha.rstrip("\n").split("\t")
            if len(campos) < 2 or not campos[0].strip().isdigit():
                continue
            artistas = [a.strip() for a in
                        re.split(r"\s+(?:e|&|and|feat\.?)\s+|,", campos[1])
                        if a.strip()]
            if artistas:
                dicas[int(campos[0])] = artistas
    return dicas


def enumerate_titles(src: str, max_titles: int = 64) -> list[tuple[int, float]]:
    """Retorna [(índice, duração)] até falhar 3 títulos seguidos."""
    titles: list[tuple[int, float]] = []
    misses = 0
    for n in range(1, max_titles + 1):
        d = ffprobe_duration(src, n)
        if d is None:
            misses += 1
            if misses >= 3 and titles:
                break
            continue
        misses = 0
        titles.append((n, d))
    return titles


def _nivel_canal(wav: str, canal: int) -> float:
    """Volume médio (dB) de um canal do WAV; -inf se não der para medir."""
    p = run(["ffmpeg", "-v", "info", "-nostdin", "-i", wav, "-af",
             f"pan=mono|c0=c{canal},volumedetect", "-f", "null", "-"], 60)
    m = re.search(r"mean_volume:\s*(-?[\d.]+)", p.stderr or "")
    return float(m.group(1)) if m else float("-inf")


def mono_do_canal_forte(wav: str) -> None:
    """Reescreve o WAV estéreo em mono SEM misturar um canal vazio.

    Discos de karaokê/coletânea costumam ter a música inteira num canal só
    (o outro fica em silêncio ou em outra fase). Um `-ac 1` cego faz a média
    e derruba o sinal, e o Shazam passa a não reconhecer. Aqui se mede cada
    canal: se um está >12 dB acima do outro, usa só ele; senão, a média.
    Sempre normaliza o volume (loudnorm)."""
    c0, c1 = _nivel_canal(wav, 0), _nivel_canal(wav, 1)
    if c0 - c1 > 12:
        pan = "pan=mono|c0=c0"
    elif c1 - c0 > 12:
        pan = "pan=mono|c0=c1"
    else:
        pan = "pan=mono|c0=0.5*c0+0.5*c1"
    tmp = wav + ".mono.wav"
    p = run(["ffmpeg", "-v", "error", "-nostdin", "-i", wav, "-af",
             f"{pan},loudnorm=I=-16:TP=-1.5", "-ar", "44100", "-y", tmp], 120)
    if p.returncode == 0 and os.path.exists(tmp):
        os.replace(tmp, wav)


def extract_audio(src: str, title: int, start: float, dur: float,
                  dst: str) -> bool:
    if os.path.exists(dst):
        os.unlink(dst)
    if title in ARQUIVOS:  # fonte = pasta de faixas já cortadas (NN.ext)
        entrada = ["-i", ARQUIVOS[title]]
    else:
        entrada = ["-f", "dvdvideo", "-title", str(title), "-i", src]
    try:
        p = run(
            ["ffmpeg", "-v", "error", "-nostdin", *entrada,
             "-ss", f"{start:.2f}", "-t", f"{dur:.2f}",
             "-map", "0:a:0", "-vn", "-ac", "2", "-ar", "44100", "-y", dst],
            EXTRACT_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return False
    if p.returncode != 0 or not os.path.exists(dst):
        return False
    if os.path.getsize(dst) < 10_000:
        return False
    mono_do_canal_forte(dst)
    q = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", dst], 30)
    try:
        return float(q.stdout.strip()) >= dur * 0.5
    except ValueError:
        return False


def sample_offsets(segment: tuple[float, float],
                   forced: float | None) -> list[float]:
    """Pontos (absolutos) para amostrar dentro do trecho."""
    a, b = segment
    length = b - a
    width = min(SAMPLE_SECONDS, max(5.0, length - 1))
    if forced is not None:
        return [a + max(0.0, min(forced, max(0.0, length - width)))]
    out = []
    for pct in (0.30, 0.50, 0.70, 0.15, 0.85):
        t = a + min(max(1.0, length * pct), max(1.0, length - width))
        if all(abs(t - x) > 5 for x in out):
            out.append(t)
    return out


def silence_segments(src: str, title: int,
                     duration: float) -> list[tuple[float, float]]:
    """Corta o título nos silêncios e devolve trechos candidatos a música."""
    timeout = max(EXTRACT_TIMEOUT, int(duration * 2))
    try:
        p = run(
            ["ffmpeg", "-v", "error", "-nostdin", "-f", "dvdvideo",
             "-title", str(title), "-i", src, "-map", "0:a:0", "-vn",
             "-af", f"silencedetect=noise={SILENCE_NOISE}:d={SILENCE_MIN}",
             "-f", "null", "-"],
            timeout,
        )
    except subprocess.TimeoutExpired:
        return [(0.0, duration)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", p.stderr)]
    cuts = [0.0] + ends + [duration]
    segs = [(a, b) for a, b in zip(cuts, cuts[1:]) if b - a >= MIN_SEGMENT]
    return segs or [(0.0, duration)]


def parse_titles(spec: str | None,
                 available: list[tuple[int, float]]) -> list[tuple[int, float]]:
    if not spec:
        return available
    wanted: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            wanted.update(range(int(a), int(b) + 1))
        else:
            wanted.add(int(part))
    return [(t, d) for t, d in available if t in wanted]


def build_jobs(src: str, selected: list[tuple[int, float]],
               args: argparse.Namespace) -> list[dict]:
    """Um job por trecho; cada job carrega os pontos de amostragem."""
    jobs = []
    for title, dur in selected:
        segments = [(0.0, dur)]
        if args.split_silence or dur > args.max_track:
            print(f"título {title}: {dur/60:.1f} min — detectando silêncios…",
                  flush=True)
            segments = silence_segments(src, title, dur)
            print(f"  {len(segments)} trecho(s): " +
                  ", ".join(f"{a:.0f}-{b:.0f}s" for a, b in segments),
                  flush=True)
        for seg in segments:
            jobs.append({
                "src": src,
                "title": title,
                "segment": seg,
                "offsets": sample_offsets(seg, args.sample_at),
                "artist": None, "song": None, "album": None, "year": None,
                "shazam_id": None, "error": None, "start": None,
                "fonte": None, "score": None, "letra": None,
            })
    return jobs


# ----------------------------------------------- fallback: Whisper + letra
#
# Quando o Shazam não reconhece, o Whisper transcreve a letra da amostra e a
# música é buscada ENTRE AS DO ARTISTA DO ENCARTE (--hints): candidatas pelo
# Deezer, letra pelo LRCLIB (reserva: lyrics.ovh). Só aceita se a transcrição
# casar com a letra com folga sobre a segunda colocada; senão grava a letra
# transcrita e deixa "não identificada" — nunca chuta.

WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "medium")
WHISPER_SECONDS = 40.0
MIN_PALAVRAS = 12        # menos que isso = instrumental/ruído, não há letra
SCORE_MIN = 0.35         # fração dos bigramas da transcrição achados na letra
SCORE_FOLGA = 0.15       # vantagem mínima sobre a 2ª colocada
MAX_CANDIDATAS = 60
_whisper = None


def transcrever(wav: str) -> tuple[str, str]:
    """(texto, idioma) da amostra; texto vazio se não houver fala."""
    global _whisper
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit("faster-whisper não instalado: pip install faster-whisper")
    if _whisper is None:
        _whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
    # Decodifica com o ffmpeg (16 kHz mono float32) em vez de deixar o
    # faster-whisper abrir o arquivo: o decode_audio dele quebra com certas
    # versões do PyAV (`open() got an unexpected keyword argument`).
    import numpy as np
    p = subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-i", wav, "-f", "f32le",
         "-ac", "1", "-ar", "16000", "-"], capture_output=True, timeout=120)
    audio = np.frombuffer(p.stdout, dtype=np.float32)
    if audio.size == 0:
        return "", ""
    # SEM vad_filter e SEM filtro por no_speech_prob: com cantor + instrumental
    # o VAD descarta tudo e o Whisper dá no_speech_prob ~0,9 a linhas cantadas
    # perfeitamente legíveis (medido na faixa 13, italiano). A proteção contra
    # alucinação em trecho instrumental é MIN_PALAVRAS + exigir que a letra
    # case com a de uma música real do artista (SCORE_MIN/SCORE_FOLGA).
    segs, info = _whisper.transcribe(
        audio, vad_filter=False, beam_size=5, condition_on_previous_text=False)
    partes = [s.text.strip() for s in segs if s.compression_ratio < 2.4]
    return " ".join(partes).strip(), info.language


def _palavras(texto: str) -> list[str]:
    import unicodedata
    t = unicodedata.normalize("NFKD", texto.lower())
    t = "".join(c for c in t if not unicodedata.combining(c)).replace("'", "")
    return re.findall(r"[a-z0-9]+", t)


def _bigramas(palavras: list[str]) -> set[tuple[str, str]]:
    return set(zip(palavras, palavras[1:]))


def pontuar_letra(transcricao: str, letra: str) -> float:
    """Fração dos bigramas de palavras da transcrição que existem na letra."""
    bt = _bigramas(_palavras(transcricao))
    return len(bt & _bigramas(_palavras(letra))) / len(bt) if bt else 0.0


def _titulo_base(titulo: str) -> str:
    t = re.sub(r"\s*[\(\[].*?[\)\]]", "", titulo)
    return re.sub(r"\s+-\s+.*$", "", t).strip()


async def _get_json(session, url: str, params: dict | None = None,
                    tentativas: int = 3):
    for i in range(tentativas):
        try:
            async with session.get(url, params=params, timeout=20) as r:
                if r.status == 200:
                    return await r.json(content_type=None)
                if r.status in (404, 400):
                    return None
        except Exception:
            pass
        await asyncio.sleep(2 * (i + 1))
    return None


async def candidatas_do_artista(session, artista: str) -> list[str]:
    """Títulos mais tocados do artista (Deezer), sem repetição."""
    r = await _get_json(session, "https://api.deezer.com/search/artist",
                        {"q": artista})
    if not r or not r.get("data"):
        return []
    top = await _get_json(
        session, f"https://api.deezer.com/artist/{r['data'][0]['id']}/top",
        {"limit": 100})
    vistos, out = set(), []
    for t in (top or {}).get("data", []):
        base = _titulo_base(t.get("title_short") or t.get("title") or "")
        chave = " ".join(_palavras(base))
        if chave and chave not in vistos:
            vistos.add(chave)
            out.append(base)
    return out[:MAX_CANDIDATAS]


async def letra_da_musica(session, cache: dict, artista: str,
                          titulo: str) -> str | None:
    chave = (artista.lower(), titulo.lower())
    if chave in cache:
        return cache[chave]
    letra = None
    r = await _get_json(session, "https://lrclib.net/api/get",
                        {"artist_name": artista, "track_name": titulo})
    if r:
        letra = r.get("plainLyrics") or re.sub(
            r"\[[^\]]*\]", "", r.get("syncedLyrics") or "") or None
    if not letra:
        from urllib.parse import quote
        r = await _get_json(
            session, f"https://api.lyrics.ovh/v1/{quote(artista)}/{quote(titulo)}",
            tentativas=1)
        letra = (r or {}).get("lyrics")
    cache[chave] = letra
    return letra


async def identificar_por_letra(session, cache: dict, transcricao: str,
                                artistas: list[str]) -> dict | None:
    """Melhor (artista, música) cuja letra casa com a transcrição, ou None."""
    sem = asyncio.Semaphore(5)

    async def uma(artista: str, titulo: str):
        async with sem:
            letra = await letra_da_musica(session, cache, artista, titulo)
        return (pontuar_letra(transcricao, letra) if letra else 0.0,
                artista, titulo)

    tarefas = []
    for a in artistas:
        for t in await candidatas_do_artista(session, a):
            tarefas.append(uma(a, t))
    pontos = sorted(await asyncio.gather(*tarefas), reverse=True)
    if not pontos:
        return None
    melhor = pontos[0]
    segundo = pontos[1][0] if len(pontos) > 1 else 0.0
    if melhor[0] >= SCORE_MIN and melhor[0] - segundo >= SCORE_FOLGA:
        return {"score": round(melhor[0], 2), "artist": melhor[1],
                "song": melhor[2]}
    return {"score": round(melhor[0], 2), "artist": None, "song": None,
            "melhor": f"{melhor[1]} - {melhor[2]}"}


async def fallback_whisper(job: dict, session, cache: dict, out_dir: str,
                           dicas: dict[int, list[str]]) -> None:
    """Transcreve a letra e tenta casar com as músicas do artista do encarte."""
    melhor_txt = ""
    for off in job["offsets"][:3]:
        wav = os.path.join(out_dir, f"t{job['title']:02d}_{int(off)}s_w.wav")
        if not extract_audio(job["src"], job["title"], off,
                             WHISPER_SECONDS, wav):
            continue
        texto, _ = await asyncio.to_thread(transcrever, wav)
        if len(_palavras(texto)) > len(_palavras(melhor_txt)):
            melhor_txt = texto
    job["letra"] = melhor_txt or None
    if len(_palavras(melhor_txt)) < MIN_PALAVRAS:
        job["error"] = "sem match (sem letra: instrumental ou fala não captada)"
        return
    artistas = dicas.get(job["title"])
    if not artistas:
        job["error"] = ("sem match (letra transcrita; sem artista no encarte "
                        "para comparar — use --hints)")
        return
    achou = await identificar_por_letra(session, cache, melhor_txt, artistas)
    if achou and achou["song"]:
        job.update({"artist": achou["artist"], "song": achou["song"],
                    "fonte": "whisper+letra", "score": achou["score"],
                    "error": None})
        print(f"  título {job['title']}: {job['song']} — {job['artist']} "
              f"(letra, score {achou['score']})", flush=True)
    else:
        job["score"] = achou["score"] if achou else None
        quase = f"; mais próxima: {achou['melhor']}" if achou and achou.get("melhor") else ""
        job["error"] = f"sem match (letra sem correspondência segura{quase})"


async def identify(jobs: list[dict], out_dir: str, whisper: bool = False,
                   dicas: dict[int, list[str]] | None = None) -> None:
    try:
        from shazamio import Shazam
    except ImportError:
        sys.exit("shazamio não instalado: pip install shazamio")

    import aiohttp
    shazam = Shazam()
    sessao = aiohttp.ClientSession(headers={"User-Agent": "identify_dvd/1.0"})
    cache_letras: dict = {}
    for i, job in enumerate(jobs, 1):
        for off in job["offsets"]:
            label = f"[{i}/{len(jobs)}] título {job['title']} @{off:.0f}s"
            wav = os.path.join(
                out_dir, f"t{job['title']:02d}_{int(off)}s.wav")
            if not extract_audio(job["src"], job["title"], off,
                                 SAMPLE_SECONDS, wav):
                job["error"] = "falha ao extrair áudio"
                print(f"{label}: {job['error']}", flush=True)
                continue
            try:
                res = await shazam.recognize(wav)
            except Exception as e:
                job["error"] = f"shazam: {e}"
                print(f"{label}: {job['error']}", flush=True)
                continue
            track = res.get("track") or {}
            if not track.get("title"):
                job["error"] = "sem match"
                print(f"{label}: sem match", flush=True)
                continue
            job.update({
                "start": off,
                "artist": track.get("subtitle"),
                "song": track.get("title"),
                "shazam_id": track.get("key"),
                "error": None,
            })
            md = {}
            for sec in track.get("sections", []):
                for item in sec.get("metadata", []):
                    md.setdefault(item.get("title", "").lower(), item.get("text"))
            job["album"] = md.get("album")
            job["year"] = md.get("released")
            job["fonte"] = "shazam"
            print(f"{label}: {job['song']} — {job['artist']}", flush=True)
            break
        if not job["song"] and whisper:
            print(f"[{i}/{len(jobs)}] título {job['title']}: Shazam sem match "
                  "— tentando pela letra (Whisper)…", flush=True)
            try:
                await fallback_whisper(job, sessao, cache_letras, out_dir,
                                       dicas or {})
            except Exception as e:
                job["error"] = f"whisper: {e}"
            if not job["song"]:
                print(f"  título {job['title']}: {job['error']}", flush=True)
    await sessao.close()


def write_results(source: str, titles: list[tuple[int, float]],
                  jobs: list[dict], out_dir: str) -> None:
    rows = []
    for j in jobs:
        a, b = j["segment"]
        rows.append({
            "title": j["title"],
            "title_duration": dict(titles).get(j["title"]),
            "segment_start": round(a, 1),
            "segment_end": round(b, 1),
            "sample_at": None if j["start"] is None else round(j["start"], 1),
            "artist": j["artist"],
            "song": j["song"],
            "album": j["album"],
            "year": j["year"],
            "shazam_id": j["shazam_id"],
            "fonte": j["fonte"],
            "score": j["score"],
            "error": j["error"],
            "letra": j["letra"],
        })
    data = {
        "source": source,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "titles": [{"title": t, "duration": round(d, 1)} for t, d in titles],
        "tracks": rows,
    }
    with open(os.path.join(out_dir, "identificacao.json"), "w") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    cols = ("title", "title_duration", "segment_start", "segment_end",
            "sample_at", "artist", "song", "album", "shazam_id", "fonte",
            "score", "error")
    with open(os.path.join(out_dir, "identificacao.tsv"), "w") as fh:
        fh.write("\t".join(cols) + "\n")
        for r in rows:
            fh.write("\t".join("" if r.get(k) is None else str(r.get(k))
                               for k in cols) + "\n")
    print(f"\nResultado: {out_dir}/identificacao.json")


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="?",
                    help="dispositivo (/dev/sr0) ou pasta VIDEO_TS "
                         "(omita com --tracks)")
    ap.add_argument("--tracks", metavar="PASTA",
                    help="pasta com faixas já cortadas (NN.mka, NN.mp3…); "
                         "o nº do arquivo é o nº da faixa")
    ap.add_argument("--hints", metavar="TSV",
                    help="TSV do encarte (nº, artista, título opcional): dá o "
                         "artista para o fallback por letra")
    ap.add_argument("--no-whisper", action="store_true",
                    help="não tentar pela letra quando o Shazam falhar")
    ap.add_argument("--out", default="dvd_identificacao",
                    help="pasta de saída (padrão: ./dvd_identificacao)")
    ap.add_argument("--titles", help="ex.: 1-14 ou 1,3,5 (padrão: todos)")
    ap.add_argument("--sample-at", type=float,
                    help="segundo fixo dentro de cada trecho (padrão: 30/50/70%%)")
    ap.add_argument("--split-silence", action="store_true",
                    help="cortar todos os títulos nos silêncios")
    ap.add_argument("--max-track", type=float, default=900,
                    help="títulos maiores que isso são cortados nos silêncios (padrão 900s)")
    ap.add_argument("--dry-run", action="store_true",
                    help="só listar títulos e durações")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    if args.tracks:
        args.source = args.tracks
        print(f"Lendo faixas de {args.tracks} …", flush=True)
        titles = listar_faixas(args.tracks)
    elif args.source:
        print(f"Lendo títulos de {args.source} …", flush=True)
        titles = enumerate_titles(args.source)
    else:
        sys.exit("informe o dispositivo/VIDEO_TS ou --tracks PASTA")
    if not titles:
        sys.exit("nenhum título encontrado (disco montado/legível?)")
    print(f"{len(titles)} título(s): " + ", ".join(
        f"{t} ({d/60:.1f} min)" for t, d in titles), flush=True)
    if args.dry_run:
        return

    selected = parse_titles(args.titles, titles)
    jobs = build_jobs(args.source, selected, args)
    asyncio.run(identify(jobs, args.out, whisper=not args.no_whisper,
                         dicas=ler_dicas(args.hints)))
    write_results(args.source, titles, jobs, args.out)


if __name__ == "__main__":
    main()
