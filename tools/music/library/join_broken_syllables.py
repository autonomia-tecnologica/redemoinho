#!/usr/bin/env python3
"""Junta versos em que uma palavra foi partida (remove só a linha `-` entre eles).

Usa a detecção de scan_broken_syllables.py. Não toca em nota, tempo nem tag;
só apaga a linha de fim de verso. Modo seco por padrão; --apply grava, com
backup do .txt em Dados/biblioteca/silabas-backup-<timestamp>/.

Uso:
    python3 join_broken_syllables.py --only "Jorge Vercillo - Monalisa"   # mostra o diff
    python3 join_broken_syllables.py --apply --only "Jorge Vercillo - Monalisa"
    python3 join_broken_syllables.py --apply                            # todos
"""
import argparse, difflib, shutil, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import scan_broken_syllables as sc

BK = Path("/home/fulano/Músicas/Dados/biblioteca")


def ler(txt):
    raw = txt.read_bytes()
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("cp1252"), "cp1252"


def juntar(texto, indices):
    out, tem, n = [], False, 0
    for ln in texto.splitlines(keepends=True):
        t = ln[:1]
        if t in sc.NOTAS and sc.RE_NOTA.match(ln.rstrip("\r\n")):
            tem = True
        elif t == "-":
            if tem:
                n += 1
                tem = False
                if n in indices:
                    continue
        out.append(ln)
    return "".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--suspeitas", action="store_true", help="junta também as suspeitas (pontas que não são palavra)")
    ap.add_argument("--ignorar", action="append", default=[], help="pasta (prefixo) a pular; repetível")
    ap.add_argument("--only", help="só pastas que começam com este texto")
    a = ap.parse_args()
    charts = []
    for d in sorted(sc.LIB.iterdir()):
        if d.is_dir():
            for txt in d.glob("*.txt"):
                charts.append((txt, sc.versos(txt)))
    vocab = sc.vocabulario([vs for _, vs in charts])
    stamp = time.strftime("%Y%m%d-%H%M%S")
    feitos = 0
    for txt, vs in charts:
        if a.only and not txt.parent.name.startswith(a.only):
            continue
        if any(txt.parent.name.startswith(x) for x in a.ignorar):
            continue
        idx = {i for i, _, _ in sc.quebras(vs, vocab, a.suspeitas)}
        if not idx:
            continue
        antes, enc = ler(txt)
        depois = juntar(antes, idx)
        if len(antes.splitlines()) - len(depois.splitlines()) != len(idx):
            print(f"PULADO (contagem não bate): {txt.parent.name}")
            continue
        feitos += 1
        if a.only and not a.apply:
            print("".join(difflib.unified_diff(antes.splitlines(True), depois.splitlines(True), n=1)))
        if a.apply:
            bk = BK / f"silabas-backup-{stamp}" / txt.parent.name
            bk.mkdir(parents=True, exist_ok=True)
            shutil.copy2(txt, bk / txt.name)
            txt.write_bytes(depois.encode(enc))
    print(f"{'gravados' if a.apply else 'a gravar'}: {feitos} charts")

main()
