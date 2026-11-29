#!/usr/bin/env python3
"""Reconstrói um arquivo cujo link de leitura é instável demais para o
`copy-iphone-verified.py` (nem duas leituras concordam — o arquivo lê
diferente TODA vez).

Lê a origem N vezes (default 7, sempre ímpar) e, byte a byte, fica com a
MAIORIA (mediana). A corrupção observada em USB instável é esparsa e aleatória
por leitura, então a maioria por posição recupera o conteúdo correto. Ao final
valida com `ffmpeg` (0 linhas de erro = arquivo íntegro).

Custo: N leituras inteiras do arquivo. Vale a pena só para os poucos arquivos
que resistem à verificação normal (tipicamente os maiores — vídeo).

Uso:
    rebuild-vote-file.py SRC DST [--readings N]
"""
import argparse
import subprocess
import sys
from pathlib import Path

import numpy as np

CHUNK = 16 << 20  # 16 MiB


def ler_copia(src: Path, dst: Path, tentativas: int = 5) -> bool:
    for _ in range(tentativas):
        r = subprocess.run(["cp", str(src), str(dst)])
        if r.returncode == 0 and dst.stat().st_size == src.stat().st_size:
            return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--readings", type=int, default=7)
    ap.add_argument("--workdir", type=Path, default=Path("/tmp/reconstrucao-votacao"))
    args = ap.parse_args()

    if args.readings % 2 == 0:
        sys.exit("--readings precisa ser ímpar (votação por maioria)")
    src, dst = args.src, args.dst
    size = src.stat().st_size
    args.workdir.mkdir(parents=True, exist_ok=True)

    leituras: list[Path] = []
    for i in range(1, args.readings + 1):
        p = args.workdir / f"leitura{i}"
        print(f"lendo cópia {i}/{args.readings}...", flush=True)
        if ler_copia(src, p):
            leituras.append(p)
        else:
            print(f"  não consegui ler a cópia {i}, pulando", flush=True)
    if len(leituras) < 3:
        sys.exit(f"leituras insuficientes ({len(leituras)})")

    print(f"maioria sobre {len(leituras)} leituras...", flush=True)
    with dst.open("wb") as fout:
        for off in range(0, size, CHUNK):
            arr = np.stack([
                np.fromfile(str(p), dtype=np.uint8, count=CHUNK, offset=off)
                for p in leituras
            ])
            fout.write(np.median(arr, axis=0).astype(np.uint8).tobytes())
            print(f"  {min(off + CHUNK, size)}/{size}", flush=True)

    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(dst), "-f", "null", "-"],
        capture_output=True, text=True,
    )
    erros = [l for l in r.stderr.splitlines() if l.strip()]
    print(f"\nescrito {dst} ({dst.stat().st_size} bytes)")
    print(f"validação ffmpeg: {len(erros)} linhas de erro")
    for l in erros[:20]:
        print(f"  {l}", flush=True)
    if erros:
        sys.exit(1)


if __name__ == "__main__":
    main()
