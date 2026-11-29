#!/usr/bin/env python3
"""Repasse de mídia pós-1G1R: renomeia mídia antiga pros nomes novos via
mapeamento CRC (old_name -> new_name), com fallback em mídia já baixada do
libretro-thumbnails (match exato e normalizado). Gera relatório final dos
jogos sem nenhuma mídia (pendente de Skyscraper/manual).

Uso: transfer_media.py <plataforma> <pasta_roms> <mapeamento.txt> [<thumbs_dir>]

<mapeamento.txt>: linhas no formato gerado pelo crc_match.py,
  "OLD_NAME.zip  [crc]  ->  NEW_NAME" (sem extensão no NEW_NAME).
<thumbs_dir>: pasta com Named_Boxarts/Named_Snaps/Named_Titles (libretro-thumbnails),
  opcional.
"""
import re
import shutil
import sys
import zipfile
from pathlib import Path

TIPOS = {
    "box2dfront": None,
    "screenshot": None,
    "titlescreen": None,
    "marquee": None,
}
THUMB_MAP = {
    "box2dfront": "Named_Boxarts",
    "screenshot": "Named_Snaps",
    "titlescreen": "Named_Titles",
}


def normaliza(nome: str) -> str:
    return re.sub(r"[^a-z0-9]", "", nome.lower())


EXT_RE = re.compile(
    r"\.(zip|7z|z64|v64|n64|sms|pce|smc|sfc|bin|nes|gba|gbc|gb|rom)$", re.IGNORECASE
)
CRC_RE = re.compile(r"\s*\[[0-9a-fA-F]{6,8}\]\s*$")


def carrega_mapeamento(path: Path) -> dict[str, str]:
    """Lê tanto o formato 'OLD [crc] -> NEW' (crc_match.py/n64_match.py) quanto
    o formato tabulado 'curated\\told_archivo\\told_inner\\tcrc\\tnew_name'
    (pcengine/snes_crc_report.txt)."""
    mapa = {}
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        linha = raw.strip()
        if not linha or linha.startswith("#"):
            continue
        if "\t" in linha:
            partes = linha.split("\t")
            if partes[0] == "curated" and len(partes) >= 5 and partes[4].strip():
                old_stem = EXT_RE.sub("", partes[1].strip())
                mapa[old_stem] = partes[4].strip()
            continue
        if "->" not in linha:
            continue
        left, _, right = linha.rpartition("->")
        left = CRC_RE.sub("", left).strip()
        if "::" in left:
            left = left.split("::", 1)[0].strip()
        old_stem = EXT_RE.sub("", left)
        new_name = right.strip()
        if old_stem and new_name:
            mapa[old_stem] = new_name
    return mapa


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        sys.exit(1)
    plataforma = sys.argv[1]
    pasta = Path(sys.argv[2])
    mapeamento = carrega_mapeamento(Path(sys.argv[3]))
    thumbs_dir = Path(sys.argv[4]) if len(sys.argv) > 4 else None

    novos = sorted(p.stem for p in pasta.glob("*.zip"))
    novos_set = set(novos)
    # descarta mapeamento pra nome que não corresponde a nenhum ROM real
    # (ex: entrada combinada "A | B" de clone múltiplo no DAT) — proteção
    # contra caractere inválido em exFAT (\ / : * ? " < > |) também.
    mapeamento = {k: v for k, v in mapeamento.items() if v in novos_set}
    print(f"[{plataforma}] {len(novos)} ROMs novos, {len(mapeamento)} mapeados do set antigo (válidos)")

    for tipo in TIPOS:
        (pasta / tipo).mkdir(exist_ok=True)

    # Passo 1: renomear mídia antiga pro nome novo via mapeamento CRC
    renomeados = {tipo: 0 for tipo in TIPOS}
    for old_name, new_name in mapeamento.items():
        for tipo in TIPOS:
            old_file = pasta / tipo / f"{old_name}.png"
            new_file = pasta / tipo / f"{new_name}.png"
            if old_file.exists() and not new_file.exists():
                try:
                    shutil.copy2(old_file, new_file)
                    renomeados[tipo] += 1
                except OSError as e:
                    print(f"  ERRO copiando {old_file.name} -> {new_file.name}: {e}")
    for tipo, n in renomeados.items():
        print(f"  {tipo}: +{n} via mapeamento CRC (mídia antiga)")

    # Passo 2: libretro-thumbnails pros que ainda faltam (exato, depois normalizado)
    if thumbs_dir:
        norm_cache = {}
        for tipo, subpasta in THUMB_MAP.items():
            origem = thumbs_dir / subpasta
            if not origem.is_dir():
                continue
            if subpasta not in norm_cache:
                norm_cache[subpasta] = {normaliza(p.stem): p for p in origem.glob("*.png")}
            exato, normalizado = 0, 0
            for new_name in novos:
                destino = pasta / tipo / f"{new_name}.png"
                if destino.exists():
                    continue
                direto = origem / f"{new_name}.png"
                if direto.exists():
                    shutil.copy2(direto, destino)
                    exato += 1
                    continue
                cand = norm_cache[subpasta].get(normaliza(new_name))
                if cand:
                    shutil.copy2(cand, destino)
                    normalizado += 1
            print(f"  {tipo}: +{exato} via libretro-thumbnails (exato), +{normalizado} (normalizado)")

    # Passo 3: fallback de capa (marquee -> box2dfront)
    fallback = 0
    for new_name in novos:
        capa = pasta / "box2dfront" / f"{new_name}.png"
        if not capa.exists():
            marq = pasta / "marquee" / f"{new_name}.png"
            if marq.exists():
                shutil.copy2(marq, capa)
                fallback += 1
    print(f"  box2dfront: +{fallback} via fallback de marquee")

    # Relatório final
    faltando = {tipo: [] for tipo in TIPOS}
    for new_name in novos:
        for tipo in TIPOS:
            if not (pasta / tipo / f"{new_name}.png").exists():
                faltando[tipo].append(new_name)

    print(f"\n=== Estado final ({len(novos)} ROMs) ===")
    for tipo in TIPOS:
        ok = len(novos) - len(faltando[tipo])
        print(f"  {tipo}: {ok}/{len(novos)}")

    sem_nada = [n for n in novos if all(n in faltando[t] for t in TIPOS)]
    print(f"\nSem NENHUMA mídia: {len(sem_nada)}")
    for n in sem_nada:
        print(f"  - {n}")

    relatorio = pasta / f"_repasse_midia_{plataforma}.txt"
    with relatorio.open("w", encoding="utf-8") as f:
        for tipo in TIPOS:
            f.write(f"=== sem {tipo} ({len(faltando[tipo])}) ===\n")
            for n in faltando[tipo]:
                f.write(f"{n}\n")
            f.write("\n")
    print(f"\nRelatório completo em {relatorio}")


if __name__ == "__main__":
    main()
