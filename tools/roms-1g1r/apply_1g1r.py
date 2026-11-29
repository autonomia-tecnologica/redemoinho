#!/usr/bin/env python3
"""Aplica o relatório do crc_match.py: extrai os jogos 'curated' do zip de
coleção proper1g1r pra pasta da plataforma, e apaga todo o set antigo que
apareceu no relatório (curated + full-only + no-match — tudo foi processado,
tudo é superado pelo 1G1R). Não toca em nada fora do relatório (homebrew
preservado via --preserve no crc_match.py nunca entra no relatório).

Uso: apply_1g1r.py <platform_dir> <report.txt> <curated_zip>
"""
import io
import sys
import zipfile
from pathlib import Path


def main():
    plat_dir, report_path, curated_zip_path = (Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))

    old_names, games = set(), set()
    for linha in report_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not linha or linha.startswith("#"):
            continue
        bucket, name, _inner, _crc, game = (linha.split("\t") + [""] * 5)[:5]
        old_names.add(name)
        if bucket == "curated" and game:
            games.add(game)

    with zipfile.ZipFile(curated_zip_path) as z:
        prefix = next((n for n in z.namelist() if n.endswith("/")), "")
        extraidos, ja_existia, nao_achou = 0, 0, []
        for game in sorted(games):
            destino = plat_dir / f"{game}.zip"
            if destino.exists():
                ja_existia += 1
                continue
            origem_nome = f"{prefix}{game}.zip"
            if origem_nome not in z.namelist():
                nao_achou.append(game)
                continue
            destino.write_bytes(z.read(origem_nome))
            extraidos += 1

    # nunca apagar um nome que coincide com o nome-alvo 1G1R (o jogo já
    # estava com o nome certo e não precisa ser extraído de novo, mas também
    # não pode ser tratado como "set antigo" descartável).
    manter = {f"{g}.zip" for g in games}
    apagados, nao_existia = 0, 0
    for name in sorted(old_names - manter):
        caminho = plat_dir / name
        if caminho.exists():
            caminho.unlink()
            apagados += 1
        else:
            nao_existia += 1

    print(f"games curated distintos: {len(games)}")
    print(f"  extraídos agora: {extraidos}")
    print(f"  já existiam: {ja_existia}")
    if nao_achou:
        print(f"  NÃO achados no zip de coleção ({len(nao_achou)}): {nao_achou[:10]}")
    print(f"set antigo ({len(old_names)} nomes no relatório):")
    print(f"  apagados: {apagados}")
    print(f"  já não existiam: {nao_existia}")


if __name__ == "__main__":
    main()
