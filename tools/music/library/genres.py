#!/usr/bin/env python3
"""Maps MusicBrainz tags (plus country/language) to the 14 library genres.

The genre list is the library standard (user decision, 07/11/2026). Genre names are
data shown to the end user (player genre browsing), so they stay in pt-BR.

Usage:
    python3 genres.py            # dry run: distribution over biblioteca.json
    python3 genres.py --sample 5 # also print 5 example tracks per genre
"""

from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

LIBRARY_JSON = Path(__file__).resolve().parents[3] / "Biblioteca/Música/Biblioteca/biblioteca.json"
RANKING_JSON = LIBRARY_JSON.with_name("ranking.json")

GENRES = [
    "Pop", "Rock", "Pop Rock", "Metal", "Hip Hop", "Eletrônica",
    "Rock Nacional", "MPB", "Samba", "Sertanejo", "Funk Nacional", "Rap Nacional",
    "Clássica / Trilha", "Outros",
]

# (substring, bucket). Specific entries first; a tag counts for every matching rule's bucket
# only once (first match wins).
RULES = [
    ("funk carioca", "funk_br"), ("baile funk", "funk_br"), ("brazilian funk", "funk_br"),
    ("funk brasileiro", "funk_br"), ("funk melody", "funk_br"), ("funk ostentação", "funk_br"),
    ("pagode", "samba"), ("samba", "samba"), ("partido alto", "samba"), ("axé", "samba"),
    ("sertanejo", "sertanejo"), ("forró", "sertanejo"), ("piseiro", "sertanejo"),
    ("mpb", "mpb"), ("bossa", "mpb"), ("tropic", "mpb"), ("brazilian", "mpb"), ("choro", "mpb"),
    ("heavy metal", "metal"), ("thrash", "metal"), ("death metal", "metal"), ("metal", "metal"),
    ("hip hop", "hiphop"), ("hip-hop", "hiphop"), ("rap", "hiphop"), ("trap", "hiphop"),
    ("techno", "electronic"), ("trance", "electronic"), ("house", "electronic"),
    ("electronic", "electronic"), ("edm", "electronic"), ("electro", "electronic"),
    ("drum and bass", "electronic"), ("dubstep", "electronic"), ("eurodance", "electronic"),
    ("classical", "classical"), ("soundtrack", "classical"), ("score", "classical"),
    ("orchestral", "classical"), ("opera", "classical"), ("anime", "classical"),
    ("pop rock", "poprock"), ("soft rock", "poprock"), ("adult contemporary", "poprock"),
    ("power pop", "poprock"),
    ("punk", "rock"), ("grunge", "rock"), ("hard rock", "rock"), ("alternative", "rock"),
    ("indie", "rock"), ("blues rock", "rock"), ("rock", "rock"), ("blues", "rock"),
    ("synth-pop", "pop"), ("synthpop", "pop"), ("dance-pop", "pop"), ("pop", "pop"),
    ("r&b", "pop"), ("rhythm and blues", "pop"), ("soul", "pop"), ("disco", "pop"),
    ("funk", "pop"), ("latin", "pop"), ("reggaeton", "pop"), ("k-pop", "pop"),
]

SOURCE_WEIGHT = {"recording": 1.0, "release_group": 1.0, "artist": 0.8}

# Fallback: the coarse `genero` already stored in biblioteca.json (chart genre / old rules).
COARSE = {
    "Pop": "pop", "Rock": "rock", "Metal": "metal", "Punk": "rock", "Blues": "rock",
    "Hip-Hop/Rap": "hiphop", "Eletrônico/Dance": "electronic", "Disco/Dance": "pop",
    "R&B/Soul": "pop", "Latin": "pop", "Funk": "pop", "Sertanejo": "sertanejo",
    "MPB": "mpb", "Samba/Pagode": "samba", "Infantil/Trilha": "classical",
}

NATIONAL = {
    "rock": "Rock Nacional", "poprock": "Rock Nacional", "pop": "MPB", "hiphop": "Rap Nacional",
    "funk_br": "Funk Nacional", "samba": "Samba", "sertanejo": "Sertanejo", "mpb": "MPB",
    "metal": "Metal", "electronic": "Eletrônica", "classical": "Clássica / Trilha",
}
INTERNATIONAL = {
    "rock": "Rock", "poprock": "Pop Rock", "pop": "Pop", "hiphop": "Hip Hop", "metal": "Metal",
    "electronic": "Eletrônica", "classical": "Clássica / Trilha", "mpb": "Outros",
    "samba": "Outros", "sertanejo": "Outros", "funk_br": "Hip Hop",
}
PRIORITY = ["funk_br", "samba", "sertanejo", "mpb", "metal", "hiphop", "electronic", "classical",
            "poprock", "rock", "pop"]


def bucket_of(tag: str) -> str | None:
    tag = tag.lower()
    for needle, bucket in RULES:
        if needle in tag:
            return bucket
    return None


def classify(tags: dict[str, list[str]] | None, country: str, coarse: str = "",
             portuguese: bool = False) -> str:
    """Returns one of GENRES. `tags` is the ranking.json `mb.tags` dict."""
    score: dict[str, float] = collections.defaultdict(float)
    brazilian = country == "BR" or (not country and portuguese)
    for source, names in (tags or {}).items():
        weight = SOURCE_WEIGHT.get(source, 0.5)
        for i, name in enumerate(names or []):
            b = "funk_br" if brazilian and "funk" in name.lower() else bucket_of(name)
            if b:
                score[b] += weight / (1 + i)
    if not score and coarse in COARSE:
        score[COARSE[coarse]] = 1.0
    table = NATIONAL if brazilian else INTERNATIONAL
    if not score:
        return "MPB" if brazilian else "Outros"
    best = max(score, key=lambda b: (round(score[b], 6), -PRIORITY.index(b)))
    return table[best]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=int, default=0)
    args = parser.parse_args()

    ranking = {}
    for s in json.loads(RANKING_JSON.read_text(encoding="utf-8"))["songs"]:
        rec = (s.get("mb") or {}).get("recording")
        if rec:
            ranking[rec] = s
    library = json.loads(LIBRARY_JSON.read_text(encoding="utf-8"))["musicas"]
    counts: collections.Counter[str] = collections.Counter()
    examples: dict[str, list[str]] = collections.defaultdict(list)
    for m in library:
        r = m.get("ranking") or {}
        s = ranking.get(r.get("mb_recording") or "")
        tags = ((s or {}).get("mb") or {}).get("tags")
        genre = classify(tags, m.get("pais") or "", m.get("genero") or "",
                         m.get("idioma") == "Português")
        counts[genre] += 1
        if len(examples[genre]) < args.sample:
            examples[genre].append(m["pasta"])
    for g in GENRES:
        print(f"{counts[g]:5d}  {g}")
        for e in examples[g]:
            print(f"         - {e}")
    print(f"{sum(counts.values()):5d}  total")


if __name__ == "__main__":
    sys.exit(main())
