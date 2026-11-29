#!/usr/bin/env python3
"""Baixa o áudio original da biblioteca de música via spotdl.

A lista canônica é `Biblioteca/Música/Biblioteca/biblioteca.json` (gerado pelo
`library/collection.py`). O spotdl baixa para uma pasta de passagem:

    /home/fulano/Músicas/Audio/{artista}/{álbum}/{título}.opus

e o que baixou é movido para a pasta da música, ao lado do chart e da capa:
`/home/fulano/Músicas/Biblioteca/{Artista - Título}/{Artista - Título}.opus`
(`.lrc` sincronizado e `.letra.txt` simples junto). Quem manda é o
`biblioteca.json`: `audio_original.arquivo` é relativo a essa pasta. Na resolução, o que o Spotify devolver e não se parecer com a consulta é
rejeitado (`rejeitadas.tsv`), e `--organizar` usa o `casamento.json`
(consulta → pasta) em vez de casar por nome. Álbum
inteiro (CD) não passa por aqui: vai em `/home/fulano/Músicas/Álbuns/{Artista}/{Álbum}/`
(coletânea: `Álbuns/Variados/`). Show/DVD vai em `/home/fulano/Shows/`.

O estado (listas resolvidas, lotes e erros) fica em
`/home/fulano/Músicas/Dados/spotdl/`, fora da biblioteca.

Uso:
    ./download-spotdl.py --limit 20      # piloto com as 20 primeiras
    ./download-spotdl.py                  # tudo que ainda não tem áudio
    ./download-spotdl.py --resolve-only  # só monta a lista .spotdl
    ./download-spotdl.py --status         # o que falta / o que já veio
    ./download-spotdl.py --meta 500       # serviço: até toda década do ranking ter 500+

A resolução é feita em lotes de 50 consultas (`spotdl save`) e o download roda
com `--overwrite skip`, então rodar de novo retoma de onde parou.

Quando o YouTube passa a exigir login ("Sign in to confirm you're not a bot"),
rode com os cookies do navegador:

    SPOTDL_COOKIES_FROM_BROWSER=firefox ./download-spotdl.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import difflib
import re
import resource
import shutil
import signal
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
BIBLIOTECA = Path(
    os.environ.get(
        "MML_BIBLIOTECA_JSON",
        RAIZ / "Biblioteca/Música/Biblioteca/biblioteca.json",
    )
)
DESTINO = Path(os.environ.get("SPOTDL_DESTINO", "/home/fulano/Músicas/Audio"))
ESTADO = Path(os.environ.get("SPOTDL_ESTADO", "/home/fulano/Músicas/Dados/spotdl"))
BIBLIOTECA_RAIZ = Path(
    os.environ.get("MML_BIBLIOTECA_RAIZ", "/home/fulano/Músicas/Biblioteca")
)
SPOTDL = shutil.which("spotdl") or str(Path.home() / ".local/bin/spotdl")
COOKIES = os.environ.get("SPOTDL_COOKIES_FROM_BROWSER", "").strip()
FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"
TEMPLATE = "{artist}/{album}/{title}.{output-ext}"
CASAMENTO = ESTADO / "casamento.json"  # song_id → pasta da biblioteca que pediu a faixa
REJEITADAS = ESTADO / "rejeitadas.tsv"  # resolvidas que não se parecem com a consulta
DESISTIDAS = ESTADO / "desistidas.tsv"  # consulta, motivo e tentativas de quem já falhou demais
TENTATIVAS_ARQUIVO = ESTADO / "tentativas.json"  # chave da faixa → tentativas e motivo
VARIANTES = ESTADO / "variantes.json"  # consulta original → consulta simples já tentada
VAZIAS_ARQUIVO = ESTADO / "rodadas-vazias.txt"  # rodadas seguidas sem baixar nada
SEM_DONO = ESTADO / "sem-dono"  # baixadas sem pasta na biblioteca (quarentena)
LIMIAR_TITULO = 0.6
LIMIAR_ARTISTA = 0.5
LOTE = 50
# O spotdl vaza um socket por busca: depois de umas centenas de faixas bate no
# limite de arquivos abertos e passa a falhar em silêncio ("Too many open files").
# Por isso o download roda em pedaços, cada um num processo novo, vigiado.
LOTE_DOWNLOAD = 150
TENTATIVAS = 4  # por faixa, antes de passar para a próxima
# Depois disto a faixa sai da fila para `desistidas.tsv`, com o motivo: 6 cabe no
# log de uma noite e cobre falha passageira do YouTube (`--meta` roda sozinho).
MAX_TENTATIVAS = 6
# Rodada que não baixa nada não pode repetir para sempre: 3 vazias seguidas e o
# serviço sai com 0 imprimindo o que sobrou e por quê (a unit só reinicia em falha).
RODADAS_VAZIAS = 3
META_PADRAO = 500  # a meta da unit (`--meta 500`); só para o `--status`
LIMITE_FDS = 65536  # teto do soft limit do filho (o hard limit manda)
USO_MAXIMO_FDS = 0.7  # acima disso o filho é reiniciado antes de travar
TEMPO_MAXIMO_PEDACO = 40 * 60  # segundos; pedaço que passa disso é morto
LRCLIB = "https://lrclib.net/api"
USER_AGENT = os.environ.get(
    "MML_CONTACT", "Produtividade/1.0 (https://github.com/org-exemplo)"
)

# Ordem de importância: primeiro a biblioteca curada, depois a cauda longa e,
# por último, o que nem está no ranking do mml.
PRIORIDADE = {
    "biblioteca (curada)": 0,
    "topo do ranking": 1,
    "cauda longa": 1,
    "título incerto": 2,
    "fora do mml": 3,
}


def carregar() -> list[dict]:
    if not BIBLIOTECA.is_file():
        sys.exit(f"não achei a biblioteca: {BIBLIOTECA}")
    dados = json.loads(BIBLIOTECA.read_text(encoding="utf-8"))
    return dados["musicas"]


def _carregar_json(caminho: Path, padrao):
    """JSON do estado; arquivo ausente ou truncado vale o padrão."""
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def faltando(limite: int | None) -> list[dict]:
    """Músicas sem áudio original, na ordem de importância."""
    itens = []
    for m in carregar():
        if m.get("audio_original", {}).get("existe"):
            continue
        artista = (m.get("artista") or "").strip()
        titulo = (m.get("titulo") or "").strip()
        if not artista or not titulo:
            continue
        ranking = m.get("ranking") or {}
        itens.append(
            {
                "pasta": m.get("pasta", ""),
                "artista": artista,
                "titulo": titulo,
                "ano": m.get("ano"),
                "decada": ranking.get("decada") or "",
                "rank": ranking.get("rank") or 10**9,
                "bucket": ranking.get("bucket") or "fora do mml",
                "query": f"{artista} - {titulo}",
            }
        )

    itens.sort(
        key=lambda x: (
            PRIORIDADE.get(x["bucket"], 9),
            x["decada"],
            x["rank"],
            x["artista"].lower(),
            x["titulo"].lower(),
        )
    )
    return itens[:limite] if limite else itens


def consultas_unicas(itens: list[dict]) -> list[str]:
    vistos: set[str] = set()
    saida: list[str] = []
    for item in itens:
        chave = item["query"].casefold()
        if chave not in vistos:
            vistos.add(chave)
            saida.append(item["query"])
    return saida


def _salvar_lote(consultas: list[str], destino: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [SPOTDL, "save", *consultas, "--save-file", str(destino)],
        capture_output=True,
        text=True,
    )


def _sim(a: str, b: str) -> float:
    a, b = _normalizar(a), _normalizar(b)
    if not a or not b:
        return 0.0
    contido = 0.9 if (a in b or b in a) else 0.0
    return max(difflib.SequenceMatcher(None, a, b).ratio(), contido)


_PARTE = re.compile(r"\b(?:pt|part)\s+\d+(?:\s+\d+)*")


def _normalizar_titulo(texto: str) -> str:
    """Como `_normalizar_frouxo`, mas sem cortar o "with" do título.

    O catálogo gruda parêntese/colchete ("(Remastered 2014)", "[1]"), um sufixo
    depois de " - " ("- Live On The Ed Sullivan Show") e às vezes um "feat."
    solto; isso sai. "with" fica, porque em título ele faz parte do nome
    ("Dance with Me, Henry").
    """
    texto = re.sub(r"[’‘'`´]", "", texto)
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    texto = re.sub(r"\(.*?\)|\[.*?\]", "", texto)
    texto = re.sub(r"\s-\s.*$", "", texto)
    texto = re.sub(r"\b(feat|ft|featuring)\b.*$", "", texto)
    return re.sub(r"[^a-z0-9]+", " ", texto).strip()


def _sem_parte(titulo: str) -> str:
    """Tira o lado da faixa: "What'd I Say, Pt. 1 & 2" vira "What'd I Say"."""
    return re.sub(r"\s+", " ", _PARTE.sub(" ", titulo)).strip()


def _partes(titulo: str) -> set[str]:
    """Números do lado declarado no título ("Pt. 1 & 2" → {'1', '2'})."""
    return set(re.findall(r"\d+", " ".join(_PARTE.findall(_normalizar_titulo(titulo)))))


def _numerais(titulo: str) -> set[str]:
    """Números e algarismos romanos do título: 'II' e 'III' são músicas diferentes.

    Sai do título já frouxo e sem o lado: "Manhã de Carnaval [1]" e "Moonglow
    and Theme from Picnic (Remastered 2014)" deixam de parecer outra versão.
    """
    base = _sem_parte(_normalizar_titulo(titulo))
    return set(re.findall(r"\b(?:\d+|i{1,3}|iv|vi{0,3}|ix|x)\b", base))


def _variantes_artista(artista: str) -> list[str]:
    """Formas de comparar o artista: inteiro, sem convidado e em outra ordem.

    "Ames <marca-impressora>s with Hugo Winterhalter" e "The Ames <marca-impressora>s" são o mesmo;
    "Gary & Bing Crosby" e "Bing & Gary Crosby" também. A forma estrita fica:
    o pedido pode trazer o artista entre parênteses ("Disney's Encanto (Sugey
    Torres)") e o Spotify devolver só o convidado.
    """
    estrito = _normalizar(artista)
    base = _normalizar_frouxo(artista)
    formas = [estrito, base, " ".join(sorted(base.split()))]
    sem_convidado = base.split(" & ")[0].strip()
    if sem_convidado and sem_convidado != base:
        formas.append(sem_convidado)
    return list(dict.fromkeys(forma for forma in formas if forma))


def _palavras_titulo(texto: str) -> str:
    """As palavras do título em ordem alfabética, sem o sufixo " - ...".

    Serve para o título que troca o apelido de lugar: "The Wallflower (Dance
    with Me, Henry)" e "Dance With Me, Henry (Wallflower)" têm as mesmas palavras.
    """
    texto = re.sub(r"[’‘'`´]", "", texto)
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    texto = re.sub(r"\s-\s.*$", "", texto)
    return " ".join(sorted(re.findall(r"[a-z0-9]+", texto)))


def _variantes_titulo(titulo: str) -> list[tuple[str, bool]]:
    """Formas de comparar o título: (texto, é frouxa).

    A frouxa perde parêntese, colchete e o sufixo " - ..." do catálogo; ela só
    vale quando as palavras em comum são a maioria (ver `_concordancia`). A
    forma com todas as palavras e a de palavras em ordem também entram, sem
    esse freio, para medley e apelido trocado de lugar.
    """
    base = _normalizar_titulo(titulo)
    formas = [
        (_normalizar(titulo), False),
        (base, True),
        (_sem_parte(base), True),
        (_palavras_titulo(titulo), False),
    ]
    return list(dict.fromkeys(forma for forma in formas if forma[0]))


def _concordancia(a: str, b: str) -> float:
    """Palavras em comum sobre o total (Jaccard).

    Serve de freio ao `_sim`: título curto contido em outro ("Batucada" em
    "Batucada Surgiu") passaria pelo rato de sequência e não é a mesma música.
    """
    palavras_a = set(re.findall(r"[a-z0-9]+", _normalizar(a)))
    palavras_b = set(re.findall(r"[a-z0-9]+", _normalizar(b)))
    if not palavras_a or not palavras_b:
        return 0.0
    return len(palavras_a & palavras_b) / len(palavras_a | palavras_b)


_RUIDO_ARTISTA = {
    "the", "a", "an", "and", "of", "with", "his", "her", "feat", "ft", "featuring",
    "e", "y", "de", "da", "do", "la", "el", "los", "las",
}


def _concordancia_artista(a: str, b: str) -> bool:
    """Artista e resultado têm alguma palavra de nome em comum.

    "The Friends" não ajuda "The Lonely Island" (só "the" em comum), mas
    "Sugey Torres" salva o pedido "Disney's Encanto (Sugey Torres)".
    """
    palavras_a = {p for p in re.findall(r"[a-z0-9]+", _normalizar(a))
                  if p not in _RUIDO_ARTISTA}
    palavras_b = {p for p in re.findall(r"[a-z0-9]+", _normalizar(b))
                  if p not in _RUIDO_ARTISTA}
    return bool(palavras_a & palavras_b)


def _semelhante_a_consulta(musica: dict, consulta: str) -> bool:
    """O spotdl devolve o que o Spotify achar: confere se é a música pedida.

    A comparação tolera o que o catálogo acrescenta — sufixo de remaster, "[1]",
    convidado no artista, lado "Pt. 1 & 2" —, mas não outro artista nem outra
    versão numerada de verdade ("Song II" ≠ "Song III").
    """
    q_artista, _, q_titulo = consulta.partition(" - ")
    titulo = musica.get("name", "")
    artistas = musica.get("artists") or [musica.get("artist", "")]
    alvos_artista = _variantes_artista(q_artista)
    alvos_titulo = _variantes_titulo(q_titulo)
    s_titulo = max(
        (_sim(forma_t, forma_q)
         for forma_t, frouxa_t in _variantes_titulo(titulo)
         for forma_q, frouxa_q in alvos_titulo
         if not (frouxa_t or frouxa_q) or _concordancia(forma_t, forma_q) > 0.5),
        default=0.0,
    )
    pares_artista = [(a, b) for a in artistas for b in alvos_artista]
    s_artista = max((_sim(a, b) for a, b in pares_artista), default=0.0)
    # Título praticamente igual salva o artista que só aparece no nome do disco
    # ("Disney's Hercules" × "Roger Bart"); fora disso, artista sem palavra em
    # comum não é o mesmo artista, por mais parecida que a grafia seja.
    if s_titulo < 0.95:
        s_artista = max(
            (_sim(a, b) for a, b in pares_artista if _concordancia_artista(a, b)),
            default=0.0,
        )
    if _numerais(titulo) != _numerais(q_titulo):
        return False
    # O lado só é exigido quando o pedido pede um: "Pt. 1" não aceita "Pt. 2".
    if _partes(q_titulo) and _partes(titulo) != _partes(q_titulo):
        return False
    sem_latim = not re.search("[a-z]", _normalizar(titulo))  # título em outro alfabeto
    if sem_latim:
        return s_artista >= 0.8
    return s_titulo >= LIMIAR_TITULO and s_artista >= LIMIAR_ARTISTA


def _consulta_simples(consulta: str) -> str:
    """Consulta mais simples para o que o catálogo atrapalha.

    "Doris Day with Paul Weston - A Guy Is a Guy" vira "Doris Day - A Guy Is a
    Guy"; "Georgia Gibbs - The Wallflower (Dance with Me, Henry)" perde o
    parêntese. Devolve "" quando não há o que simplificar.
    """
    artista, _, titulo = consulta.partition(" - ")
    artista = re.sub(
        r"\s+(?:with|feat\.?|ft\.?|featuring)\b.*$", "", artista, flags=re.IGNORECASE
    ).strip()
    titulo = re.sub(r"\s*[\(\[].*?[\)\]]", "", titulo).strip()
    titulo = re.sub(
        r"\s*[-,]\s*(?:pt|part)\.?\s*\d+(?:\s*(?:&|and)\s*\d+)*$",
        "",
        titulo,
        flags=re.IGNORECASE,
    ).strip()
    if not artista or not titulo:
        return ""
    simples = f"{artista} - {titulo}"
    return "" if simples.casefold() == consulta.casefold() else simples


def _casar_lote(lote: list[str], musicas: list[dict], pastas: dict[str, str]):
    """Liga cada música resolvida à consulta do lote que a gerou.

    Devolve (aceitas, rejeitadas); só as aceitas seguem para o download.
    """
    aceitas, rejeitadas = [], []
    for m in musicas:
        resultado = f"{m.get('artist', '')} - {m.get('name', '')}"
        consulta = max(lote, key=lambda q: _sim(resultado, q))
        if _semelhante_a_consulta(m, consulta):
            aceitas.append((m, consulta, pastas.get(consulta, "")))
        else:
            rejeitadas.append((m, consulta))
    return aceitas, rejeitadas


def _registrar_casamento(aceitas, rejeitadas, origem: dict[str, str] | None = None) -> None:
    """Grava o casamento (id → pasta) e as rejeitadas, sem repetir linha.

    `origem` liga a variante simples da consulta à consulta original: o
    `casamento.json` guarda a original em `consulta` e a que o Spotify achou em
    `consulta_spotify`, para `--organizar` e a fila continuarem lendo o de sempre.
    """
    origem = origem or {}
    casamento = _carregar_json(CASAMENTO, {})
    for m, consulta, pasta in aceitas:
        chave = m.get("song_id") or m.get("url")
        if not pasta and casamento.get(chave, {}).get("pasta"):
            continue  # não troca uma pasta conhecida por vazio
        original = origem.get(consulta, consulta)
        registro = {
            "pasta": pasta, "consulta": original,
            "artista": m.get("artist", ""), "titulo": m.get("name", ""),
        }
        if consulta != original:
            registro["consulta_spotify"] = consulta
        casamento[chave] = registro
    CASAMENTO.write_text(json.dumps(casamento, ensure_ascii=False, indent=1), encoding="utf-8")
    if rejeitadas:
        existentes = (
            set(REJEITADAS.read_text(encoding="utf-8").splitlines())
            if REJEITADAS.is_file() else set()
        )
        with open(REJEITADAS, "a", encoding="utf-8") as arquivo:
            for m, consulta in rejeitadas:
                linha = f"{consulta}\t{m.get('artist', '')} - {m.get('name', '')}\t{m.get('url', '')}"
                if linha not in existentes:
                    existentes.add(linha)
                    arquivo.write(linha + "\n")


def _variantes() -> dict[str, str]:
    """Consulta original → variante simples já tentada ("" = não há mais simples)."""
    return _carregar_json(VARIANTES, {})


def _com_variantes(lote: list[str], variantes: dict[str, str]) -> list[str]:
    """Lote com a variante logo depois da consulta que a pediu."""
    saida: list[str] = []
    for consulta in lote:
        saida.append(consulta)
        variante = variantes.get(consulta)
        if variante:
            saida.append(variante)
    return saida


def _pastas_com_variantes(pastas: dict[str, str], variantes: dict[str, str]) -> dict[str, str]:
    """A variante pede a mesma pasta da consulta original."""
    saida = dict(pastas)
    for consulta, pasta in pastas.items():
        if variantes.get(consulta):
            saida.setdefault(variantes[consulta], pasta)
    return saida


def _consultas_sem_resultado(lote: list[str], resolvidas: list[dict]) -> list[str]:
    """Consultas do lote que o Spotify não devolveu (nada casou com elas)."""
    casadas = set()
    for musica in resolvidas:
        resultado = f"{musica.get('artist', '')} - {musica.get('name', '')}"
        casadas.add(max(lote, key=lambda q: _sim(resultado, q)))
    return [consulta for consulta in lote if consulta not in casadas]


def _rejeitadas_por_consulta() -> dict[str, list[str]]:
    """Consulta → URLs já recusadas para ela (uma linha por faixa, sem repetir)."""
    if not REJEITADAS.is_file():
        return {}
    mapa: dict[str, list[str]] = {}
    for linha in REJEITADAS.read_text(encoding="utf-8").splitlines():
        partes = linha.split("\t")
        if len(partes) < 3 or not partes[2].startswith("https://open.spotify.com/track/"):
            continue
        urls = mapa.setdefault(partes[0], [])
        if partes[2] not in urls:
            urls.append(partes[2])
    return mapa


def _reabrir_rejeitadas(consulta: str, urls: list[str]) -> list[dict]:
    """Traz de volta, pelo URL, o que já tinha sido recusado para esta consulta.

    Os lotes antigos foram podados das rejeitadas; sem isso, a faixa certa que só
    foi barrada pelo sufixo de catálogo nunca voltaria sem uma busca nova.
    """
    if not urls:
        return []
    tmp = ESTADO / ("_rejeitada-" + hashlib.sha1(consulta.encode()).hexdigest()[:10] + ".spotdl")
    tmp.unlink(missing_ok=True)
    resultado = _salvar_lote(urls, tmp)
    musicas = _carregar_json(tmp, []) if resultado.returncode == 0 else []
    if resultado.returncode != 0:
        # Um URL fora do ar não pode derrubar os outros: insiste um a um.
        musicas = []
        for url in urls:
            tmp.unlink(missing_ok=True)
            um = _salvar_lote([url], tmp)
            if um.returncode == 0:
                musicas.extend(_carregar_json(tmp, []))
            time.sleep(0.5)
    tmp.unlink(missing_ok=True)
    return musicas


def _resolver_faltantes(
    lote: list[str], resolvidas: list[dict], variantes: dict[str, str]
) -> tuple[list[dict], dict[str, str]]:
    """Resolve de novo, uma vez por consulta, o que o lote não trouxe.

    Consulta sem resultado reabre as rejeitadas dela pelo URL e ganha a variante
    simples (sem "with ...", sem parêntese); sem variante possível, tenta a
    consulta exata uma vez. O que foi tentado fica em `variantes.json` para não
    repetir toda rodada.
    """
    pendentes = [
        consulta
        for consulta in _consultas_sem_resultado(_com_variantes(lote, variantes), resolvidas)
        if consulta not in variantes
    ]
    if not pendentes:
        return [], variantes
    rejeitadas = _rejeitadas_por_consulta()
    novas: list[dict] = []
    tentadas = dict(variantes)
    for consulta in pendentes:
        novas.extend(_reabrir_rejeitadas(consulta, rejeitadas.get(consulta, [])))
        variante = _consulta_simples(consulta)
        alvo = variante or consulta
        tmp = ESTADO / ("_variante-" + hashlib.sha1(alvo.encode()).hexdigest()[:10] + ".spotdl")
        tmp.unlink(missing_ok=True)
        resultado = _salvar_lote([alvo], tmp)
        musicas: list[dict] = []
        if resultado.returncode == 0 and tmp.is_file():
            musicas = _carregar_json(tmp, [])
        tmp.unlink(missing_ok=True)
        tentadas[consulta] = variante
        if not musicas:
            print(
                f"  sem resultado: {consulta}"
                + (f" (variante: {variante})" if variante else ""),
                file=sys.stderr,
                flush=True,
            )
            continue
        novas.extend(musicas)
        time.sleep(0.5)
    VARIANTES.write_text(
        json.dumps(tentadas, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return novas, tentadas


def _processar_lote(
    lote: list[str],
    resolvidas: list[dict],
    pastas: dict[str, str],
    destino: Path,
    tentar_novamente: bool = True,
) -> None:
    """Confere o lote com a consulta e guarda o que passou.

    O lote guarda também o que foi rejeitado: é dele que o re-casamento das
    próximas rodadas tira as rejeitadas que a comparação nova aceita.
    """
    variantes = _variantes()
    expandido = _com_variantes(lote, variantes)
    pastas_expandidas = _pastas_com_variantes(pastas, variantes)
    origem = {variante: consulta for consulta, variante in variantes.items() if variante}
    aceitas, rejeitadas = _casar_lote(expandido, resolvidas, pastas_expandidas)
    _registrar_casamento(aceitas, rejeitadas, origem)
    if rejeitadas:
        print(f"  {len(rejeitadas)} rejeitada(s) por não se parecer com a consulta "
              f"(ver {REJEITADAS.name})", flush=True)
    if not tentar_novamente:
        return
    novas, variantes = _resolver_faltantes(expandido, resolvidas, variantes)
    if not novas:
        return
    expandido = _com_variantes(lote, variantes)
    pastas_expandidas = _pastas_com_variantes(pastas, variantes)
    origem = {variante: consulta for consulta, variante in variantes.items() if variante}
    aceitas, rejeitadas = _casar_lote(expandido, novas, pastas_expandidas)
    _registrar_casamento(aceitas, rejeitadas, origem)
    if aceitas:
        # Fica no mesmo lote para o re-casamento das próximas rodadas e para a
        # lista de download (`carregar_resolvidas`) enxergar a faixa.
        resolvidas = resolvidas + [m for m, _, _ in aceitas]
    destino.write_text(
        json.dumps(resolvidas, ensure_ascii=False, indent=1), encoding="utf-8"
    )


def resolver(consultas: list[str], forcar: bool, pastas: dict[str, str] | None = None) -> Path:
    ESTADO.mkdir(parents=True, exist_ok=True)
    pastas = pastas or {}
    lotes = [consultas[i : i + LOTE] for i in range(0, len(consultas), LOTE)]
    for numero, lote in enumerate(lotes):
        assinatura = hashlib.sha1("\n".join(lote).encode()).hexdigest()[:12]
        destino = ESTADO / f"lote-{numero:04d}-{assinatura}.spotdl"
        if destino.exists() and not forcar:
            # Lote resolvido antes do `casamento.json`: sem a ligação consulta →
            # pasta a fila do serviço fica vazia. Registra as aceitas e segue.
            resolvidas = _carregar_json(destino, [])
            _processar_lote(lote, resolvidas, pastas, destino)
            continue
        print(f"[{numero + 1}/{len(lotes)}] resolvendo {len(lote)} consultas", flush=True)
        destino.unlink(missing_ok=True)
        resultado = _salvar_lote(lote, destino)
        if resultado.returncode != 0:
            print(
                f"lote {numero + 1} falhou; tentando de novo em 20 s "
                f"({resultado.stderr.strip()[-300:]})",
                file=sys.stderr,
                flush=True,
            )
            time.sleep(20)
            destino.unlink(missing_ok=True)
            resultado = _salvar_lote(lote, destino)

        if resultado.returncode != 0:
            # Uma consulta ruim derruba o lote inteiro: resolve uma a uma e
            # registra as que falharem, em vez de abortar a biblioteca toda.
            print(
                f"lote {numero + 1} falhou de novo; resolvendo uma a uma",
                file=sys.stderr,
                flush=True,
            )
            musicas_lote: list[dict] = []
            falhas: list[str] = []
            for consulta in lote:
                tmp = ESTADO / (
                    "_uma-"
                    + hashlib.sha1(consulta.encode()).hexdigest()[:10]
                    + ".spotdl"
                )
                tmp.unlink(missing_ok=True)
                r = _salvar_lote([consulta], tmp)
                if r.returncode == 0 and tmp.is_file():
                    musicas_lote.extend(json.loads(tmp.read_text(encoding="utf-8")))
                else:
                    falhas.append(consulta)
                    print(f"  sem resolver: {consulta}", file=sys.stderr, flush=True)
                tmp.unlink(missing_ok=True)
                time.sleep(0.5)
            destino.write_text(
                json.dumps(musicas_lote, ensure_ascii=False, indent=1),
                encoding="utf-8",
            )
            if falhas:
                with open(
                    ESTADO / "falhas-resolucao.txt", "a", encoding="utf-8"
                ) as arquivo:
                    arquivo.write("\n".join(falhas) + "\n")
            print(
                f"  lote {numero + 1}: {len(musicas_lote)} resolvidas, "
                f"{len(falhas)} sem resolver",
                flush=True,
            )

        if destino.is_file():
            resolvidas = _carregar_json(destino, [])
            _processar_lote(
                lote, resolvidas, pastas, destino,
                # Se o lote caiu duas vezes, foi o Spotify/YouTube: não insiste
                # consulta a consulta agora, só na próxima rodada.
                tentar_novamente=resultado.returncode == 0,
            )

    musicas: list[dict] = []
    vistos: set[str] = set()
    aceitas_json = json.loads(CASAMENTO.read_text(encoding="utf-8")) if CASAMENTO.is_file() else {}
    for arquivo in sorted(ESTADO.glob("lote-*.spotdl")):
        for musica in json.loads(arquivo.read_text(encoding="utf-8")):
            chave = musica.get("song_id") or musica.get("url")
            if chave in vistos or not _foi_aceita(musica, aceitas_json):
                continue
            vistos.add(chave)
            musicas.append(musica)

    lista = ESTADO / "lista.spotdl"
    lista.write_text(
        json.dumps(musicas, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"lista resolvida: {len(musicas)} músicas → {lista}", flush=True)
    return lista


def _urls_com_erro(erros: Path) -> set[str]:
    if not erros.is_file():
        return set()
    return set(re.findall(r"https://open\.spotify\.com/track/[A-Za-z0-9]+",
                          erros.read_text(encoding="utf-8", errors="replace")))


def _elevar_limite_fds() -> None:
    """Roda no filho, antes do exec: sobe o soft limit de arquivos abertos."""
    _, duro = resource.getrlimit(resource.RLIMIT_NOFILE)
    alvo = LIMITE_FDS if duro == resource.RLIM_INFINITY else min(LIMITE_FDS, duro)
    resource.setrlimit(resource.RLIMIT_NOFILE, (alvo, duro))


def _fds_abertos(pid: int) -> int:
    try:
        return len(os.listdir(f"/proc/{pid}/fd"))
    except OSError:
        return 0


def _rodar_vigiado(comando: list[str]) -> str:
    """Roda o spotdl e o mata se vazar descritores ou passar do tempo.

    Devolve "ok", "erro" (saiu com código != 0), "vazou" ou "demorou".
    """
    filho = subprocess.Popen(comando, preexec_fn=_elevar_limite_fds, start_new_session=True)
    inicio = time.monotonic()
    veredito = "ok"
    try:
        while filho.poll() is None:
            time.sleep(5)
            if filho.poll() is not None:
                break
            try:
                with open(f"/proc/{filho.pid}/limits", encoding="utf-8") as f:
                    linha = next(l for l in f if l.startswith("Max open files"))
                limite = int(linha.split()[3])
            except (OSError, StopIteration, ValueError):
                limite = LIMITE_FDS
            if _fds_abertos(filho.pid) > limite * USO_MAXIMO_FDS:
                veredito = "vazou"
            elif time.monotonic() - inicio > TEMPO_MAXIMO_PEDACO:
                veredito = "demorou"
            if veredito != "ok":
                os.killpg(filho.pid, signal.SIGTERM)
                try:
                    filho.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    os.killpg(filho.pid, signal.SIGKILL)
                    filho.wait()
                return veredito
    except BaseException:
        # Ctrl-C ou erro nosso: não deixa o spotdl órfão para trás.
        try:
            os.killpg(filho.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        raise
    return "ok" if filho.returncode == 0 else "erro"


def _comando_download(lista: Path, erros: Path) -> list[str]:
    comando = [
        SPOTDL, "download", str(lista),
        "--output", str(DESTINO / TEMPLATE),
        "--format", "opus", "--bitrate", "disable",
        "--overwrite", "skip",
        "--print-errors", "--save-errors", str(erros),
    ]
    if COOKIES:
        comando += ["--yt-dlp-args", f"--cookies-from-browser {COOKIES}"]
    return comando


def baixar(lista: Path, tentativa: int = 1) -> None:
    DESTINO.mkdir(parents=True, exist_ok=True)
    erros = ESTADO / "erros.txt"
    musicas = json.loads(lista.read_text(encoding="utf-8"))
    erros.unlink(missing_ok=True)  # senão um erro antigo faz o retry repetir faixas boas
    parte_lista = ESTADO / "download-parte.spotdl"
    parte_erros = ESTADO / "erros-parte.txt"
    interrompidos: list[str] = []
    for ini in range(0, len(musicas), LOTE_DOWNLOAD):
        parte = musicas[ini:ini + LOTE_DOWNLOAD]
        rotulo = f"{ini + 1}-{ini + len(parte)}/{len(musicas)}"
        parte_lista.write_text(json.dumps(parte, ensure_ascii=False, indent=1),
                               encoding="utf-8")
        comando = _comando_download(parte_lista, parte_erros)
        for rodada in (1, 2):  # vazou/demorou: refaz o pedaço uma vez (skip pula o que veio)
            parte_erros.unlink(missing_ok=True)
            print(f"baixando {rotulo}…", flush=True)
            veredito = _rodar_vigiado(comando)
            if veredito in ("ok", "erro"):
                break
            print(f"pedaço {rotulo}: {veredito}; reiniciando o spotdl", flush=True)
        else:
            interrompidos.append(rotulo)
        if veredito == "erro":
            print(f"pedaço {rotulo}: spotdl saiu com erro; seguindo", flush=True)
        if parte_erros.is_file():
            with erros.open("a", encoding="utf-8") as saida:
                saida.write(parte_erros.read_text(encoding="utf-8", errors="replace"))
                saida.write("\n")
    parte_lista.unlink(missing_ok=True)
    parte_erros.unlink(missing_ok=True)
    if interrompidos:
        sys.exit(f"pedaços que não terminaram: {', '.join(interrompidos)}; "
                 "rode de novo para retomar")

    if tentativa == 1:
        falhas = _urls_com_erro(erros)
        pendentes = [m for m in musicas if m.get("url") in falhas]
        if pendentes:
            print(f"{len(pendentes)} faixas falharam; nova tentativa em 60 s", flush=True)
            time.sleep(60)
            retry = ESTADO / "lista-retry.spotdl"
            retry.write_text(json.dumps(pendentes, ensure_ascii=False, indent=1),
                             encoding="utf-8")
            baixar(retry, tentativa=2)


def _foi_aceita(musica: dict, casamento: dict) -> bool:
    """Só vale o que passou na conferência com a consulta (está no `casamento.json`).

    Lotes antigos guardam tudo o que o Spotify devolveu, inclusive cover e outro
    artista; sem esta barreira o retry e o download completo baixam esse lixo.
    """
    return (musica.get("song_id") or musica.get("url")) in casamento


def carregar_resolvidas() -> dict[str, dict]:
    """URL do Spotify → música resolvida e aceita, de todos os lotes."""
    musicas: dict[str, dict] = {}
    casamento = (json.loads(CASAMENTO.read_text(encoding="utf-8"))
                 if CASAMENTO.is_file() else {})
    for arquivo in sorted(ESTADO.glob("lote-*.spotdl")):
        try:
            for m in json.loads(arquivo.read_text(encoding="utf-8")):
                url = m.get("url")
                if url and url not in musicas and _foi_aceita(m, casamento):
                    musicas[url] = m
        except Exception:
            continue
    return musicas


def retry_erros(rodadas: int = 3) -> None:
    """Refaz as faixas que ficaram em `erros.txt`, com pausas crescentes."""
    esperas = [60, 600, 1800]
    for rodada in range(1, rodadas + 1):
        falhas = _urls_com_erro(ESTADO / "erros.txt")
        if not falhas:
            print("retry: nenhuma falha pendente", flush=True)
            return
        todas = carregar_resolvidas()
        pendentes = [todas[u] for u in sorted(falhas) if u in todas]
        if not pendentes:
            print(f"retry: {len(falhas)} URL(s) com erro fora das listas resolvidas",
                  flush=True)
            return
        print(f"retry {rodada}/{rodadas}: {len(pendentes)} faixas", flush=True)
        lista = ESTADO / "lista-retry.spotdl"
        lista.write_text(json.dumps(pendentes, ensure_ascii=False, indent=1),
                         encoding="utf-8")
        baixar(lista, tentativa=2)
        if rodada < rodadas:
            espera = esperas[min(rodada - 1, len(esperas) - 1)]
            print(f"retry: aguardando {espera}s antes da próxima", flush=True)
            time.sleep(espera)


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    texto = re.sub(r"[^a-z0-9]+", " ", texto.lower())
    return re.sub(r"\s+", " ", texto).strip()


def _normalizar_frouxo(texto: str) -> str:
    """Como `_normalizar`, mas ignora o que o Spotify acrescenta ao título.

    "Jump - 2015 Remaster", "Insônia - Ao Vivo", "Song (feat. X)" e o apóstrofo
    curvo da biblioteca viram o mesmo texto que o título original.
    """
    texto = re.sub(r"[’‘'`´]", "", texto)
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    texto = re.sub(r"\(.*?\)|\[.*?\]", "", texto)
    texto = re.sub(r"\s-\s.*$", "", texto)
    texto = re.sub(r"\b(feat|ft|featuring|with)\b.*$", "", texto)
    return re.sub(r"[^a-z0-9]+", " ", texto).strip()


def _indice_biblioteca() -> dict[str, list[dict]]:
    indice: dict[str, list[dict]] = {}
    for musica in carregar():
        indice.setdefault(_normalizar(musica.get("artista", "")), []).append(musica)
    return indice


def _capa_biblioteca(artista: str, titulo: str, indice: dict[str, list[dict]]) -> Path | None:
    """Capa quadrada grande que a biblioteca já tem para esta música."""
    candidatos = list(indice.get(_normalizar(artista), []))
    if not candidatos:
        alvo_artista = _normalizar(artista)
        for chave, lista in indice.items():
            if alvo_artista and (alvo_artista in chave or chave in alvo_artista):
                candidatos += lista

    titulos = {_normalizar(titulo), _normalizar(titulo.split(" - ")[0])}
    for musica in candidatos:
        if _normalizar(musica.get("titulo", "")) not in titulos:
            continue
        arquivo = (musica.get("capa") or {}).get("arquivo")
        if not arquivo:
            continue
        caminho = BIBLIOTECA_RAIZ / musica.get("pasta", "") / arquivo
        if caminho.is_file():
            return caminho
    return None


def _tags_audio(arquivo: Path) -> dict[str, str]:
    resultado = subprocess.run(
        [
            FFPROBE,
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream_tags=artist,title",
            "-of",
            "json",
            str(arquivo),
        ],
        capture_output=True,
        text=True,
    )
    try:
        return json.loads(resultado.stdout)["streams"][0].get("tags", {})
    except (IndexError, KeyError, json.JSONDecodeError):
        return {}


def _area_imagem(caminho: Path) -> int:
    """Área (px²) da primeira imagem — funciona para .jpg e para a capa no opus."""
    resultado = subprocess.run(
        [
            FFPROBE,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=p=0",
            str(caminho),
        ],
        capture_output=True,
        text=True,
    )
    try:
        largura, altura = resultado.stdout.strip().split(",")[:2]
        return int(largura) * int(altura)
    except (ValueError, AttributeError):
        return 0


def _com_ext(base: Path, ext: str) -> Path:
    """`base` + extensão, sem perder os pontos do título.

    `Path.with_suffix` troca tudo depois do último ponto: "Rockabye (feat. X)"
    viraria "Rockabye (feat.jpg" e o arquivo nunca era encontrado.
    """
    return Path(str(base) + ext)


def separar_capas(forcar: bool = False) -> None:
    """Grava a capa como `.jpg` irmão do áudio.

    O UltraStar lê a imagem como arquivo ao lado do áudio, não da arte
    embutida. Prefere a capa quadrada grande que a biblioteca já tem (CAA,
    normalmente 1200 px); se a música não estiver na biblioteca, extrai a
    embutida do opus. A arte embutida é mantida (2/11/2026).
    """
    arquivos = sorted(DESTINO.rglob("*.opus")) if DESTINO.exists() else []
    indice = _indice_biblioteca()
    da_biblioteca = extraidas = puladas = falhas = 0
    for audio in arquivos:
        capa = _com_ext(audio.with_suffix(""), ".jpg")

        tags = _tags_audio(audio)
        grande = _capa_biblioteca(tags.get("artist", ""), tags.get("title", ""), indice)
        area_atual = _area_imagem(capa) if capa.is_file() else 0
        area_grande = _area_imagem(grande) if grande is not None else 0
        area_embutida = _area_imagem(audio)
        melhor = max(area_grande, area_embutida)

        if not forcar and area_atual >= melhor:
            puladas += 1
            continue
        if grande is not None and area_grande >= area_embutida:
            shutil.copy2(grande, capa)
            da_biblioteca += 1
            continue

        resultado = subprocess.run(
            [
                FFMPEG,
                "-y",
                "-v",
                "error",
                "-i",
                str(audio),
                "-map",
                "0:v:0",
                "-c:v",
                "copy",
                str(capa),
            ],
            capture_output=True,
            text=True,
        )
        if resultado.returncode != 0 or not capa.is_file() or capa.stat().st_size == 0:
            if capa.is_file() and capa.stat().st_size == 0:
                capa.unlink()
            falhas += 1
            print(f"sem capa: {audio} — {resultado.stderr.strip()[:200]}", file=sys.stderr)
            continue
        extraidas += 1
    print(
        f"capas: {da_biblioteca} da biblioteca, {extraidas} extraídas, "
        f"{puladas} já existiam, {falhas} sem capa"
    )


def _duracao(arquivo: Path) -> float:
    resultado = subprocess.run(
        [
            FFPROBE,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            str(arquivo),
        ],
        capture_output=True,
        text=True,
    )
    try:
        return float(resultado.stdout.strip())
    except ValueError:
        return 0.0


def _http_json(url: str, tentativas: int = 3):
    pedido = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for tentativa in range(tentativas):
        try:
            with urllib.request.urlopen(pedido, timeout=20) as resposta:
                return json.loads(resposta.read().decode("utf-8"))
        except urllib.error.HTTPError as erro:
            if erro.code == 404:
                return None
            if erro.code in (429, 500, 502, 503) and tentativa < tentativas - 1:
                time.sleep(5 * (tentativa + 1))
                continue
            print(f"LRCLIB {erro.code}: {url}", file=sys.stderr)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as erro:
            if tentativa < tentativas - 1:
                time.sleep(5 * (tentativa + 1))
                continue
            print(f"LRCLIB falhou: {erro}", file=sys.stderr)
        return None
    return None


def _titulo_limpo(titulo: str) -> str:
    """Tira sufixos de versão que o Spotify põe no nome (" - Remastered 2015")."""
    limpo = titulo.split(" - ")[0].strip()
    return limpo or titulo


def _buscar_letra(artista: str, titulo: str, duracao: float):
    titulos = [titulo]
    limpo = _titulo_limpo(titulo)
    if limpo != titulo:
        titulos.append(limpo)

    for candidato in titulos:
        base = {"artist_name": artista, "track_name": candidato}
        if duracao:
            consulta = {**base, "duration": int(round(duracao))}
            resposta = _http_json(f"{LRCLIB}/get?{urllib.parse.urlencode(consulta)}")
            if isinstance(resposta, dict) and (
                resposta.get("syncedLyrics") or resposta.get("plainLyrics")
            ):
                return resposta
        resposta = _http_json(f"{LRCLIB}/get?{urllib.parse.urlencode(base)}")
        if isinstance(resposta, dict) and (
            resposta.get("syncedLyrics") or resposta.get("plainLyrics")
        ):
            return resposta

    resultados = _http_json(
        f"{LRCLIB}/search?{urllib.parse.urlencode({'q': f'{artista} {limpo}'})}"
    )
    if not isinstance(resultados, list) or not resultados:
        return None
    alvo_artista = _normalizar(artista)
    alvos_titulo = {_normalizar(t) for t in titulos}
    exatos = [
        r
        for r in resultados
        if _normalizar(r.get("artistName", "")) == alvo_artista
        and _normalizar(r.get("trackName", "")) in alvos_titulo
    ]
    candidatos = exatos or resultados
    if duracao:
        candidatos.sort(key=lambda r: abs((r.get("duration") or 0) - duracao))
    return candidatos[0]


def letras(forcar: bool = False) -> None:
    """Baixa a letra do LRCLIB e grava `.lrc` (sincronizada) e/ou `.txt`."""
    arquivos = sorted(DESTINO.rglob("*.opus")) if DESTINO.exists() else []
    sincronizadas = simples = puladas = falhas = 0
    sem_letra: list[tuple[str, str, str]] = []
    for audio in arquivos:
        lrc = _com_ext(audio.with_suffix(""), ".lrc")
        txt = _com_ext(audio.with_suffix(""), ".txt")
        if not forcar and (lrc.is_file() or txt.is_file()):
            puladas += 1
            continue
        tags = _tags_audio(audio)
        artista = tags.get("artist", "")
        titulo = tags.get("title", "")
        if not artista or not titulo:
            falhas += 1
            sem_letra.append((artista, titulo, str(audio)))
            continue
        letra = _buscar_letra(artista, titulo, _duracao(audio))
        if not letra or not (letra.get("syncedLyrics") or letra.get("plainLyrics")):
            falhas += 1
            sem_letra.append((artista, titulo, str(audio)))
            continue
        if letra.get("syncedLyrics"):
            lrc.write_text(letra["syncedLyrics"], encoding="utf-8")
            sincronizadas += 1
        if letra.get("plainLyrics"):
            txt.write_text(letra["plainLyrics"], encoding="utf-8")
            simples += 1
        time.sleep(0.3)

    if sem_letra:
        with open(ESTADO / "letras-faltando.tsv", "w", encoding="utf-8") as arquivo:
            for artista, titulo, caminho in sem_letra:
                arquivo.write(f"{artista}\t{titulo}\t{caminho}\n")
    print(
        f"letras: {sincronizadas} .lrc, {simples} .txt, "
        f"{puladas} já existiam, {falhas} sem letra"
    )


def _tentativas() -> dict[str, dict]:
    return _carregar_json(TENTATIVAS_ARQUIVO, {})


def _desistidas_linhas() -> list[tuple[str, str, int]]:
    """(consulta, motivo, tentativas) de `desistidas.tsv`."""
    if not DESISTIDAS.is_file():
        return []
    linhas = []
    for linha in DESISTIDAS.read_text(encoding="utf-8").splitlines():
        partes = linha.split("\t")
        if len(partes) < 3 or not partes[0].strip():
            continue
        linhas.append((partes[0], partes[1], int(partes[2]) if partes[2].isdigit() else 0))
    return linhas


def _desistidas() -> set[str]:
    return {consulta for consulta, _, _ in _desistidas_linhas()}


def _desistir(consulta: str, motivo: str, tentativas: int) -> None:
    """Registra a desistência uma vez só: a faixa não volta sozinha."""
    if consulta in _desistidas():
        return
    with open(DESISTIDAS, "a", encoding="utf-8") as arquivo:
        arquivo.write(f"{consulta}\t{motivo}\t{tentativas}\n")


def _anotar_tentativa(chave: str, consulta: str, pasta: str, motivo: str) -> None:
    """Soma uma falha da faixa; ao bater MAX_TENTATIVAS ela sai da fila."""
    tentativas = _tentativas()
    atual = tentativas.get(
        chave, {"consulta": consulta, "pasta": pasta, "motivo": motivo, "tentativas": 0}
    )
    atual.update({"consulta": consulta, "pasta": pasta, "motivo": motivo})
    atual["tentativas"] = int(atual.get("tentativas", 0)) + 1
    if atual["tentativas"] >= MAX_TENTATIVAS:
        _desistir(consulta, motivo, atual["tentativas"])
        tentativas.pop(chave, None)
        print(f"desistindo: {consulta} — {motivo} ({atual['tentativas']} tentativas)",
              flush=True)
    else:
        tentativas[chave] = atual
    TENTATIVAS_ARQUIVO.write_text(
        json.dumps(tentativas, ensure_ascii=False, indent=1), encoding="utf-8"
    )


def _podar_tentativas(pendentes: set[str]) -> None:
    """Descarta o contador de quem já tem áudio (ou saiu da biblioteca)."""
    tentativas = _tentativas()
    ficam = {chave: dado for chave, dado in tentativas.items()
             if dado.get("pasta") in pendentes}
    if len(ficam) != len(tentativas):
        TENTATIVAS_ARQUIVO.write_text(
            json.dumps(ficam, ensure_ascii=False, indent=1), encoding="utf-8"
        )


def _rodadas_vazias() -> int:
    try:
        return int(VAZIAS_ARQUIVO.read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        return 0


def _gravar_vazias(quantas: int) -> None:
    VAZIAS_ARQUIVO.write_text(f"{quantas}\n", encoding="utf-8")


def _sem_progresso(vazias: int, meta: int) -> tuple[int, bool]:
    """Conta a rodada vazia; no limite, imprime o resumo e manda parar."""
    vazias += 1
    _gravar_vazias(vazias)
    if vazias < RODADAS_VAZIAS:
        print(f"nada baixou nesta rodada ({vazias}/{RODADAS_VAZIAS} vazias); "
              "espera 30 min antes de voltar ao começo", flush=True)
        return vazias, False
    print(f"{vazias} rodadas seguidas sem baixar nada; parando (só reinicia em falha). "
          "Sobrou:", flush=True)
    _resumo_pendencias(meta)
    return vazias, True


def _resumo_pendencias(meta: int) -> None:
    """O que falta por década e quem já desistiu, com motivo (log de terminal)."""
    total, com = _contagem_decadas()
    for decada in sorted(total):
        falta = total[decada] - com.get(decada, 0)
        if not falta:
            continue
        nota = "" if total[decada] >= meta else " (não alcança a meta)"
        print(f"  {decada}: {falta} de {total[decada]} sem áudio{nota}")
    desistidas = _desistidas_linhas()
    if not desistidas:
        print("desistidas: nenhuma")
        return
    print(f"desistidas: {len(desistidas)}")
    for consulta, motivo, tentativas in desistidas:
        print(f"  {consulta} — {motivo} ({tentativas}x)")


def status(meta: int = META_PADRAO) -> None:
    itens = faltando(None)
    arquivos = list(DESTINO.rglob("*.opus")) if DESTINO.exists() else []
    tamanho = sum(a.stat().st_size for a in arquivos)
    print(f"biblioteca:            {len(carregar())} músicas")
    print(f"sem áudio original:    {len(itens)}")
    print(f"áudio no destino:      {len(arquivos)} arquivos ({tamanho / 2**30:.1f} GiB)")
    lista = ESTADO / "lista.spotdl"
    if lista.exists():
        print(f"resolvidas p/ spotdl:  {len(json.loads(lista.read_text(encoding='utf-8')))}")
    print(f"falta por década (meta {meta}):")
    _resumo_pendencias(meta)


def _area(caminho: Path) -> int:
    try:
        from PIL import Image
        with Image.open(caminho) as imagem:
            return imagem.size[0] * imagem.size[1]
    except Exception:
        return caminho.stat().st_size


def _mesma_musica(a: Path, b: Path) -> bool:
    """Mesmo áudio (mesma duração), mesmo que os bytes mudem.

    O spotdl re-baixa a faixa em outra rodada e o opus sai com bytes
    diferentes (tags, metadados), mas com a duração idêntica.
    """
    duracao_a, duracao_b = _duracao(a), _duracao(b)
    return duracao_a > 0 and abs(duracao_a - duracao_b) < 0.5


def _levar_sobras(base: Path, destino: Path) -> None:
    """Move letras e capa do download para junto do áudio, sem sobrescrever nada."""
    for ext, sufixo in ((".lrc", ".lrc"), (".txt", ".letra.txt")):
        origem = _com_ext(base, ext)
        if origem.exists() and not Path(str(destino) + sufixo).exists():
            shutil.move(origem, str(destino) + sufixo)
    capa = _com_ext(base, ".jpg")
    if capa.exists():
        atual = Path(str(destino) + ".jpg")
        if atual.exists() and _area(atual) >= _area(capa):
            capa.unlink()
        else:
            shutil.move(capa, atual)


def organizar() -> None:
    """Move o que o spotdl baixou para a pasta de cada música e registra no json.

    Usa o `casamento.json` (feito na resolução, consulta → pasta), sem casar por
    aproximação depois. O que não tem pasta vai para `sem-dono/`, não é apagado.
    """
    if not CASAMENTO.is_file():
        sys.exit(f"sem {CASAMENTO}: rode a resolução antes")
    casamento = json.loads(CASAMENTO.read_text(encoding="utf-8"))
    por_nome = {
        (_normalizar(c["artista"]), _normalizar(c["titulo"])): c["pasta"]
        for c in casamento.values() if c.get("pasta")
    }
    # O arquivo leva o título do Spotify ("Hotel California - 2013 Remaster"), que
    # nem sempre é o da biblioteca: casa também pelo nome que o spotdl resolveu.
    for m in carregar_resolvidas().values():
        pasta_m = (casamento.get(m.get("song_id")) or {}).get("pasta")
        if pasta_m:
            por_nome.setdefault((_normalizar(m.get("artist", "")),
                                 _normalizar(m.get("name", ""))), pasta_m)
    # Último recurso: casa pelo nome sem sufixo, só quando é inequívoco (uma pasta só).
    frouxo: dict[tuple[str, str], set[str]] = {}
    for m in carregar():
        chave = (_normalizar_frouxo(m.get("artista", "")), _normalizar_frouxo(m.get("titulo", "")))
        frouxo.setdefault(chave, set()).add(m["pasta"])
    movidas = orfas = repetidas = divergentes = 0
    fontes = [(DESTINO, a) for a in sorted(DESTINO.rglob("*.opus"))]
    # o que já foi para sem-dono ganha outra chance, agora que o casamento melhorou
    fontes += [(SEM_DONO, a) for a in sorted(SEM_DONO.rglob("*.opus"))]
    for raiz, audio in fontes:
        partes = audio.relative_to(raiz).parts
        pasta = por_nome.get((_normalizar(partes[0]), _normalizar(audio.stem)))
        if not pasta:
            candidatas = frouxo.get((_normalizar_frouxo(partes[0]), _normalizar_frouxo(audio.stem)), set())
            pasta = next(iter(candidatas)) if len(candidatas) == 1 else None
        base = audio.with_suffix("")
        if not pasta or not (BIBLIOTECA_RAIZ / pasta).is_dir():
            if raiz == SEM_DONO:
                continue
            alvo = SEM_DONO / audio.parent.relative_to(DESTINO)
            alvo.mkdir(parents=True, exist_ok=True)
            for ext in (".opus", ".lrc", ".txt", ".jpg"):
                if _com_ext(base, ext).exists():
                    shutil.move(_com_ext(base, ext), alvo / (base.name + ext))
            orfas += 1
            continue
        destino = BIBLIOTECA_RAIZ / pasta / pasta
        audio_destino = Path(str(destino) + ".opus")
        if audio_destino.exists():
            # A pasta já tem áudio: o download é sobra de uma rodada anterior.
            # Se for o mesmo arquivo, apaga (o `--overwrite skip` não vê a pasta
            # de passagem, então isso acontece toda vez que a fila volta ao começo).
            if _mesma_musica(audio, audio_destino):
                _levar_sobras(base, destino)
                audio.unlink()
                repetidas += 1
                continue
            # Versão diferente (outra duração/qualidade): não apaga, põe de quarentena.
            if raiz == SEM_DONO:
                continue  # já está em quarentena
            alvo = SEM_DONO / audio.parent.relative_to(raiz)
            alvo.mkdir(parents=True, exist_ok=True)
            for ext in (".opus", ".lrc", ".txt", ".jpg"):
                if _com_ext(base, ext).exists():
                    shutil.move(_com_ext(base, ext), alvo / (base.name + ext))
            divergentes += 1
            continue
        shutil.move(audio, audio_destino)
        _levar_sobras(base, destino)
        movidas += 1
    for pasta in sorted(DESTINO.rglob("*"), reverse=True):
        if pasta.is_dir():
            try:
                pasta.rmdir()
            except OSError:
                pass
    print(f"organizadas: {movidas}; repetidas apagadas: {repetidas}; "
          f"versões divergentes em {SEM_DONO.name}/: {divergentes}; "
          f"sem dono (em {SEM_DONO.name}/): {orfas}", flush=True)
    registrar()


def registrar() -> None:
    """Atualiza áudio, letra, capa e completude do biblioteca.json pelo que está nas pastas."""
    dados = json.loads(BIBLIOTECA.read_text(encoding="utf-8"))
    musicas = dados["musicas"]
    for m in musicas:
        pasta = m["pasta"]
        base = str(BIBLIOTECA_RAIZ / pasta / pasta)
        if Path(base + ".opus").exists():
            m["audio_original"] = {"existe": True, "arquivo": pasta + ".opus", "formato": "opus"}
        for sufixo, formato, sincronizada in ((".lrc", "lrc", True), (".letra.txt", "txt", False)):
            if Path(base + sufixo).exists():
                m["letra"].update({"existe": True, "arquivo": pasta + sufixo, "formato": formato,
                                   "sincronizada": sincronizada, "origem": "lrclib"})
                if sufixo == ".lrc":
                    break
        capa = Path(base + ".jpg")
        if capa.exists() and not m["capa"].get("existe"):
            m["capa"].update({"existe": True, "arquivo": pasta + ".jpg", "fonte": "spotdl"})
        if capa.exists() and m["capa"].get("existe"):
            try:
                from PIL import Image
                with Image.open(capa) as imagem:
                    larg, alt = imagem.size
                m["capa"].update({"px": f"{larg}x{alt}", "quadrada": 0.8 <= larg / alt <= 1.25,
                                  "alta_resolucao": min(larg, alt) >= 1000})
            except Exception:
                pass
        faltando = []
        if not (m["capa"].get("existe") and m["capa"].get("alta_resolucao")):
            faltando.append("capa_alta")
        if not m["audio_original"]["existe"]:
            faltando.append("audio")
        if not m["ultrastar"]["existe"]:
            faltando.append("ultrastar")
        if not m["letra"]["existe"]:
            faltando.append("letra")
        m["completude"] = {"completa": not faltando, "faltando": faltando}
    resumo = dados["resumo"]
    resumo.update({
        "com_audio_original": sum(m["audio_original"]["existe"] for m in musicas),
        "com_letra": sum(m["letra"]["existe"] for m in musicas),
        "capa_alta": sum(bool(m["capa"].get("alta_resolucao")) for m in musicas),
        "completas": sum(m["completude"]["completa"] for m in musicas),
        "faltando": {n: sum(n in m["completude"]["faltando"] for m in musicas)
                     for n in ("capa_alta", "letra", "audio", "ultrastar")},
    })
    temporario = BIBLIOTECA.with_suffix(".json.tmp")
    temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    temporario.replace(BIBLIOTECA)
    print(f"biblioteca.json: {resumo['com_audio_original']} com áudio, "
          f"{resumo['completas']} completas", flush=True)


def _contagem_decadas() -> tuple[dict[str, int], dict[str, int]]:
    total: dict[str, int] = {}
    com: dict[str, int] = {}
    for m in carregar():
        d = (m.get("ranking") or {}).get("decada") or "sem década"
        total[d] = total.get(d, 0) + 1
        if m.get("audio_original", {}).get("existe"):
            com[d] = com.get(d, 0) + 1
    return total, com


def _decadas_abaixo(meta: int) -> dict[str, int]:
    """Década do ranking → quantas faltam para a meta (só décadas que comportam a meta)."""
    total, com = _contagem_decadas()
    return {d: meta - com.get(d, 0) for d, n in total.items()
            if n >= meta and com.get(d, 0) < meta}


def _baixar_pedaco(parte: list[dict], rotulo: str) -> tuple[list[dict], set[str]]:
    """Uma tentativa de baixar `parte`.

    Devolve (pendentes, URLs com erro): o que vazou ou demorou volta sem contar
    como falha da faixa, porque o spotdl foi morto no meio.
    """
    lista = ESTADO / "download-parte.spotdl"
    erros = ESTADO / "erros-parte.txt"
    lista.write_text(json.dumps(parte, ensure_ascii=False, indent=1), encoding="utf-8")
    erros.unlink(missing_ok=True)
    veredito = _rodar_vigiado(_comando_download(lista, erros))
    falhas = _urls_com_erro(erros)
    erros.unlink(missing_ok=True)
    lista.unlink(missing_ok=True)
    if veredito in ("vazou", "demorou"):
        print(f"{rotulo}: {veredito}; refaz o pedaço", flush=True)
        return parte, set()  # --overwrite skip pula o que já veio
    return [m for m in parte if m.get("url") in falhas], falhas


def _fila_por_pasta(por_id: dict[str, dict]) -> dict[str, str]:
    """pasta da biblioteca → song_id com música resolvida e aceita.

    O `casamento.json` acumula chaves de gerações antigas (a própria consulta,
    não o id da faixa). Elas não têm lista resolvida e não podem virar fila:
    se entrarem antes do id bom, o serviço fica em "0 faixas na fila" para
    sempre. Por isso só vale a chave que tem música resolvida.
    """
    if not CASAMENTO.is_file():
        return {}
    casamento = json.loads(CASAMENTO.read_text(encoding="utf-8"))
    indice: dict[str, str] = {}
    for sid, c in casamento.items():
        if sid in por_id and c.get("pasta"):
            indice.setdefault(c["pasta"], sid)
    return indice


def servico(meta: int) -> None:
    """Baixa até toda década do ranking ter `meta` músicas com áudio original.

    Cada faixa tem até TENTATIVAS tentativas por rodada; se não baixou, passa
    para a próxima. Acabou a fila, volta ao começo. Uma faixa que já falhou
    MAX_TENTATIVAS vezes sai da fila (`desistidas.tsv`), e RODADAS_VAZIAS rodadas
    seguidas sem nada baixar encerram o serviço com o resumo do que sobrou.
    """
    if not Path(SPOTDL).exists():
        sys.exit(f"spotdl não está instalado em {SPOTDL}")
    ESTADO.mkdir(parents=True, exist_ok=True)
    rodada = 0
    # Processo novo é alguém intervindo (reiniciar para tentar de novo): o
    # contador começa do zero e o arquivo acompanha, senão a 1ª rodada vazia
    # já estoura o limite e o serviço morre na hora.
    vazias = 0
    _gravar_vazias(0)
    while True:
        organizar()  # traz para a biblioteca o que já veio e atualiza o json
        faltam = _decadas_abaixo(meta)
        if not faltam:
            print(f"meta atingida: toda década do ranking tem {meta}+ músicas com áudio",
                  flush=True)
            _gravar_vazias(0)
            return
        rodada += 1
        print(f"rodada {rodada}; faltam por década: "
              + ", ".join(f"{d} {n}" for d, n in sorted(faltam.items())), flush=True)

        todos = faltando(None)
        _podar_tentativas({i["pasta"] for i in todos})
        desistidas = _desistidas()
        itens = [i for i in todos if i["decada"] in faltam and i["query"] not in desistidas]
        # intercala as décadas: melhor do ranking de cada uma primeiro
        itens.sort(key=lambda i: (i["rank"], i["decada"]))
        por_id = {m.get("song_id"): m for m in carregar_resolvidas().values()}
        pasta_para_id = _fila_por_pasta(por_id)
        antes = sum(_contagem_decadas()[1].values())
        sem_resolver = [i for i in itens if pasta_para_id.get(i["pasta"]) is None]
        if sem_resolver:
            print(f"resolvendo {len(sem_resolver)} faixas ainda sem lista", flush=True)
            resolver(consultas_unicas(sem_resolver), False,
                     {i["query"]: i["pasta"] for i in sem_resolver})
            por_id = {m.get("song_id"): m for m in carregar_resolvidas().values()}
            pasta_para_id = _fila_por_pasta(por_id)
            for item in sem_resolver:
                if pasta_para_id.get(item["pasta"]) is None:
                    _anotar_tentativa(
                        "q:" + item["query"], item["query"], item["pasta"],
                        "sem resultado no Spotify",
                    )
        desistidas = _desistidas()
        itens = [i for i in itens if i["query"] not in desistidas]
        fila = []
        for i in itens:
            m = por_id.get(pasta_para_id.get(i["pasta"]))
            if m is not None:
                fila.append((i, m))
        print(f"{len(fila)} faixas na fila", flush=True)
        if not fila:
            vazias, parar = _sem_progresso(vazias, meta)
            if parar:
                return
            time.sleep(1800)
            continue

        por_url = {m.get("url"): i for i, m in fila}
        for ini in range(0, len(fila), LOTE_DOWNLOAD):
            parte = [m for _, m in fila[ini:ini + LOTE_DOWNLOAD]]
            rotulo = f"{ini + 1}-{ini + len(parte)}/{len(fila)}"
            pendentes = parte
            for tentativa in range(1, TENTATIVAS + 1):
                print(f"baixando {rotulo} (tentativa {tentativa}/{TENTATIVAS}, "
                      f"{len(pendentes)} faixas)…", flush=True)
                pendentes, falhas = _baixar_pedaco(pendentes, rotulo)
                for m in pendentes:
                    item = por_url.get(m.get("url"))
                    if item is not None and m.get("url") in falhas:
                        _anotar_tentativa(
                            m.get("song_id") or m.get("url"), item["query"],
                            item["pasta"], "erro de download no YouTube",
                        )
                if not pendentes:
                    break
                time.sleep(30 * tentativa)
            if pendentes:
                print(f"{rotulo}: {len(pendentes)} faixas não baixaram; "
                      "seguem para a próxima rodada", flush=True)
            separar_capas(False)
            letras(False)
            organizar()
            if not _decadas_abaixo(meta):
                break
        depois = sum(_contagem_decadas()[1].values())
        print(f"fim da fila: +{depois - antes} músicas nesta rodada", flush=True)
        if depois > antes:
            vazias = 0
            _gravar_vazias(0)
            continue
        vazias, parar = _sem_progresso(vazias, meta)
        if parar:
            return
        time.sleep(1800)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="processa só as N primeiras")
    parser.add_argument("--resolve-only", action="store_true", help="não baixa")
    parser.add_argument("--force", action="store_true", help="refaz a resolução")
    parser.add_argument(
        "--separar-capas",
        action="store_true",
        help="só extrai as capas embutidas para .jpg irmão do áudio",
    )
    parser.add_argument(
        "--letras",
        action="store_true",
        help="só baixa as letras do LRCLIB para .lrc/.txt irmão do áudio",
    )
    parser.add_argument(
        "--organizar",
        action="store_true",
        help="move o baixado para a pasta de cada música e registra no biblioteca.json",
    )
    parser.add_argument("--status", action="store_true", help="só mostra os números")
    parser.add_argument(
        "--retry-erros",
        action="store_true",
        help="refaz as faixas que ficaram em erros.txt, em até 3 rodadas",
    )
    parser.add_argument(
        "--meta",
        type=int,
        metavar="N",
        help="serviço: baixa até toda década do ranking ter N músicas com áudio",
    )
    args = parser.parse_args()

    if args.meta:
        servico(args.meta)
        return
    if args.status:
        status(args.meta or META_PADRAO)
        return
    if args.retry_erros:
        retry_erros()
        return
    if args.organizar:
        organizar()
        return
    if args.separar_capas:
        separar_capas(args.force)
        return
    if args.letras:
        letras(args.force)
        return
    if not Path(SPOTDL).exists():
        sys.exit(f"spotdl não está instalado em {SPOTDL}")

    itens = [i for i in faltando(None) if i["query"] not in _desistidas()]
    if args.limit:
        itens = itens[: args.limit]
    consultas = consultas_unicas(itens)
    if not consultas:
        print("nada a fazer: toda a biblioteca já tem áudio original")
        return
    print(f"{len(itens)} músicas sem áudio ({len(consultas)} consultas únicas)")

    pastas = {i["query"]: i["pasta"] for i in itens}
    lista = resolver(consultas, args.force, pastas)
    if args.resolve_only:
        return
    baixar(lista)
    separar_capas(args.force)
    letras(args.force)
    organizar()


if __name__ == "__main__":
    main()
