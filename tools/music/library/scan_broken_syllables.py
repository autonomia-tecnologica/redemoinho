#!/usr/bin/env python3
"""Acha charts em que uma palavra foi partida entre dois versos.

O jogo já destaca sílaba por sílaba; não precisa de um verso novo para cada
pedaço da palavra. Aqui "quebra no meio de palavra" é a linha `- N` entre duas
sílabas da mesma palavra: a última nota do verso não termina em espaço e a
primeira do verso seguinte não começa em espaço e começa em minúscula.

Uso:
    python3 scan_broken_syllables.py                # resumo + lista
    python3 scan_broken_syllables.py --examples 3   # mostra trechos
    python3 scan_broken_syllables.py --json saida.json
"""
import argparse
import json
import re
import sys
from pathlib import Path

LIB = Path("/home/fulano/Músicas/Biblioteca")
NOTAS = set(":*FGRr")
RE_NOTA = re.compile(r"^(\S) +-?\d+ +\d+ +-?\d+ (.*)$")


def versos(txt: Path):
    """Lê o chart e devolve a lista de versos; cada verso é lista de (tipo, texto)."""
    raw = txt.read_bytes()
    try:
        s = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        s = raw.decode("cp1252", errors="replace")
    out, atual = [], []
    for ln in s.replace("\r", "").split("\n"):
        if not ln:
            continue
        t = ln[0]
        if t in NOTAS:
            m = RE_NOTA.match(ln)
            if m:
                atual.append((t, m.group(2)))
        elif t == "-":
            if atual:
                out.append(atual)
            atual = []
        elif t == "E":
            break
    if atual:
        out.append(atual)
    return out


def norm(w):
    w = w.replace("~", "").lower()
    return "".join(c for c in w if c.isalpha() or c == "'")


def texto(verso):
    return "".join(n[1] for n in verso).replace("~", "")


def vocabulario(todos):
    """Palavras inteiras do acervo: só as de dentro do verso (nunca a 1ª nem a última)."""
    v = {}
    for vs in todos:
        for verso in vs:
            ws = texto(verso).split()
            for w in ws[1:-1]:
                w = norm(w)
                if len(w) > 1:
                    v[w] = v.get(w, 0) + 1
    return v


def quebras(vs, vocab, suspeitas=False):
    """Quebra confirmada: a ponta de A + a ponta de B formam palavra do vocabulário
    e pelo menos uma das pontas, sozinha, não é palavra."""
    res = []
    for i in range(len(vs) - 1):
        a, b = vs[i][-1][1], vs[i + 1][0][1]
        if not a or not b or a[-1].isspace() or b[0].isspace():
            continue
        wa = texto(vs[i]).split()
        wb = texto(vs[i + 1]).split()
        if not wa or not wb:
            continue
        pa, pb = norm(wa[-1]), norm(wb[0])
        if not pa or not pb:
            continue
        junto = pa + pb
        if suspeitas:
            # nenhuma ponta é palavra do acervo, e B continua em minúscula
            if vocab.get(junto, 0) >= 1 or vocab.get(pa, 0) or vocab.get(pb, 0):
                continue
            if not wb[0][0].islower() or len(pb) > 4 or len(pb) < 2 or len(pa) < 2 or pa == pb or '\ufffd' in wa[-1] + wb[0] or '-' in wa[-1] + wb[0]:
                continue
        else:
            if vocab.get(junto, 0) < 1:
                continue
            if vocab.get(pa, 0) >= 3 and vocab.get(pb, 0) >= 3:
                continue
        res.append((i + 1, texto(vs[i])[-30:], texto(vs[i + 1])[:30]))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--examples", type=int, default=0)
    ap.add_argument("--json")
    ap.add_argument("--suspeitas", action="store_true", help="pontas que não são palavra (revisão manual)")
    ap.add_argument("--lib", default=str(LIB))
    a = ap.parse_args()
    lib = Path(a.lib)
    achados = {}
    charts = []
    for d in sorted(lib.iterdir()):
        if d.is_dir():
            for txt in d.glob("*.txt"):
                charts.append((f"{d.name}/{txt.name}", versos(txt)))
    total = len(charts)
    vocab = vocabulario([vs for _, vs in charts])
    for nome, vs in charts:
        q = quebras(vs, vocab, a.suspeitas)
        if q:
            achados[nome] = {"versos": len(vs), "quebras": q}
    ordem = sorted(achados.items(), key=lambda kv: -len(kv[1]["quebras"]))
    print(f"charts lidos: {total}; com palavra partida: {len(achados)}; "
          f"quebras: {sum(len(v['quebras']) for v in achados.values())}")
    for nome, v in ordem:
        print(f"{len(v['quebras']):4d}/{v['versos']:<4d} {nome}")
        for n, ant, dep in v["quebras"][: a.examples]:
            print(f"        v{n}: …{ant!r} | {dep!r}…")
    if a.json:
        Path(a.json).write_text(json.dumps(achados, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    sys.exit(main())
