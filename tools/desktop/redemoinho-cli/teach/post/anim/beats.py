#!/usr/bin/env python3
"""Mapa fala -> timeline: onde cada palavra dita cai no vídeo cortado, para sincronizar as batidas.

    python3 post/anim/beats.py <projeto.kdenlive> <words.json> --from 681.4 --to 703.5 [palavra ...]
    python3 post/anim/beats.py <projeto.kdenlive> <words.json> --at 530.25      # só converte um segundo da gravação

- `--from/--to`: intervalo da gravação (segundos do take). Imprime o início da cena na timeline e, para
  cada palavra pedida (ou todas, sem lista), o deslocamento em segundos desde esse início. É o número
  que vai dentro de `scenes.js` (`seg(t, <deslocamento>, ...)`).
- A timeline é a do projeto do Kdenlive (vinheta incluída), então o resultado vale para o render final.
- Tempo cortado (repetição, pausa encurtada) não existe na timeline; a palavra sai como "cortada".
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from render_final import FPS, project_cuts  # noqa: E402


def timeline_seconds(cuts, rec):
    """Segundo da timeline para um segundo da gravação, ou None se esse trecho foi cortado."""
    at = 0
    for source, first, frames in cuts:
        if cuts[0][0] == source and source != cuts[-1][0]:
            at += frames  # a vinheta é outro arquivo
            continue
        start, end = first / FPS, (first + frames) / FPS
        if start <= rec < end:
            return (at + (rec - start) * FPS) / FPS
        at += frames
    return None


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("projeto")
    p.add_argument("words")
    p.add_argument("--from", dest="start", type=float)
    p.add_argument("--to", dest="end", type=float)
    p.add_argument("--at", type=float)
    p.add_argument("palavras", nargs="*")
    a = p.parse_args()
    cuts = project_cuts(a.projeto)
    if a.at is not None:
        print(timeline_seconds(cuts, a.at))
        return
    if a.start is None or a.end is None:
        raise SystemExit("use --at, ou --from e --to")
    base = timeline_seconds(cuts, a.start)
    if base is None:
        raise SystemExit("o início cai num trecho cortado")
    print(f"início da cena na timeline: {base:.2f}s")
    wanted = {w.lower() for w in a.palavras}
    for word in json.loads(Path(a.words).read_text(encoding="utf-8")):
        text = word["word"].strip(" ,.?!").lower()
        if a.start <= word["start"] <= a.end and (not wanted or text in wanted):
            moved = timeline_seconds(cuts, word["start"])
            print(f"{word['word'].strip():16s} gravação {word['start']:7.2f}s  "
                  + (f"+{moved - base:.2f}s" if moved is not None else "cortada"))


if __name__ == "__main__":
    main()
