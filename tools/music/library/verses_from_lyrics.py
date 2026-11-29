#!/usr/bin/env python3
"""Reparte os versos de um chart conforme as linhas da letra original.

Cada linha da letra vira um verso do chart. Confere palavra por palavra (sem
caixa, acento de pontuação nem apóstrofo); se uma palavra não casa, não grava.
A letra é só para comparar: não fica guardada em lugar nenhum.

Uso:
    python3 verses_from_lyrics.py PASTA LETRA.txt            # mostra o resultado
    python3 verses_from_lyrics.py PASTA LETRA.txt --apply    # grava (backup antes)
"""
import argparse, difflib, re, shutil, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import scan_broken_syllables as sc

BK = Path("/home/fulano/Músicas/Dados/biblioteca")


def norm(w):
    return "".join(c for c in w.lower().replace("~", "") if c.isalnum())


def alinhar_exato(nn, ls, casa, aprox):
    fim_linha, pos, i, pulou = set(), 0, 0, []
    while pos < len(nn) and i < len(ls):
        for j in range(i, min(i + 15, len(ls))):
            k = casa(pos, ls[j][1])
            if k is not None:
                pulou += [l for l, _ in ls[i:j]]
                fim_linha.add(k - 1)
                pos, i = k, j + 1
                break
        else:
            resto = "".join(nn[pos:pos + 8])
            print(f"NÃO CASA: chart parou na nota {pos+1} ({resto!r}); letra na linha {i+1}: {ls[i][0]!r}")
            return None
    if pos < len(nn):
        print(f"sobrou chart a partir da nota {pos+1}: {''.join(nn[pos:pos+8])!r}")
        return None
    for al, ch in aprox:
        print(f"aviso: casado por aproximação: letra={al!r} chart={ch!r}")
    if pulou:
        print(f"linhas da letra que o chart não tem ({len(pulou)}):")
        for l in pulou:
            print("   -", l)
    return fim_linha


def alinhar_global(nn, ls):
    """Alinha o texto inteiro da letra ao do chart (diff) e leva cada fim de linha
    da letra até a fronteira de nota mais próxima. Tolera ad-lib e erro de transcrição."""
    C = "".join(nn)
    cb, acc = [], 0  # posição de caractere ao fim de cada nota
    for t in nn:
        acc += len(t)
        cb.append(acc)
    L = "".join(n for _, n in ls)
    blocos = difflib.SequenceMatcher(None, L, C, autojunk=False).get_matching_blocks()
    ends, acc = [], 0
    for _, n in ls:
        acc += len(n)
        ends.append(acc)

    def mapa(p):
        ant = (0, 0, 0)
        for (ba, bb, sz) in blocos:
            if ba <= p <= ba + sz:
                return bb + (p - ba)
            if ba > p:
                # no vão entre ant e este bloco: proporcional
                a0, b0 = ant[0] + ant[2], ant[1] + ant[2]
                if ba == a0:
                    return b0
                return b0 + round((p - a0) * (bb - b0) / (ba - a0))
            ant = (ba, bb, sz)
        return len(C)

    fim, ult = set(), -1
    for e in ends:
        q = mapa(e)
        # nota cuja fronteira de fim fica mais perto de q (preferindo notas com texto)
        k = min((k for k in range(len(nn)) if nn[k]), key=lambda k: abs(cb[k] - q), default=None)
        if k is None:
            continue
        while k + 1 < len(nn) and nn[k + 1] == "":
            k += 1
        if k > ult:
            fim.add(k)
            ult = k
    return fim


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pasta")
    ap.add_argument("letra")
    ap.add_argument("--aprox", action="store_true", help="alinhamento global (chart com erro de transcrição)")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    txt = next((sc.LIB / a.pasta).glob("*.txt"))
    raw = txt.read_bytes()
    try:
        enc, s = "utf-8", raw.decode("utf-8")
    except UnicodeDecodeError:
        enc, s = "cp1252", raw.decode("cp1252")
    lines = s.splitlines(keepends=True)
    nl = "\r\n" if "\r\n" in s else "\n"

    # notas (índice da linha, texto) e palavras do chart
    notas = []
    for i, ln in enumerate(lines):
        m = sc.RE_NOTA.match(ln.rstrip("\r\n"))
        if ln[:1] in sc.NOTAS and m:
            p = ln.split()
            notas.append((i, m.group(2), int(p[1]), int(p[2])))
    # fluxo de caracteres do chart: cada nota vira seus caracteres normalizados
    # (nota só de "~" vira vazia e gruda no fim da sílaba anterior)
    nn = [norm(t) for _, t, _, _ in notas]

    aprox = []

    def casa(pos, alvo):
        """Consome notas de pos até formar `alvo`; devolve a posição seguinte ou None.
        Se o exato falha, aceita o trecho mais parecido (>= 0,85) e registra em `aprox`."""
        buf, k = "", pos
        while buf != alvo:
            if k >= len(nn) or not alvo.startswith(buf + nn[k]):
                break
            buf += nn[k]
            k += 1
        if buf != alvo:
            melhor = (0.0, None, "")
            buf, k = "", pos
            while k < len(nn) and len(buf) <= len(alvo) + 4:
                buf += nn[k]
                k += 1
                r = difflib.SequenceMatcher(None, buf, alvo).ratio()
                if r > melhor[0] and nn[k - 1] != "":
                    melhor = (r, k, buf)
            if melhor[0] < 0.85:
                return None
            aprox.append((alvo, melhor[2]))
            k = melhor[1]
        while k < len(nn) and nn[k] == "":  # "~" do fim da sílaba
            k += 1
        return k

    ls = [(l, norm(l)) for l in Path(a.letra).read_text().splitlines() if norm(l)]
    if a.aprox:
        fim_linha = alinhar_global(nn, ls)
    else:
        fim_linha = alinhar_exato(nn, ls, casa, aprox)
        if fim_linha is None:
            return 1

    # reescreve: sem as linhas '-' antigas, com '-' nos fins de verso
    marca = {notas[k][0]: k for k in fim_linha}
    out = []
    for i, ln in enumerate(lines):
        if ln[:1] == "-":
            continue
        out.append(ln)
        if i in marca and marca[i] < len(notas) - 1:
            k = marca[i]
            fim = notas[k][2] + notas[k][3]
            prox = notas[k + 1][2]
            out.append(f"- {min(fim + 1, prox)}{nl}")
    novo = "".join(out)

    vs = []
    cur = []
    for ln in novo.splitlines():
        m = sc.RE_NOTA.match(ln)
        if ln[:1] in sc.NOTAS and m:
            cur.append(m.group(2))
        elif ln[:1] == "-" and cur:
            vs.append("".join(cur)); cur = []
    if cur:
        vs.append("".join(cur))
    print(f"{len(vs)} versos (antes: {len(sc.versos(txt))})")
    for i, v in enumerate(vs, 1):
        print(f"{i:3d} {v.strip()}")
    if a.apply:
        bk = BK / f"letra-backup-{time.strftime('%Y%m%d-%H%M%S')}" / a.pasta
        bk.mkdir(parents=True, exist_ok=True)
        shutil.copy2(txt, bk / txt.name)
        txt.write_bytes(novo.encode(enc))
        print("gravado")


sys.exit(main())
