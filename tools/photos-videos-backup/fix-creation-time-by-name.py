#!/usr/bin/env python3
"""Corrige a data que o Immich (e qualquer outro indexador) vai mostrar pra um
vídeo, usando a data que já está no nome do arquivo (convenção
`YYYY-MM-DDTHH-MM-SSZ[_N].ext`, a mesma de `normalize-videos-backup.py`) como
fonte da verdade. Nasceu em 16/10 ao montar a library externa do Immich: ele lê
o `creation_time` do container, nunca o nome do arquivo — se o metadado
estiver zerado (`1970-01-01`, comum em `.mov` de iPhone) ou com timestamp de
conversão em massa (`.3gp`/`.wmv`/`.mpg`/`.avi` antigos), ele cai pro `mtime`
do arquivo, que é a data da cópia pro HD, não a captura real.

**Estratégia: só sidecar `.xmp`, nunca remux.** A primeira versão deste script
remuxava (`ffmpeg -c copy` reescrevendo `creation_time` dentro do próprio
arquivo) pra `.mp4 .mov .mkv .3gp .wmv`, e só usava sidecar pra `.avi .mpg`
(onde o remux não funciona: o muxer do avi dropa a tag, e os `.mpg` encontrados
aqui são h264/aac dentro de um container MPEG-PS estrito que rejeita esse
codec). Isso rodou em ~350 arquivos antes de parar: o remux troca os bytes do
arquivo mantendo o MESMO nome, e o `rclone sync` do backup usa
`--ignore-existing` (política de 15/10, ver `normalize-videos-backup.py`) —
então um arquivo remuxado não é reenviado automaticamente, e o Glacier fica
com a versão antiga (metadata errado) sob o mesmo nome. Decisão de 16/10: parar
de remuxar, usar só sidecar `.xmp` (arquivo novo, nunca invalida o que já foi
sincronizado) daqui pra frente, pra qualquer extensão. Os ~350 já remuxados
ficaram como estão (bytes já trocados, já desincronizados do Glacier se já
tivessem sido enviados) — quem quiser o Glacier de volta em dia precisa forçar
reenvio manual desses arquivos específicos.

O Immich lê sidecar `.xmp` tanto pra foto quanto pra vídeo (`exif:
DateTimeOriginal`, mesmo nome-base do arquivo: `video.mp4.xmp`).

Dry-run por padrão. Rodar com --apply pra executar de verdade.
"""
import argparse
import os
import re
from pathlib import Path

PAT = re.compile(r'^(\d{4})-(\d{2})-(\d{2})T(\d{2})-(\d{2})-(\d{2})Z(?:_\d+)?\.[A-Za-z0-9]+$')
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".3gp", ".wmv", ".avi", ".mpg"}

XMP_TEMPLATE = """<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about=""
    xmlns:exif="http://ns.adobe.com/exif/1.0/"
    xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/">
   <exif:DateTimeOriginal>{date}</exif:DateTimeOriginal>
   <photoshop:DateCreated>{date}</photoshop:DateCreated>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
<?xpacket end="w"?>
"""


def expected_date(name: str) -> str | None:
    m = PAT.match(name)
    if not m:
        return None
    y, mo, d, h, mi, s = m.groups()
    return f"{y}-{mo}-{d}T{h}:{mi}:{s}"


def write_sidecar(path: Path, expected: str) -> tuple[bool, str]:
    sidecar = path.with_name(path.name + ".xmp")
    if sidecar.exists():
        return False, "sidecar_already_exists"
    sidecar.write_text(XMP_TEMPLATE.format(date=expected), encoding="utf-8")
    return True, "ok"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path, nargs="?",
                     default=Path("/mnt/Backup/Media/Vídeos"))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    plan = []
    for dirpath, dirnames, filenames in os.walk(args.src):
        if "Sem data" in dirpath:
            continue
        for fn in filenames:
            full = Path(dirpath) / fn
            if full.suffix.lower() not in VIDEO_EXTS:
                continue
            exp = expected_date(fn)
            if exp is None:
                continue
            if full.with_name(full.name + ".xmp").exists():
                continue
            plan.append((full, exp))

    print(f"Sem sidecar ainda, candidatos: {len(plan)}")

    if not args.apply:
        for full, exp in plan:
            print(f"  {full}  data={exp}")
        print("\n[dry-run] nada foi alterado. Rode com --apply pra executar.")
        return

    ok = 0
    fails = []
    for full, exp in plan:
        done, msg = write_sidecar(full, exp)
        if done:
            ok += 1
        else:
            fails.append((full, msg))

    print(f"\nFeito. sidecar_criado={ok} falhas={len(fails)}")
    for full, msg in fails:
        print(f"  FALHA {full}: {msg}")


if __name__ == "__main__":
    main()
