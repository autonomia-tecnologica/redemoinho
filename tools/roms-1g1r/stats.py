#!/usr/bin/env python3
"""Resumo de completude: 1G1R vs No-Intro (curado) + mídia (box2dfront/
screenshot/titlescreen, com marquee como fallback de capa já aplicado).

Uso: stats.py <platform> <platform_dir> [<curated_zip>]
"""
import sys
import zipfile
from pathlib import Path


def main():
    plataforma, plat_dir = sys.argv[1], Path(sys.argv[2])
    curated_zip = sys.argv[3] if len(sys.argv) > 3 else None

    novos = sorted(p.stem for p in plat_dir.glob("*.zip"))
    if not novos:
        novos = sorted(p.stem for p in plat_dir.iterdir()
                        if p.is_file() and p.suffix.lower() not in
                        {".txt", ".xml", ".html", ".png", ".md"})

    # fallback de capa final (marquee -> box2dfront), idempotente
    fb = 0
    for n in novos:
        capa = plat_dir / "box2dfront" / f"{n}.png"
        if not capa.exists():
            marq = plat_dir / "marquee" / f"{n}.png"
            if marq.exists():
                import shutil
                shutil.copy2(marq, capa)
                fb += 1

    def conta(tipo):
        return sum(1 for n in novos if (plat_dir / tipo / f"{n}.png").exists())

    box, scr, tit = conta("box2dfront"), conta("screenshot"), conta("titlescreen")
    total = len(novos)

    curado_info = ""
    if curated_zip and Path(curated_zip).exists():
        with zipfile.ZipFile(curated_zip) as z:
            prefix = next((n for n in z.namelist() if n.endswith("/")), "")
            curado = len({n[len(prefix):-4] for n in z.namelist() if n.lower().endswith(".zip")})
        curado_info = f" | 1G1R: {total}/{curado} ({100*total/curado:.0f}%)"

    print(f"{plataforma}\tROMs={total}\tcapa={box}/{total}\tscreenshot={scr}/{total}"
          f"\ttitulo={tit}/{total}{curado_info}\t(fallback capa agora: +{fb})")


if __name__ == "__main__":
    main()
