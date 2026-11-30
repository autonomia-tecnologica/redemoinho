#!/usr/bin/env python3
"""Corrige o backup exportado do Kvaesitso para usar o pacote de ícones Redemoinho.

O Kvaesitso exporta um `.kvaesitso` que é um ZIP com `settings.json`, `meta`,
`favorites.0000`, `widgets2.0000` e outras entradas. Este script troca **apenas**
três chaves de `settings.json`:

    iconsPack         nome do pacote de ícones (`null` = System)
    iconsPackThemed   ícones temáticos do pacote
    iconsThemed       ícones temáticos do launcher

Todo o resto do ZIP (favoritos, grade, widgets, `meta` e entradas desconhecidas) é
copiado byte a byte. O snapshot aplicado é config versionada da porta Android em
`brand/android/kvaesitso/`; este script só aplica o patch — não guarda estado nem
decide o layout.

Uso:
    python3 brand/android/kvaesitso_backup.py ENTRADA.kvaesitso SAIDA.kvaesitso
    python3 brand/android/kvaesitso_backup.py ENTRADA.kvaesitso SAIDA.kvaesitso --no-themed

Padrão: `--icon-pack stream.redemoinho.iconpack` e ícones temáticos ligados.
Só usa a biblioteca padrão; não abre rede, senha nem lê estado da máquina.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import tempfile
import zipfile

SETTINGS_ENTRY = "settings.json"
DEFAULT_ICON_PACK = "stream.redemoinho.iconpack"
THEMED_KEYS = ("iconsPackThemed", "iconsThemed")


class BackupError(Exception):
    """Falha prevista do patch; o CLI transforma em mensagem e código != 0."""


def load_settings(data: bytes) -> dict:
    """Decodifica `settings.json` e exige um objeto JSON."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise BackupError(f"{SETTINGS_ENTRY} não é UTF-8: {exc}") from exc
    try:
        settings = json.loads(text)
    except json.JSONDecodeError as exc:
        raise BackupError(f"{SETTINGS_ENTRY} não é JSON válido: {exc}") from exc
    if not isinstance(settings, dict):
        raise BackupError(f"{SETTINGS_ENTRY} precisa ser um objeto JSON")
    return settings


def patch_settings(settings: dict, icon_pack: str = DEFAULT_ICON_PACK,
                   themed: bool = True) -> dict:
    """Devolve uma cópia de `settings` com só as três chaves do ícone alteradas."""
    patched = dict(settings)
    patched["iconsPack"] = icon_pack
    for key in THEMED_KEYS:
        patched[key] = bool(themed)
    return patched


def _settings_index(archive: zipfile.ZipFile, source: pathlib.Path) -> int:
    indexes = [
        index
        for index, info in enumerate(archive.infolist())
        if info.filename == SETTINGS_ENTRY
    ]
    if not indexes:
        raise BackupError(f"backup sem {SETTINGS_ENTRY}: {source}")
    if len(indexes) > 1:
        raise BackupError(
            f"backup com {len(indexes)} entradas {SETTINGS_ENTRY}; não dá para "
            f"escolher uma sem sobrescrever as outras: {source}"
        )
    return indexes[0]


def _same_file(source: pathlib.Path, destination: pathlib.Path) -> bool:
    if destination.exists():
        try:
            return os.path.samefile(source, destination)
        except OSError:
            return False
    return source.resolve() == destination.resolve()


def patch_backup(source: pathlib.Path, destination: pathlib.Path,
                 icon_pack: str = DEFAULT_ICON_PACK, themed: bool = True) -> pathlib.Path:
    """Lê `source`, grava `destination` com as três chaves corrigidas.

    Preserva todas as entradas, a ordem, os metadados e o comentário do ZIP.
    Recusa sobrescrever a própria entrada e `settings.json` duplicado.
    """
    source = pathlib.Path(source)
    destination = pathlib.Path(destination)
    if not source.is_file():
        raise BackupError(f"entrada não encontrada: {source}")
    if _same_file(source, destination):
        raise BackupError(
            "a saída não pode sobrescrever a entrada; escolha outro arquivo"
        )

    try:
        archive = zipfile.ZipFile(source)
    except zipfile.BadZipFile as exc:
        raise BackupError(f"não é um ZIP válido: {source}: {exc}") from exc

    with archive:
        infos = archive.infolist()
        index = _settings_index(archive, source)
        settings = patch_settings(
            load_settings(archive.read(infos[index])),
            icon_pack=icon_pack,
            themed=themed,
        )
        payload = (json.dumps(settings, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

        destination.parent.mkdir(parents=True, exist_ok=True)
        handle, tmp_name = tempfile.mkstemp(
            prefix=f".{destination.name}.", dir=str(destination.parent)
        )
        os.close(handle)
        tmp = pathlib.Path(tmp_name)
        try:
            with zipfile.ZipFile(tmp, "w") as out:
                out.comment = archive.comment
                for position, info in enumerate(infos):
                    data = payload if position == index else archive.read(info)
                    out.writestr(info, data)
            os.replace(tmp, destination)
        finally:
            if tmp.exists():
                tmp.unlink()
    return destination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Corrige iconsPack/iconsPackThemed/iconsThemed num backup do Kvaesitso.",
        epilog="A saída não pode ser o mesmo arquivo da entrada; o resto do ZIP é preservado.",
    )
    parser.add_argument("entrada", type=pathlib.Path,
                        help="backup .kvaesitso exportado pelo Kvaesitso")
    parser.add_argument("saida", type=pathlib.Path,
                        help="backup .kvaesitso corrigido (arquivo novo)")
    parser.add_argument("--icon-pack", default=DEFAULT_ICON_PACK,
                        help=f"pacote de ícones (padrão: {DEFAULT_ICON_PACK})")
    parser.add_argument("--no-themed", action="store_true",
                        help="desliga iconsPackThemed e iconsThemed")
    args = parser.parse_args(argv)
    if not args.icon_pack.strip():
        parser.error("--icon-pack não pode ser vazio")

    try:
        patch_backup(
            args.entrada,
            args.saida,
            icon_pack=args.icon_pack,
            themed=not args.no_themed,
        )
    except (BackupError, OSError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1

    print(f"backup corrigido: {args.saida}")
    print(f"  iconsPack = {args.icon_pack}")
    print(f"  themed    = {'ligado' if not args.no_themed else 'desligado'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
