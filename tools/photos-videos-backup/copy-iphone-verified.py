#!/usr/bin/env python3
"""Copia arquivos de uma origem de leitura instável (ex.: montagem `ifuse` de
iPhone por USB) para um destino, verificando CADA arquivo por duas leituras
independentes.

Por que duas leituras: num link USB instável (hub no meio, tela do iPhone
bloqueando no meio da cópia) a MESMA leitura pode devolver bytes diferentes a
cada vez — o tamanho bate, o conteúdo não. Um simples `cp` + conferir tamanho
passa batido nisso. Aqui, o hash da origem é comparado com o hash do arquivo
copiado: são duas passadas de leitura independentes, então se baterem a
chance de ambos estarem corrompidos do mesmo jeito é desprezível. Se divergir,
recopia (até --attempts).

O que sobrar falhando mesmo após as tentativas ou não consegue ser verificado
(o arquivo nunca lê igual duas vezes) → usar `rebuild-vote-file.py`.

Uso:
    copy-iphone-verified.py SRC DST [--attempts N]
"""
import argparse
import hashlib
import shutil
import sys
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--attempts", type=int, default=3)
    args = ap.parse_args()

    src: Path = args.src
    dst: Path = args.dst
    if not src.is_dir():
        sys.exit(f"origem '{src}' não é um diretório")

    files = sorted(p for p in src.rglob("*") if p.is_file())
    total = len(files)
    ok = bad = 0
    falhas: list[Path] = []
    for i, f in enumerate(files, 1):
        out = dst / f.relative_to(src)
        out.parent.mkdir(parents=True, exist_ok=True)
        done = False
        for attempt in range(1, args.attempts + 1):
            src_hash = sha256(f)
            shutil.copy2(f, out)
            if sha256(out) == src_hash:
                done = True
                break
            print(f"  [retry {attempt}] divergiu: {f.name}", flush=True)
        if done:
            ok += 1
        else:
            bad += 1
            falhas.append(f)
            print(f"FALHOU após {args.attempts} tentativas: {f.relative_to(src)}", flush=True)
        if i % 50 == 0 or i == total:
            print(f"progresso: {i}/{total} (ok={ok}, falhas={bad})", flush=True)

    print(f"\nFeito. {ok}/{total} verificados.")
    if falhas:
        print(f"{len(falhas)} não verificaram — reconstruir por votação:")
        for f in falhas:
            print(f"  {f.relative_to(src)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
