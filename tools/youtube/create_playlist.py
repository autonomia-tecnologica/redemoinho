#!/usr/bin/env python3
"""Cria uma playlist não listada no YouTube a partir de um JSON de faixas.

O JSON de entrada descreve o disco e as faixas na ordem em que devem entrar:

    {
      "titulo": "MEU_DISCO",
      "descricao": "DVD de videoclipes (14 faixas).",
      "faixas": [
        {"artista": "Chris Brown", "musica": "Run It!", "video_id": "w6QGe-pXgdI"},
        {"artista": "Ciara", "musica": "Hotline"}
      ]
    }

`video_id` é opcional; com --resolve, o script procura o clipe no YouTube
Music e escolhe o primeiro resultado compatível. Sem --resolve, faixa sem
`video_id` é erro.

A playlist nasce **não listada** e sem colaboradores, como manda a regra da
pasta para disco físico. O script grava `<spec>-playlist.json` com o ID, a URL
e as faixas na ordem final, e com --markdown grava também um trecho pronto para
colar em `Biblioteca/Música/Playlists/Variados/CDs e DVDs.md`.

Autenticação: token OAuth em ~/.config/ytmusicapi/oauth.json e o segredo do
cliente em ~/.youtubekey (ambos 600). Nada de segredo é impresso.

Uso:
  create_playlist.py spec.json --dry-run
  create_playlist.py spec.json
  create_playlist.py spec.json --resolve --markdown
  create_playlist.py --search "Ciara Hotline"
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

API = "https://www.googleapis.com/youtube/v3/"
CLIENT_ID = "895608642757-1bc45krfvt6pssq058v898cdnvopejqg.apps.googleusercontent.com"
TOKEN_PATH = Path.home() / ".config" / "ytmusicapi" / "oauth.json"
SECRET_PATH = Path.home() / ".youtubekey"


def falhar(msg: str) -> None:
    sys.exit(f"erro: {msg}")


def carregar_credenciais():
    try:
        from ytmusicapi.auth.oauth import OAuthCredentials
        from ytmusicapi.auth.oauth.token import RefreshingToken, Token
    except ImportError:
        falhar("ytmusicapi não instalado (use o .sh ou pip install -r requirements.txt)")
    if not TOKEN_PATH.exists():
        falhar(f"token OAuth ausente: {TOKEN_PATH}")
    if not SECRET_PATH.exists():
        falhar(f"segredo do cliente OAuth ausente: {SECRET_PATH}")
    segredo = SECRET_PATH.read_text().strip()
    dados = json.loads(TOKEN_PATH.read_text())
    credenciais = OAuthCredentials(CLIENT_ID, segredo)
    token = RefreshingToken(
        credentials=credenciais,
        **{k: dados[k] for k in Token.members() if k in dados},
    )
    return token, {"Authorization": "Bearer " + token.access_token}


# ---------------------------------------------------------------- busca

def buscar(consulta: str, limite: int = 8) -> list[dict]:
    try:
        from ytmusicapi import YTMusic
    except ImportError:
        falhar("ytmusicapi não instalado")
    return YTMusic().search(consulta, filter="videos", limit=limite)


def _canais(resultado: dict) -> str:
    return ", ".join(a.get("name", "") for a in (resultado.get("artists") or []))


def _texto(resultado: dict) -> str:
    artistas = " ".join(a.get("name", "") for a in (resultado.get("artists") or []))
    return " ".join([
        resultado.get("title") or "",
        artistas,
        resultado.get("channel") or "",
        resultado.get("album") or "",
    ]).casefold()


def _views(resultado: dict) -> int:
    """Converte '251M', '1.2K' ou None em número para desempate."""
    bruto = resultado.get("views")
    if isinstance(bruto, (int, float)):
        return int(bruto)
    if not bruto:
        return 0
    m = re.fullmatch(r"([0-9.,]+)\s*([KMB])?", str(bruto).strip(), re.I)
    if not m:
        return 0
    numero = float(m.group(1).replace(",", ""))
    escala = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}
    return int(numero * escala.get((m.group(2) or "").upper(), 1))


def pontuar(resultado: dict, artista: str, musica: str) -> int:
    texto = _texto(resultado)
    titulo = (resultado.get("title") or "").casefold()
    canais = [
        (a.get("name") or "").casefold()
        for a in (resultado.get("artists") or [])
    ]
    canais.append((resultado.get("channel") or "").casefold())
    pontos = 0
    if artista.casefold() in canais:
        pontos += 60
    elif artista.casefold() in texto:
        pontos += 25
    if musica.casefold() in titulo:
        pontos += 20
    if "official" in titulo:
        pontos += 25
    if re.search(r"\b(hd|video|clipe|videoclipe)\b", titulo):
        pontos += 10
    for ruim in ("karaoke", "cover", "lyrics", "letra", "slowed", "nightcore",
                 "choreography", "coreografia", "dance", "aula", "tutorial",
                 "reaction", "remix", "sped up"):
        if ruim in titulo and ruim not in musica.casefold():
            pontos -= 80
    if resultado.get("resultType") != "video":
        pontos -= 100
    return pontos


def escolher(resultados: list[dict], artista: str, musica: str) -> dict | None:
    if not resultados:
        return None
    ordenados = sorted(
        resultados,
        key=lambda r: (pontuar(r, artista, musica), _views(r)),
        reverse=True,
    )
    melhor = ordenados[0]
    if pontuar(melhor, artista, musica) < 0:
        return None
    return melhor


def resolver_faixa(faixa: dict) -> str | None:
    artista, musica = faixa["artista"], faixa["musica"]
    consulta = f"{artista} {musica}"
    print(f"  buscando: {consulta}", flush=True)
    escolhido = escolher(buscar(consulta), artista, musica)
    if not escolhido:
        return None
    vid = escolhido.get("videoId")
    print(f"    -> {escolhido.get('title')} | {_canais(escolhido)} "
          f"| https://youtu.be/{vid}", flush=True)
    return vid


# ---------------------------------------------------------------- API

def requisitar(metodo: str, caminho: str, cabecalhos: dict, **kwargs):
    import requests
    r = requests.request(metodo, API + caminho, headers=cabecalhos,
                         timeout=60, **kwargs)
    if r.status_code >= 400:
        falhar(f"{metodo} {caminho} -> {r.status_code}: {r.text[:500]}")
    return r.json() if r.content else {}


def criar_playlist(titulo: str, descricao: str, cabecalhos: dict) -> str:
    corpo = {
        "snippet": {"title": titulo, "description": descricao},
        "status": {"privacyStatus": "unlisted"},
    }
    return requisitar("POST", "playlists", cabecalhos,
                      params={"part": "snippet,status"}, json=corpo)["id"]


def adicionar_video(playlist_id: str, video_id: str, cabecalhos: dict) -> None:
    corpo = {"snippet": {
        "playlistId": playlist_id,
        "resourceId": {"kind": "youtube#video", "videoId": video_id},
    }}
    requisitar("POST", "playlistItems", cabecalhos,
               params={"part": "snippet"}, json=corpo)


def ler_playlist(playlist_id: str, cabecalhos: dict) -> list[dict]:
    itens, pagina = [], None
    while True:
        params = {"part": "snippet,contentDetails", "playlistId": playlist_id,
                  "maxResults": 50}
        if pagina:
            params["pageToken"] = pagina
        dados = requisitar("GET", "playlistItems", cabecalhos, params=params)
        itens += dados.get("items", [])
        pagina = dados.get("nextPageToken")
        if not pagina:
            return itens


def duracoes(video_ids: list[str], cabecalhos: dict) -> dict[str, str]:
    saida: dict[str, str] = {}
    for i in range(0, len(video_ids), 50):
        lote = video_ids[i:i + 50]
        dados = requisitar("GET", "videos", cabecalhos, params={
            "part": "contentDetails", "id": ",".join(lote), "maxResults": 50,
        })
        for item in dados.get("items", []):
            saida[item["id"]] = item["contentDetails"]["duration"]
    return saida


def iso_para_mmss(iso: str | None) -> str:
    if not iso:
        return ""
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso)
    if not m:
        return iso
    h, mi, s = (int(x or 0) for x in m.groups())
    total = h * 3600 + mi * 60 + s
    return f"{total // 60}:{total % 60:02d}"


# ---------------------------------------------------------------- entrada

def carregar_spec(caminho: Path) -> dict:
    dados = json.loads(caminho.read_text())
    if isinstance(dados, list):
        dados = {"faixas": dados}
    if "faixas" not in dados:
        falhar("o JSON precisa de uma lista 'faixas'")
    if not dados.get("titulo"):
        falhar("o JSON precisa de 'titulo'")
    return dados


def preparar_faixas(spec: dict, resolver: bool) -> list[dict]:
    faixas = []
    for n, faixa in enumerate(spec["faixas"], 1):
        if not faixa.get("artista") or not faixa.get("musica"):
            falhar(f"faixa {n}: falta 'artista' ou 'musica'")
        item = dict(faixa)
        if not item.get("video_id"):
            if not resolver:
                falhar(f"faixa {n} ({item['artista']} — {item['musica']}) "
                       "sem video_id (use --resolve ou preencha o ID)")
            item["video_id"] = resolver_faixa(item)
            if not item["video_id"]:
                falhar(f"faixa {n}: nenhum vídeo compatível encontrado")
        faixas.append(item)
    return faixas


def escrever_json(caminho: Path, spec: dict, playlist_id: str | None,
                  itens: list[dict], faixas: list[dict]) -> None:
    dados = {
        "titulo": spec["titulo"],
        "descricao": spec.get("descricao", ""),
        "privacidade": "unlisted",
        "playlist_id": playlist_id,
        "url": ("https://www.youtube.com/playlist?list=" + playlist_id
                if playlist_id else None),
        "url_music": ("https://music.youtube.com/playlist?list=" + playlist_id
                      if playlist_id else None),
        "faixas": faixas,
        "itens": itens,
    }
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n")


def escrever_markdown(caminho: Path, spec: dict, playlist_id: str,
                      itens: list[dict], duracoes_map: dict[str, str]) -> None:
    linhas = [
        f"Playlist não listada criada na conta: "
        f"[{spec['titulo']}](https://music.youtube.com/playlist?list={playlist_id})",
        f"([link do YouTube](https://www.youtube.com/playlist?list={playlist_id})).",
        "",
        "| # | Artista | Música | Duração |",
        "|---|---------|--------|---------|",
    ]
    for n, item in enumerate(itens, 1):
        s = item["snippet"]
        vid = item["contentDetails"]["videoId"]
        artistas = faixa_artista(spec, n)
        linhas.append(
            f"| {n} | {artistas} | "
            f"[{s.get('title')}](https://www.youtube.com/watch?v={vid}) "
            f"| {iso_para_mmss(duracoes_map.get(vid))} |"
        )
    caminho.write_text("\n".join(linhas) + "\n")


def faixa_artista(spec: dict, n: int) -> str:
    faixas = spec.get("faixas", [])
    return faixas[n - 1].get("artista", "") if n <= len(faixas) else ""


# ---------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?", type=Path,
                    help="JSON com titulo, descricao e faixas")
    ap.add_argument("--search", help="só procurar candidatos e sair")
    ap.add_argument("--resolve", action="store_true",
                    help="procurar video_id das faixas que não têm")
    ap.add_argument("--dry-run", action="store_true",
                    help="mostrar o plano sem criar a playlist")
    ap.add_argument("--markdown", action="store_true",
                    help="gravar <spec>-playlist.md pronto para o arquivo do disco")
    ap.add_argument("--playlist-id",
                    help="usar playlist existente em vez de criar; pula os "
                         "vídeos que já estão nela (retoma uma execução)")
    ap.add_argument("--out", type=Path,
                    help="JSON de resultado (padrão: <spec>-playlist.json)")
    ap.add_argument("--markdown-out", type=Path,
                    help="markdown de resultado (padrão: <spec>-playlist.md)")
    args = ap.parse_args()

    if args.search:
        for r in buscar(args.search, limite=10):
            print(f"{r.get('videoId')} | {r.get('title')} | "
                  f"{_canais(r)} | {r.get('duration')} | {r.get('views')}")
        return
    if not args.spec:
        ap.error("informe o JSON de faixas ou use --search")

    spec = carregar_spec(args.spec)
    faixas = preparar_faixas(spec, args.resolve)
    print(f"\n{spec['titulo']}: {len(faixas)} faixa(s), playlist unlisted")
    if args.dry_run:
        for n, f in enumerate(faixas, 1):
            print(f"{n:2d}. {f['artista']} — {f['musica']} -> {f['video_id']}")
        return

    token, cabecalhos = carregar_credenciais()
    if args.playlist_id:
        playlist_id = args.playlist_id
        ja_tem = Counter(
            i["contentDetails"]["videoId"]
            for i in ler_playlist(playlist_id, cabecalhos)
        )
        print(f"usando playlist existente: {playlist_id}")
    else:
        playlist_id = criar_playlist(spec["titulo"], spec.get("descricao", ""),
                                     cabecalhos)
        ja_tem = Counter()
        print(f"playlist criada: {playlist_id}")

    vistos: Counter = Counter()
    for n, faixa in enumerate(faixas, 1):
        vid = faixa["video_id"]
        vistos[vid] += 1
        if vistos[vid] <= ja_tem[vid]:
            print(f"{n:2d}. {faixa['artista']} — {faixa['musica']} "
                  f"({vid}) — já estava")
            continue
        adicionar_video(playlist_id, vid, cabecalhos)
        print(f"{n:2d}. {faixa['artista']} — {faixa['musica']} ({vid})")

    itens = ler_playlist(playlist_id, cabecalhos)
    # A API pode demorar alguns segundos para refletir as inserções.
    for _ in range(15):
        if len(itens) >= len(faixas):
            break
        time.sleep(2)
        itens = ler_playlist(playlist_id, cabecalhos)
    if len(itens) != len(faixas):
        falhar(f"playlist {playlist_id} tem {len(itens)} itens, "
               f"esperado {len(faixas)}")
    duracoes_map = duracoes([i["contentDetails"]["videoId"] for i in itens],
                            cabecalhos)

    saida = args.out or args.spec.with_name(args.spec.stem + "-playlist.json")
    escrever_json(saida, spec, playlist_id, itens, faixas)
    print(f"\nplaylist: https://www.youtube.com/playlist?list={playlist_id}")
    print(f"          https://music.youtube.com/playlist?list={playlist_id}")
    print(f"resultado: {saida}")

    if args.markdown:
        md = args.markdown_out or args.spec.with_name(args.spec.stem + "-playlist.md")
        escrever_markdown(md, spec, playlist_id, itens, duracoes_map)
        print(f"markdown:  {md}")


if __name__ == "__main__":
    main()
