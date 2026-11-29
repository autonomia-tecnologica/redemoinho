#!/usr/bin/env python3
"""Espalha as fotos de photos_final nas pastas, pelas marcações de rosto do
gui.py. Ordem de decisão:

- avaliar_2: tem alguém 'Remover' — mesmo com Eu/Esposa junto (manda em tudo).
- manter:    tem 'Eu' ou 'Esposa'.
- apreco:    tem alguém de 'Apreço'.
- avaliar_1: tem gente marcada só como 'Tanto faz'.
- paisagem:  TODO o resto — rosto sem marcação (aleatório) ou nenhum rosto.

'Rosto sem marcação' conta como ninguém → a foto vira paisagem.
Só mexe no que está solto na raiz ou dentro das pastas que ele mesmo gerencia
(manter/apreco/avaliar_1/avaliar_2/paisagem) — nunca em final/video/gif/no_exif.
"""
import argparse
import shutil
from pathlib import Path

import db

BUCKETS = ("avaliar_2", "manter", "apreco", "avaliar_1", "paisagem")
MANAGED = set(BUCKETS)  # pastas que este script pode re-mexer


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workdir", type=Path, default=Path("/home/fulano/TEMP/google-photos-solo"))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    root = args.workdir / "photos_final"
    conn = db.connect(args.workdir / "faces.db")

    rows = conn.execute(
        """
        SELECT i.id, i.path, i.num_faces,
               MAX(CASE WHEN c.role IN ('remover', 'ignora') THEN 1 ELSE 0 END) AS has_remover,
               MAX(CASE WHEN c.role IN ('eu', 'esposa') THEN 1 ELSE 0 END) AS has_us,
               MAX(CASE WHEN c.role = 'apreco' THEN 1 ELSE 0 END) AS has_apreco,
               MAX(CASE WHEN c.role = 'tantofaz' THEN 1 ELSE 0 END) AS has_tantofaz
        FROM images i
        LEFT JOIN faces f ON f.image_id = i.id
        LEFT JOIN clusters c ON c.id = f.cluster_id
        GROUP BY i.id
        """
    ).fetchall()

    counts = {b: 0 for b in BUCKETS}
    moved = 0
    for _image_id, path, num_faces, has_remover, has_us, has_apreco, has_tantofaz in rows:
        src = Path(path)
        if not src.is_file():
            continue
        rel = src.relative_to(root).parts
        if not (len(rel) == 1 or (len(rel) == 2 and rel[0] in MANAGED)):
            continue  # fora das pastas gerenciadas (final/, video/…): não mexe

        if has_remover:
            bucket = "avaliar_2"
        elif has_us:
            bucket = "manter"
        elif has_apreco:
            bucket = "apreco"
        elif has_tantofaz:
            bucket = "avaliar_1"
        else:
            bucket = "paisagem"
        counts[bucket] += 1

        dest = root / bucket
        if src.parent == dest:
            continue  # já está no lugar certo
        if args.dry_run:
            continue
        dest.mkdir(parents=True, exist_ok=True)
        target = dest / src.name
        n = 1
        while target.exists():
            target = dest / f"{src.stem}_{n}{src.suffix}"
            n += 1
        shutil.move(str(src), str(target))
        moved += 1

    print("Classificação:", counts)
    if args.dry_run:
        print("(dry-run — nada foi movido)")
    else:
        print("movidos:", moved)


if __name__ == "__main__":
    main()
