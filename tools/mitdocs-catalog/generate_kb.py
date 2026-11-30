#!/usr/bin/env python3
"""Gera o KB navegável do Pajero TR4 a partir da raspagem do MitDocs.

Lê (somente leitura) diagramas.jsonl e pecas.jsonl de ~/Biblioteca/Vida pessoal/Carro/TR4/MitDocs/ e escreve
uma árvore markdown em ~/Biblioteca/Vida pessoal/Carro/TR4/:

    Índice.md            porta de entrada
    Seções/<secao>.md    uma página por seção; categorias como seções internas
    Peças/<part number>.md   uma página por peça, com onde ela aparece
    Part numbers.md      busca por part number -> página da peça
    Imagens/*.webp       cópia dos diagramas referenciados

As pastas seguem o padrão de `~/Biblioteca/`: nome capitalizado (`Imagens`,
`Seções`, `Peças`), como em `~/Biblioteca/Música/Imagens` e `~/Biblioteca/Viagens/Imagens`.

FASE 2 (opcional): se MitDocs/detalhes.jsonl existir, ele enriquece a busca com
as descrições alternativas (sinônimos) e com as aplicações por part number.
O arquivo ainda não existe; a ausência dele não muda nada.

É idempotente: só reescreve arquivo cujo conteúdo mudou, e nunca toca nos
dados de origem. Rodar de novo quando a raspagem avançar.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from collections import OrderedDict, defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

# --------------------------------------------------------------- constantes

RAIZ = Path(__file__).resolve().parent
DADOS_PADRAO = Path.home() / "Biblioteca/Vida pessoal/Carro/TR4/MitDocs"
DESTINO_PADRAO = (
    Path.home() / "Biblioteca/Vida pessoal/Carro/TR4"
)

MARCA = "<!-- gerado por generate_kb.py — não editar à mão -->"

# O padrão é o caminho RELATIVO (`../Imagens/x.webp`): desde o commit 9996c19
# do servidor legado (21/10/2026) o `lib/relative.ts` resolve um `src` sem esquema contra a
# pasta do arquivo e o reescreve na porta dos bytes (`/api/file/bytes?path=`)
# antes de o `<img>` desenhar. O mesmo caminho serve em qualquer visualizador
# de markdown offline, então o KB deixa de depender da rota para abrir.
#
# A rota explícita abaixo continua existindo para o modo `at`, que só é preciso
# num servidor anterior a esse commit — nele o relativo caía no fallback da SPA e
# voltava `index.html`, que o `<img>` não desenha.
AT_BYTES = "/api/file/bytes?path="

TITULOS_SECAO = {
    "admissao-e-escape": "Admissão e escape",
    "aquecimento-e-ar-condicionado": "Aquecimento e ar-condicionado",
    "banco": "Bancos",
    "carroceria": "Carroceria",
    "combustivel": "Combustível",
    "direcao": "Direção",
    "eixo-da-transferencia-carda": "Eixo da transferência / cardã",
    "eixo-dianteiro": "Eixo dianteiro",
    "eixo-traseiro": "Eixo traseiro",
    "embreagem": "Embreagem",
    "equipamentos-especiais": "Equipamentos especiais",
    "exterior": "Exterior",
    "ferramentas": "Ferramentas",
    "freio": "Freio",
    "interior": "Interior",
    "lubrificacao": "Lubrificação",
    "motor": "Motor",
    "parte-eletrica-do-chassi": "Parte elétrica do chassi",
    "parte-eletrica-do-motor": "Parte elétrica do motor",
    "porta": "Portas",
    "refrigeracao": "Refrigeração",
    "roda-e-pneu": "Roda e pneu",
    "suspensao-dianteira": "Suspensão dianteira",
    "suspensao-traseira": "Suspensão traseira",
    "transferencia": "Transferência",
    "transmissao-automatica": "Transmissão automática",
    "transmissao-manual": "Transmissão manual",
}


# ------------------------------------------------------------------ helpers

def titulo_secao(slug: str) -> str:
    return TITULOS_SECAO.get(slug, slug.replace("-", " ").capitalize())


def titulo_categoria(slug: str) -> str:
    """'coletor-de-admissao' -> 'Coletor de admissão' (só a 1ª letra sobe)."""
    t = slug.replace("-", " ")
    return t[:1].upper() + t[1:] if t else slug


def limpar(texto) -> str:
    """Achata texto para uma linha de markdown: sem quebras, sem pipes, sem *."""
    if texto is None:
        return ""
    s = " ".join(str(texto).split())
    for ruim, bom in (("|", "/"), ("*", ""), ("`", "'"), ("[", "("), ("]", ")")):
        s = s.replace(ruim, bom)
    return s


def codigo_bloco(texto: str) -> str:
    """Part number em `code` — seguro contra markdown estranho."""
    return "`" + limpar(texto).replace("`", "") + "`"


def ler_jsonl(caminho: Path):
    """Lê linha a linha, tolerando linha vazia, truncada ou inválida.

    A raspagem pode estar escrevendo o arquivo neste momento, então a última
    linha pode chegar pela metade. Devolve (objetos, n_invalidas, n_encontradas).
    """
    objetos = []
    invalidas = 0
    if not caminho.exists():
        return objetos, 0, 0
    try:
        with caminho.open(encoding="utf-8", errors="replace") as f:
            for linha in f:
                linha = linha.strip()
                if not linha:
                    continue
                try:
                    obj = json.loads(linha)
                except (json.JSONDecodeError, ValueError):
                    invalidas += 1
                    continue
                if isinstance(obj, dict):
                    objetos.append(obj)
                else:
                    invalidas += 1
    except OSError as e:
        print(f"aviso: não consegui ler {caminho}: {e}", file=sys.stderr)
    return objetos, invalidas, len(objetos) + invalidas


def slug_arquivo(slug: str) -> str:
    s = re.sub(r"[^a-z0-9-]+", "-", slug.lower()).strip("-")
    return s or "sem-nome"


def url_img_basename(url: str) -> str:
    return os.path.basename(url.rstrip("/").split("?")[0])


def slug_pn(numero: str) -> str:
    """O nome do arquivo de uma peça: o part number, com o que não é letra ou
    dígito virando hífen (`CF 900028` -> `CF-900028`). Sem colisão nos dados
    de hoje; se houver um dia, quem manda é a página, não o nome."""
    return re.sub(r"[^A-Za-z0-9]+", "-", numero).strip("-").upper() or "PN"


# ------------------------------------------------------------------- leitura

def coletar(dados: Path):
    """Monta a estrutura em memória.

    estrutura[secao][categoria][pagina] = pagina_dict
    pagina_dict = {"imagem": nome_arquivo, "itens": [...],
                   "pecas": {pnc: [part_number, ...]}}
    """
    diagramas, inv_diag, _ = ler_jsonl(dados / "diagramas.jsonl")
    pecas, inv_pecas, _ = ler_jsonl(dados / "pecas.jsonl")

    estrutura = OrderedDict()
    nomes_pnc = {}

    for d in diagramas:
        secao = str(d.get("secao") or "").strip()
        categoria = str(d.get("categoria") or "").strip()
        if not secao or not categoria:
            continue
        pagina = str(d.get("pagina") or "1").strip()
        imagem = url_img_basename(str(d.get("imagem") or ""))
        itens = []
        for it in d.get("itens") or []:
            if not isinstance(it, dict):
                continue
            codigo = str(it.get("codigo") or "").strip()
            nome = limpar(it.get("nome"))
            if not codigo and not nome:
                continue
            itens.append({"codigo": codigo, "nome": nome})
            if codigo and nome:
                nomes_pnc.setdefault(codigo, nome)
        if not itens and not imagem:
            continue
        cat = estrutura.setdefault(secao, OrderedDict()).setdefault(categoria, OrderedDict())
        cat[pagina] = {"imagem": imagem, "itens": itens, "pecas": {}}

    # Part numbers conhecidos, casados por (secao, categoria, pagina, pnc).
    for p in pecas:
        secao = str(p.get("secao") or "").strip()
        categoria = str(p.get("categoria") or "").strip()
        pagina = str(p.get("pagina") or "1").strip()
        pnc = str(p.get("pnc") or "").strip()
        if not (secao and categoria and pnc):
            continue
        cat = estrutura.get(secao, OrderedDict()).get(categoria)
        if cat is None:
            # a página de diagrama ainda não apareceu: cria o casulo
            cat = estrutura.setdefault(secao, OrderedDict()).setdefault(categoria, OrderedDict())
            cat.setdefault(pagina, {"imagem": url_img_basename(str(p.get("imagem") or "")),
                                    "itens": [], "pecas": {}})
        pagina_d = cat.setdefault(pagina, {"imagem": url_img_basename(str(p.get("imagem") or "")),
                                           "itens": [], "pecas": {}})
        pns = []
        for pn in p.get("part_numbers") or []:
            if not isinstance(pn, dict):
                continue
            numero = str(pn.get("part_number") or "").strip()
            if not numero:
                continue
            aplicacoes = []
            for a in pn.get("aplicacoes") or []:
                if not isinstance(a, dict):
                    continue
                partes = [limpar(a.get(k)) for k in ("periodo", "configuracao", "observacao")]
                partes = [x for x in partes if x]
                if partes:
                    aplicacoes.append(" — ".join(partes))
            pns.append({
                "numero": numero,
                "quantidade": pn.get("quantidade"),
                "descricao": limpar(pn.get("descricao")),
                "aplicacoes": aplicacoes,
            })
        if pns:
            pagina_d["pecas"][pnc] = pns
            nome_pnc = limpar(p.get("nome"))
            if nome_pnc:
                nomes_pnc.setdefault(pnc, nome_pnc)

    return estrutura, nomes_pnc, inv_diag, inv_pecas


def coletar_detalhes(dados: Path):
    """`detalhes.jsonl` da fase 2, quando existir (pode não existir).

    Devolve {part_number: {nome, alternativas, aplicacoes}} e o número de
    linhas inválidas. O esquema é TOLERADO, não exigido: um campo que falta ou
    veio de outro tipo simplesmente não entra, e a v1 continua gerando com o
    que houver.
    """
    linhas, invalidas, _ = ler_jsonl(dados / "detalhes.jsonl")
    por_pn = {}
    for d in linhas:
        pn = str(d.get("part_number") or "").strip()
        if not pn:
            continue
        alternativas = []
        for a in d.get("descricoes_alternativas") or []:
            s = limpar(a)
            if s and s not in alternativas:
                alternativas.append(s)
        aplicacoes = []
        for a in d.get("aplicacoes") or []:
            if not isinstance(a, dict):
                continue
            campos = {k: limpar(a.get(k)) for k in
                      ("periodo", "configuracao", "diagrama", "secao",
                       "pagina", "pnc", "quantidade")}
            if any(campos.values()):
                aplicacoes.append(campos)
        por_pn[pn] = {
            "nome": limpar(d.get("nome")),
            "alternativas": alternativas,
            "aplicacoes": aplicacoes,
        }
    return por_pn, invalidas


def aparicoes_do_pn(estrutura, nomes_pnc):
    """{part_number: [aparição, ...]} para as páginas de peça.

    Uma aparição é uma PÁGINA de diagrama em que o part number foi casado, com
    o código (PNC), o nome daquela posição, a quantidade e a imagem — o mesmo
    part number ocupa posições diferentes em montagens diferentes, então a
    página precisa dizer qual código ele usa em cada uma.
    """
    por_pn = defaultdict(list)
    for secao, categorias in estrutura.items():
        for categoria, paginas in categorias.items():
            for pagina, pg in paginas.items():
                for pnc, pns in pg["pecas"].items():
                    nome_pnc = next(
                        (it["nome"] for it in pg["itens"] if it["codigo"] == pnc), "")
                    for pn in pns:
                        por_pn[pn["numero"]].append({
                            "secao": secao,
                            "categoria": categoria,
                            "pagina": pagina,
                            "pnc": pnc,
                            "nome": nome_pnc or nomes_pnc.get(pnc, "")
                                    or pn.get("descricao") or "",
                            "qtd": pn.get("quantidade"),
                            "imagem": pg["imagem"],
                        })
    for numero, onde in por_pn.items():
        onde.sort(key=lambda a: (a["secao"], a["categoria"],
                                 (len(a["pagina"]), a["pagina"]), a["pnc"]))
    return por_pn


def locais_do_pn(estrutura):
    """{part_number: [(secao, categoria, pagina, pnc), ...]} a partir do que já
    foi raspado — a fonte que a v1 tem, e o reserva da fase 2."""
    locais = defaultdict(list)
    for secao, categorias in estrutura.items():
        for categoria, paginas in categorias.items():
            for pagina, pg in paginas.items():
                for pnc, pns in pg["pecas"].items():
                    for pn in pns:
                        alvo = (secao, categoria, pagina, pnc)
                        if alvo not in locais[pn["numero"]]:
                            locais[pn["numero"]].append(alvo)
    return locais


# ------------------------------------------------------------------ escrita

def escrever(caminho: Path, conteudo: str) -> bool:
    """Grava só se mudou; devolve True se gravou."""
    try:
        if caminho.exists() and caminho.read_text(encoding="utf-8") == conteudo:
            return False
    except OSError:
        pass
    caminho.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(caminho.parent), prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(conteudo)
        os.replace(tmp, caminho)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return True


def link_pn(numero: str, raiz: str = "..") -> str:
    """O part number como link para a página dele em `Peças/`. `raiz` é o
    caminho de volta à pasta do KB — `..` de dentro de `Seções/`. Uma peça sem
    página (não raspada ainda) continua sendo texto, e não link morto."""
    return f"[{codigo_bloco(numero)}]({raiz}/Peças/{slug_pn(numero)}.md)"


def linha_pnc(codigo: str, nome: str, pns) -> str:
    cabeca = []
    if codigo:
        cabeca.append(f"**{codigo}**")
    cabeca.append(nome or "(sem nome)")
    texto = " · ".join(x for x in cabeca if x)
    if pns:
        detalhes = []
        for pn in pns:
            qtd = pn.get("quantidade")
            q = f" ({qtd}×)" if qtd not in (None, "", 0) else ""
            detalhes.append(link_pn(pn["numero"]) + q)
        texto += " — " + ", ".join(detalhes)
        descricoes = OrderedDict()
        for pn in pns:
            d = pn.get("descricao")
            if d and d != nome:
                descricoes.setdefault(d, None)
        if descricoes:
            texto += " · " + " / ".join(descricoes)
        for pn in pns:
            for ap in pn["aplicacoes"]:
                texto += f" — aplica em: {ap}"
    return f"- {texto}"


def url_imagem(nome: str, modo: str, rel_arquivos: str) -> str:
    """O `src` de um diagrama.

    `relativo` (padrão) gera `../Imagens/x.webp` — caminho relativo à pasta da
    página, que o servidor resolve contra a pasta do arquivo e reescreve na porta dos
    bytes (`lib/relative.ts`), e que também abre em qualquer visualizador de
    markdown offline (editor, gist local).

    `at` gera a rota explícita `/api/file/bytes?path=<relativo a Biblioteca/>`.
    Só é preciso num servidor anterior ao commit 9996c19 (21/10/2026), em que o
    `src` relativo caía no fallback da SPA e voltava `index.html`.
    """
    if modo == "relativo":
        return f"../Imagens/{nome}"
    caminho = (f"{rel_arquivos}/Imagens/{nome}" if rel_arquivos
               else f"Imagens/{nome}")
    return AT_BYTES + quote(caminho, safe="")


def pagina_secao(secao: str, categorias, total_paginas: int, total_pncs: int,
                 agora: str, cobertura: str, modo_img: str = "relativo",
                 rel_arquivos: str = "") -> str:
    linhas = [
        MARCA,
        f"# {titulo_secao(secao)}",
        "",
        "[← Índice](../Índice.md) · "
        f"{total_paginas} diagrama(s) · {total_pncs} código(s) de peça",
        "",
        f"> Gerado em {agora} a partir do catálogo MitDocs. {cobertura}",
        "",
    ]
    for categoria, paginas in categorias.items():
        pncs_cat = sum(len(p["itens"]) for p in paginas.values())
        linhas.append(f"## {titulo_categoria(categoria)}")
        linhas.append("")
        linhas.append(f"_{len(paginas)} diagrama(s) · {pncs_cat} código(s)_")
        linhas.append("")
        for pagina in sorted(paginas, key=lambda x: (len(x), x)):
            pg = paginas[pagina]
            rotulo = f"Diagrama {pagina}"
            linhas.append(f"### {rotulo}")
            linhas.append("")
            if pg["imagem"]:
                src = url_imagem(pg["imagem"], modo_img, rel_arquivos)
                linhas.append(f"![{titulo_categoria(categoria)} — diagrama {pagina}]"
                              f"({src})")
                linhas.append("")
            if not pg["itens"]:
                linhas.append("_Nenhum código nesta página._")
                linhas.append("")
                continue
            for it in pg["itens"]:
                pns = pg["pecas"].get(it["codigo"], [])
                linhas.append(linha_pnc(it["codigo"], it["nome"], pns))
            if not any(it["codigo"] in pg["pecas"] for it in pg["itens"]):
                linhas.append("")
                linhas.append("_Part numbers desta página ainda não constam na "
                              "raspagem — regenerar depois._")
            linhas.append("")
    linhas.append("[← Índice](../Índice.md)")
    linhas.append("")
    return "\n".join(linhas)


def ancora_pn(numero: str) -> str:
    """O id do bloco de um part number na página de busca. Só caixa e dígitos,
    porque é o que sobrevive em toda forma de link."""
    return "pn-" + re.sub(r"[^a-z0-9]+", "-", numero.lower()).strip("-")


def links_dos_locais(locais_pn, locais, detalhes_pn, raiz: str = "") -> str:
    """Os links de um part number para onde ele aparece: as aplicações da fase
    2 quando existirem, e o que a v1 já sabe quando não."""
    # Um part number aparece em VÁRIAS páginas do mesmo diagrama; o destino é
    # a página da seção, então uma entrada por (seção, PNC) com as páginas
    # juntas lê melhor do que três links idênticos.
    agrupado = OrderedDict()   # (secao, pnc) -> {"texto": ..., "paginas": []}
    for ap in (detalhes_pn or {}).get("aplicacoes", []):
        secao, pagina, pnc = ap.get("secao"), ap.get("pagina"), ap.get("pnc")
        if not (secao and pnc):
            continue
        chave = (secao, pnc)
        entrada = agrupado.setdefault(chave, {
            "categoria": ap.get("diagrama") or "",
            "paginas": [],
        })
        if pagina and pagina not in entrada["paginas"]:
            entrada["paginas"].append(pagina)
    if not agrupado:
        for secao, categoria, pagina, pnc in locais.get(locais_pn, []):
            chave = (secao, pnc)
            entrada = agrupado.setdefault(chave, {
                "categoria": titulo_categoria(categoria),
                "paginas": [],
            })
            if pagina not in entrada["paginas"]:
                entrada["paginas"].append(pagina)
    saida = []
    for (secao, pnc), entrada in agrupado.items():
        texto = titulo_secao(secao)
        if entrada["categoria"]:
            texto += f" › {entrada['categoria']}"
        texto += f" ({pnc}"
        if entrada["paginas"]:
            texto += ", diagrama " + ", ".join(entrada["paginas"])
        texto += ")"
        saida.append(f"[{texto}]({raiz}Seções/{slug_arquivo(secao)}.md)")
    return "; ".join(saida)


def pagina_peca(numero: str, nome: str, alternativas, onde, agora: str,
                modo_img: str = "relativo", rel_arquivos: str = "") -> str:
    """Uma peça, uma página: o nome, os sinônimos e ONDE ela aparece — cada
    diagrama com a imagem e o código naquele diagrama, porque o mesmo part
    number ocupa posições diferentes em montagens diferentes.

    `onde` é uma lista de dicts `{secao, categoria, pagina, pnc, nome, qtd,
    imagem}`, já ordenada por (seção, categoria, página). A página existe só
    para peça que a raspagem já casou.
    """
    linhas = [
        MARCA,
        f"# {numero}" + (f" — {nome}" if nome else ""),
        "",
        "[← Part numbers](../Part%20numbers.md) · [Índice](../Índice.md)",
        "",
    ]
    if alternativas:
        linhas.append("Também aparece como: " + " / ".join(alternativas))
        linhas.append("")
    linhas.append(f"Aparece em {len(onde)} página(s) de diagrama.")
    linhas.append("")

    # Os códigos da MESMA página de diagrama ficam juntos, sob uma imagem só:
    # um parafuso ocupa cinco posições no mesmo desenho, e repetir a figura
    # cinco vezes só empurra a lista para baixo.
    secao_atual = categoria_atual = None
    pagina_atual = None
    for ap in onde:
        secao, categoria, pagina = ap["secao"], ap["categoria"], ap["pagina"]
        if secao != secao_atual:
            if secao_atual is not None:
                linhas.append("")
            linhas.append(f"## {titulo_secao(secao)}")
            linhas.append("")
            secao_atual, categoria_atual, pagina_atual = secao, None, None
        if categoria != categoria_atual:
            if categoria_atual is not None:
                linhas.append("")
            linhas.append(f"### {titulo_categoria(categoria)}")
            linhas.append("")
            categoria_atual, pagina_atual = categoria, None
        if pagina != pagina_atual:
            if pagina_atual is not None:
                linhas.append("")
            if ap["imagem"]:
                src = url_imagem(ap["imagem"], modo_img, rel_arquivos)
                linhas.append(f"![{titulo_categoria(categoria)} — diagrama {pagina}]"
                              f"({src})")
                linhas.append("")
            linhas.append(
                f"[{titulo_categoria(categoria)} — diagrama {pagina} na página "
                f"da seção](../Seções/{slug_arquivo(secao)}.md)")
            linhas.append("")
            pagina_atual = pagina
        q = f" · {ap['qtd']}×" if ap["qtd"] not in (None, "", 0) else ""
        rotulo = f"código {ap['pnc']}"
        if ap["nome"]:
            rotulo += f" — {ap['nome']}"
        linhas.append(f"- **{rotulo}**{q}")

    linhas.append("[← Part numbers](../Part%20numbers.md)")
    linhas.append("")
    return "\n".join(linhas)


def pagina_part_numbers(estrutura, detalhes, locais, agora: str,
                        com_pagina=None) -> str:
    """A página de busca: todo part number numa linha, com o link para o
    diagrama onde ele aparece. Com a fase 2 carregada, entram as descrições
    alternativas como sinônimos (o que faz uma pessoa achar "estribo" embora o
    catálogo escreva "CONJUNTO DE ESTRIBOS LATERAIS")."""
    nomes = {}
    for secao, categorias in estrutura.items():
        for categoria, paginas in categorias.items():
            for pg in paginas.values():
                for pnc, pns in pg["pecas"].items():
                    for pn in pns:
                        if pn.get("descricao"):
                            nomes.setdefault(pn["numero"], pn["descricao"])

    numeros = sorted(set(locais) | set(detalhes))
    linhas = [
        MARCA,
        "# Part numbers — busca",
        "",
        "[← Índice](Índice.md)",
        "",
        "Um part number por linha. A busca do navegador (Ctrl+F) acha pelo número "
        "ou pelo nome da peça. O número leva à página da peça, que diz em que "
        "diagrama ela aparece.",
        "",
    ]
    if detalhes:
        linhas.append(f"> Fase 2 carregada: {len(detalhes)} part numbers com detalhe "
                      "e descrições alternativas.")
    else:
        linhas.append("> Fase 2 ainda não rodou: os nomes e os links vêm só do que "
                      "a raspagem principal já trouxe.")
    linhas.append("")
    linhas.append(f"**{len(numeros)} part number(s).**")
    linhas.append("")

    for numero in numeros:
        d = detalhes.get(numero) or {}
        nome = d.get("nome") or nomes.get(numero, "")
        alternativas = [a for a in d.get("alternativas", []) if a and a != nome]
        # A página da peça só existe para o que a raspagem já casou; um part
        # number só do sitemap (fase 2, ainda sem diagrama) fica sem link em
        # vez de apontar para um arquivo que não foi escrito.
        if com_pagina is None or numero in com_pagina:
            cabeca = f"[{codigo_bloco(numero)}](Peças/{slug_pn(numero)}.md)"
        else:
            cabeca = f"{codigo_bloco(numero)}"
        if nome:
            cabeca += f" — {nome}"
        if alternativas:
            cabeca += " · também: " + " / ".join(alternativas)
        destinos = links_dos_locais(numero, locais, d, raiz="")
        if destinos:
            cabeca += " → " + destinos
        else:
            cabeca += " → _diagrama ainda não identificado_"
        linhas.append(f"- {cabeca}")

    linhas.append("")
    linhas.append("[← Índice](Índice.md)")
    linhas.append("")
    return "\n".join(linhas)


def indice(estrutura, agora: str, cobertura: str, invalidas: int,
           total_part_numbers: int = 0, tem_detalhes: bool = False) -> str:
    total_paginas = sum(len(p) for cats in estrutura.values() for p in cats.values())
    total_pncs = sum(len(pg["itens"]) for cats in estrutura.values()
                     for paginas in cats.values() for pg in paginas.values())
    total_pns = len({pn["numero"] for cats in estrutura.values()
                     for paginas in cats.values() for pg in paginas.values()
                     for pl in pg["pecas"].values() for pn in pl})

    linhas = [
        MARCA,
        "# Pajero TR4 — catálogo de peças",
        "",
        "KB montado a partir do catálogo **MitDocs** (Pajero TR4). Porta de entrada: "
        "escolha a seção abaixo. Cada página de seção mostra os diagramas com os "
        "códigos de peça, part numbers, quantidade e aplicação — e cada part "
        "number leva à página da própria peça, com todas as montagens em que "
        "ela aparece.",
        "",
        f"- **Seções:** {len(estrutura)}",
        f"- **Diagramas:** {total_paginas}",
        f"- **Códigos de peça (PNC):** {total_pncs}",
        f"- **Part numbers conhecidos:** {total_pns}",
        f"- **Gerado em:** {agora}",
        "",
        f"> {cobertura}",
        "",
        "> Os diagramas são do site MitDocs, com marca d'água; uso pessoal.",
        "",
    ]
    if invalidas:
        linhas.append(f"> {invalidas} linha(s) inválida(s) do .jsonl foram ignoradas "
                      "na leitura.")
        linhas.append("")

    linhas.append("## Busca")
    linhas.append("")
    linhas.append(f"- [Part numbers](Part%20numbers.md) — todos os "
                  f"{total_part_numbers} part number(s), com o link para a "
                  "página da peça e o diagrama onde cada um aparece")
    # A pasta não vira link: o servidor entrega ARQUIVO, não diretório. Quem
    # chega a uma peça chega pelo número na página de busca.
    linhas.append("- **Peças:** uma pasta com uma página por peça, alcançada "
                  "pelo part number acima")
    linhas.append("")

    linhas.append("## Manual do carro")
    linhas.append("")
    linhas.append("- [Manual TR4 (PDF)](../Manual%20TR4.pdf)")
    linhas.append("")

    linhas.append("## Seções")
    linhas.append("")
    for secao, categorias in estrutura.items():
        paginas = sum(len(p) for p in categorias.values())
        pncs = sum(len(pg["itens"]) for p in categorias.values() for pg in p.values())
        linhas.append(
            f"- [{titulo_secao(secao)}](Seções/{slug_arquivo(secao)}.md) — "
            f"{len(categorias)} categoria(s), {paginas} diagrama(s), {pncs} código(s)"
        )
    linhas.append("")
    linhas.append("---")
    linhas.append("")
    linhas.append("Regenerar: `python3 ~/Repos/redemoinho/tools/mitdocs-catalog/generate_kb.py` (dados em `MitDocs/`).")
    linhas.append("")
    return "\n".join(linhas)


# --------------------------------------------------------------------- main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Gera o KB do TR4 a partir do MitDocs.")
    ap.add_argument("--data", type=Path, default=DADOS_PADRAO,
                    help="pasta com diagramas.jsonl, pecas.jsonl e images/")
    ap.add_argument("--dest", type=Path, default=DESTINO_PADRAO,
                    help="pasta do KB (padrão: ~/Biblioteca/Vida pessoal/Carro/TR4)")
    ap.add_argument("--no-images", action="store_true",
                    help="não copia os .webp (só markdown)")
    ap.add_argument("--image-mode", choices=("relativo", "at"), default="relativo",
                    help="'relativo' (padrão): ../Imagens/x.webp — o servidor resolve e "
                         "abre em qualquer visualizador; 'at': "
                         "/api/file/bytes?path=..., só para servidor anterior a 9996c19")
    args = ap.parse_args(argv)

    dados = args.data.resolve()
    destino = args.dest.resolve()
    if not (dados / "diagramas.jsonl").exists():
        print(f"erro: {dados/'diagramas.jsonl'} não existe", file=sys.stderr)
        return 2

    estrutura, nomes_pnc, inv_diag, inv_pecas = coletar(dados)

    # Fase 2 é OPCIONAL: o arquivo ainda não existe e a v1 não espera por ele.
    detalhes, inv_detalhes = coletar_detalhes(dados)
    locais = locais_do_pn(estrutura)

    # O caminho que o servidor espera em `?path=` é relativo a `Biblioteca/`, não à
    # pasta do KB. Descobrimos por onde o destino cai dentro de `Biblioteca/`;
    # fora dele (teste, destino `--dest` qualquer) não há prefixo a somar.
    rel_arquivos = ""
    try:
        rel_arquivos = destino.relative_to(
            Path.home() / "Biblioteca").as_posix()
    except ValueError:
        rel_arquivos = ""

    # --- imagens: copia as referenciadas que existem, sem sobrescrever iguais
    imagens_orig = dados / "images"
    imagens_dst = destino / "Imagens"
    imagens_dst.mkdir(parents=True, exist_ok=True)
    faltando = 0
    copiadas = 0
    if not args.no_images:
        vistas = set()
        for cats in estrutura.values():
            for paginas in cats.values():
                for pg in paginas.values():
                    if pg["imagem"]:
                        vistas.add(pg["imagem"])
        for nome in sorted(vistas):
            origem = imagens_orig / nome
            alvo = imagens_dst / nome
            if not origem.exists():
                faltando += 1
                continue
            if alvo.exists() and alvo.stat().st_size == origem.stat().st_size:
                continue
            shutil.copy2(origem, alvo)
            copiadas += 1

    # --- cobertura: pecas.jsonl é a fonte dos part numbers e ainda pode estar
    # em andamento; o índice diz até onde ela chegou.
    _, _, linhas_pecas = ler_jsonl(dados / "pecas.jsonl")
    total_pncs = sum(len(pg["itens"]) for cats in estrutura.values()
                     for paginas in cats.values() for pg in paginas.values())
    # Conta CÓDIGO casado, não página que tem algum: o `pecas.jsonl` de uma
    # página traz subcódigos (65983A, 65983B…) que não aparecem na lista de
    # itens do diagrama, e contar a página inflava a cobertura para "completa".
    pncs_com_pn = sum(
        1 for cats in estrutura.values() for paginas in cats.values()
        for pg in paginas.values() for it in pg["itens"]
        if it["codigo"] in pg["pecas"])
    if total_pncs and pncs_com_pn < total_pncs:
        cobertura = (f"Part numbers: {pncs_com_pn}/{total_pncs} códigos já casados "
                     f"({linhas_pecas} páginas de peça lidas). A raspagem pode estar "
                     "em andamento — rode o gerador de novo depois.")
    else:
        cobertura = "Part numbers completos para todos os códigos."

    agora = datetime.now().strftime("%d/%m/%Y %H:%M")

    # --- páginas de seção
    sec_dir = destino / "Seções"
    sec_dir.mkdir(parents=True, exist_ok=True)
    gerados = set()
    n_paginas = 0
    n_pncs = 0
    for secao, categorias in estrutura.items():
        paginas = sum(len(p) for p in categorias.values())
        pncs = sum(len(pg["itens"]) for p in categorias.values() for pg in p.values())
        n_paginas += paginas
        n_pncs += pncs
        alvo = sec_dir / f"{slug_arquivo(secao)}.md"
        gerados.add(alvo.name)
        escrever(alvo, pagina_secao(secao, categorias, paginas, pncs, agora,
                                    cobertura, args.image_mode, rel_arquivos))

    # limpa páginas de seção órfãs (só as que nós geramos)
    for arq in sec_dir.glob("*.md"):
        if arq.name in gerados:
            continue
        try:
            inicio = arq.read_text(encoding="utf-8")[:200]
        except OSError:
            continue
        if MARCA in inicio:
            arq.unlink()

    # --- uma página por peça. Só nasce para part number que a raspagem já
    # casou: uma página sem nenhuma aparição não teria o que dizer, e o link
    # para ela não existiria no resto do KB.
    aparicoes = aparicoes_do_pn(estrutura, nomes_pnc)
    pec_dir = destino / "Peças"
    pec_dir.mkdir(parents=True, exist_ok=True)
    gerados_pn = set()
    for numero in sorted(aparicoes):
        d = detalhes.get(numero) or {}
        nome = d.get("nome") or ""
        if not nome:
            nome = next((a["nome"] for a in aparicoes[numero] if a["nome"]), "")
        alternativas = [a for a in d.get("alternativas", []) if a and a != nome]
        nome_arq = f"{slug_pn(numero)}.md"
        gerados_pn.add(nome_arq)
        escrever(pec_dir / nome_arq,
                 pagina_peca(numero, nome, alternativas, aparicoes[numero], agora,
                             args.image_mode, rel_arquivos))
    # limpa páginas de peça órfãs (só as que nós geramos)
    for arq in pec_dir.glob("*.md"):
        if arq.name in gerados_pn:
            continue
        try:
            inicio = arq.read_text(encoding="utf-8")[:200]
        except OSError:
            continue
        if MARCA in inicio:
            arq.unlink()

    # --- busca por part number (fase 1: o que a raspagem já casou; fase 2:
    # enriquecida pelas descrições alternativas e aplicações)
    total_pns = len(set(locais) | set(detalhes))
    escrever(destino / "Part numbers.md",
             pagina_part_numbers(estrutura, detalhes, locais, agora,
                                 com_pagina=aparicoes))

    escrever(destino / "Índice.md",
             indice(estrutura, agora, cobertura, inv_diag + inv_pecas,
                    total_pns, bool(detalhes)))

    print(f"KB: {destino}")
    print(f"seções: {len(estrutura)} · diagramas: {n_paginas} · PNCs: {n_pncs} · "
          f"PNCs com part number: {pncs_com_pn}")
    print(f"imagens: {len(list(imagens_dst.glob('*.webp')))} no destino "
          f"({copiadas} copiada(s), {faltando} faltando na origem)")
    if inv_diag or inv_pecas:
        print(f"linhas inválidas ignoradas: diagramas={inv_diag} pecas={inv_pecas}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
