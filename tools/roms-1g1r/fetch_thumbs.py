#!/usr/bin/env python3
"""Busca mídia faltante no libretro-thumbnails via download pontual (API tree
do GitHub + raw.githubusercontent.com), sem clonar o repo inteiro (um clone
cheio por sistema já lotou os 20G de /tmp numa sessão anterior).

Cobre box2dfront<-Named_Boxarts, screenshot<-Named_Snaps,
titlescreen<-Named_Titles, marquee<-Named_Logos. Só baixa o que ainda falta
(exato primeiro, depois por nome normalizado).

Uso: fetch_thumbs.py <platform> <platform_dir> <repo_github>
"""
import json
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FOLDER_TO_TIPO = {
    "Named_Boxarts": "box2dfront",
    "Named_Snaps": "screenshot",
    "Named_Titles": "titlescreen",
    "Named_Logos": "marquee",
}


def normaliza(nome: str) -> str:
    return re.sub(r"[^a-z0-9]", "", nome.lower())


def main():
    plataforma, plat_dir, repo = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
    novos = sorted(p.stem for p in plat_dir.glob("*.zip"))

    tree_cache = Path(f"/tmp/tree_{plataforma}.json")
    if not tree_cache.exists():
        url = f"https://api.github.com/repos/libretro-thumbnails/{repo}/git/trees/master?recursive=1"
        with urllib.request.urlopen(url, timeout=60) as r:
            tree_cache.write_bytes(r.read())
    tree = json.loads(tree_cache.read_text())
    if tree.get("truncated"):
        print(f"[{plataforma}] AVISO: árvore truncada, pode faltar arquivo")

    por_pasta = {}  # pasta -> {stem: path}
    for e in tree["tree"]:
        if e["type"] != "blob" or "/" not in e["path"]:
            continue
        pasta, resto = e["path"].split("/", 1)
        if pasta not in FOLDER_TO_TIPO or not resto.endswith(".png"):
            continue
        por_pasta.setdefault(pasta, {})[resto[:-4]] = e["path"]

    jobs = []  # (destino, path_no_repo)
    for pasta, tipo in FOLDER_TO_TIPO.items():
        indice = por_pasta.get(pasta, {})
        norm_index = None
        for new_name in novos:
            destino = plat_dir / tipo / f"{new_name}.png"
            if destino.exists():
                continue
            path = indice.get(new_name)
            if path is None:
                if norm_index is None:
                    norm_index = {normaliza(k): v for k, v in indice.items()}
                path = norm_index.get(normaliza(new_name))
            if path is not None:
                jobs.append((destino, path))

    print(f"[{plataforma}] {len(jobs)} downloads pendentes de {repo}")

    def baixa(job):
        destino, path = job
        destino.parent.mkdir(exist_ok=True)
        url = "https://raw.githubusercontent.com/libretro-thumbnails/" + repo + "/master/" + \
            "/".join(urllib.parse.quote(p) for p in path.split("/"))
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                destino.write_bytes(r.read())
            return True
        except Exception as e:
            print(f"  ERRO {path}: {e}")
            return False

    ok = 0
    with ThreadPoolExecutor(max_workers=16) as ex:
        for resultado in ex.map(baixa, jobs):
            ok += bool(resultado)
    print(f"[{plataforma}] baixados: {ok}/{len(jobs)}")


if __name__ == "__main__":
    main()
