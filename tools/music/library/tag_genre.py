#!/usr/bin/env python3
"""Grava a tag GENRE nos `.opus` do áudio original da biblioteca, a partir do biblioteca.json.

Players como o Musicolet agrupam por gênero lendo a tag de dentro do arquivo. O áudio
não é tocado (só o cabeçalho de tags). Rodar de novo não faz nada: pula o arquivo
que já está com o gênero certo. Só mexe no áudio original (`audio_original`), nunca em instrumental/vocals.

Uso:
    python3 tag_genre.py            # só conta
    python3 tag_genre.py --apply
"""
import argparse
import json
import sys
from pathlib import Path

try:
    from mutagen.oggopus import OggOpus
except ImportError:
    sys.exit("falta o mutagen: rode com ~/.local/share/music-venv/bin/python")

BASE = Path("/home/user/Codes/home/Biblioteca/Música/Biblioteca")
LIBRARY = Path("/home/fulano/Músicas/Biblioteca")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="grava a tag")
    args = ap.parse_args()

    data = json.load(open(BASE / "biblioteca.json", encoding="utf-8"))
    todo = same = no_genre = missing = errors = 0
    for m in data["musicas"]:
        track = m.get("audio_original") or {}
        if not track.get("existe") or not str(track.get("arquivo", "")).lower().endswith(".opus"):
            continue
        genre = (m.get("genero") or "").strip()
        if not genre:
            no_genre += 1
            continue
        path = LIBRARY / m["pasta"] / track["arquivo"]
        if not path.is_file():
            missing += 1
            continue
        try:
            tags = OggOpus(path)
            if (tags.tags or {}).get("genre") == [genre]:
                same += 1
                continue
            todo += 1
            if args.apply:
                tags["genre"] = [genre]
                tags.save()
        except Exception as exc:
            errors += 1
            print(f"ERRO {path.name}: {exc}")
    print(f"{'gravados' if args.apply else 'a gravar'}: {todo} | já certos: {same} | "
          f"sem gênero no json: {no_genre} | arquivo ausente: {missing} | erros: {errors}")


if __name__ == "__main__":
    main()
