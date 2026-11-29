# Rigmar → karaokê do ranking

Regra da casa: **entra no Rigmar só o que está no ranking completo do mml**,
casando artista + título normalizados. A coleção nunca é importada inteira.

## Arquivos

- `cross_rigmar.py` — gera o manifesto `ranking ∩ Rigmar` (e os itens por
  música do archive.org). É o mesmo matcher do produto
  (`~/Codes/ultrastar-chart-generator/src/batch/locate.py`), então manifesto e
  conversor concordam nas chaves.
- `extract_rigmar.py` — de um volume baixado (`.7z` do archive.org ou
  `partNN.rar`), extrai **só** os `.cdg`/áudio do manifesto.
- `Biblioteca/Música/Karaokê/rigmar_raw.csv` — `Raw CSV.csv` do item
  `rigmar-karaoke-collection-2021` (90.474 pares artista/título, cp1252).
- `Biblioteca/Música/Karaokê/ia/{modern,sunfly,mp3cdg}.json` — metadados dos itens por música
  (`ModernRockPopKaraokeCollection1630`, `MutzNutzSunflyKaraokeWorldStarsMegaPack`,
  `KaraokeMP3CDG`), baixados do endpoint `archive.org/metadata/<id>`.

Manifesto: `~/Codes/home/Biblioteca/Música/Biblioteca/rigmar-ranking.tsv`
(colunas `decade, rank, side, curated, artist, title, year, sources,
rigmar_artist, rigmar_title, rigmar_variants, item_file`).

## Estado em 02/11/2026

- Ranking completo (8 décadas): **46.744 músicas**, 23.377 curadas.
- No **inventário real do RAR** (`Biblioteca/Música/Karaokê/rar-contents-list.txt`, 87.855 CDGs):
  **7.637 músicas do ranking** (5.437 curadas). O CSV de song book lista 242
  músicas do ranking que **não têm arquivo** no pacote — por isso ele não é a
  fonte de verdade. Itens por música: HM 487, Sunfly 419, MP3+CDG 7; só 41
  músicas existem neles e não no Rigmar. Manifesto final: **7.678 músicas**
  (5.468 curadas), 7.345 chaves únicas no Rigmar.
- **Só as partes 12 e 13 têm CDG.** Partes 1–11 = 389 GB de áudio (MP3/MP2),
  zero CDG. Part12 = 61.139 CDGs; part13 = 26.716 (1,5 GB).
  Cobertura medida nos volumes baixados (02/11): o **part12 sozinho cobre as
  7.345 músicas** do manifesto (21.944 CDGs, várias versões por música); o part13
  repete 2.115 e não acrescenta nenhuma. Só 1.633 CDGs têm áudio pareado.
- O download do `file1.7z` foi **cancelado** (era áudio, não tinha CDG).
  O `.part` de ~15 GB pode ser apagado.
- No archive.org, `file6.7z` = part11+part12 (70,9 GB) e `file7.7z` = part13
  (1,5 GB) → 72,4 GB. O **torrent original** (`...397GB.torrent`) deixa
  selecionar só part12+part13: **36,9 GB**, o caminho mais barato.

## Extração sem as partes 1–11: testada

Teste feito em 02/11 com um RAR multi-volume sintético (rar 7.23, 7z 26.03):

- `7z l/x part3.rar` **sem** part1/part2: lista e extrai os arquivos
  completos das partes 3–6. Sai com 1 erro (`Data Error`) no arquivo que
  atravessa a emenda part2→part3; os demais saem inteiros.
- `unrar l/x part3.rar` sem as anteriores: lista e extrai os arquivos
  completos; o da emenda é pulado com erro.

Ou seja: **part12+part13 bastam**; perde-se no máximo o arquivo que atravessa
a emenda part11→part12 (um CDG, no máximo). O script já tolera esse erro
parcial (`extract_rigmar.py`).

## Quando as partes chegarem

    # 1. conferir o que elas trazem, sem extrair
    python3 -I extract_rigmar.py --list-only part12.rar part13.rar

    # 2. extrair só o manifesto (CDG + áudio pareado)
    python3 -I extract_rigmar.py --out /home/fulano/Downloads/rigmar-cdg part12.rar part13.rar

    # 3. converter (produto), depois apagar o MP3 da saída
    cd ~/Codes/ultrastar-chart-generator
    .venv/bin/python -m src.batch.cdg_cli --cdg-dir /home/fulano/Downloads/rigmar-cdg \
        --output-dir /home/fulano/Músicas/Biblioteca --language por+eng+spa

O destino é a biblioteca que já existe (`/home/fulano/Músicas/Biblioteca`), que
guarda **chart + capa, sem áudio** — por isso o MP3 do karaokê é descartado
depois da conversão. O CDG é a fonte de letra e tempo; a melodia precisa do
áudio original (o MP3 de karaokê é instrumental e cai no guarda
`no melody found`).

## Pendências

- Rodar `--list-only` no part12/part13 reais e conferir a contagem (esperado:
  até 7.637; o arquivo da emenda pode faltar).
- Instalar os idiomas do Tesseract: `pkexec pacman -S --noconfirm
  tesseract-data-eng tesseract-data-por tesseract-data-spa`.
- Custo da conversão: o pipeline de produção levou **231 s por música**
  (demucs + pitch). 7.637 músicas ≈ 490 h de CPU — decidir um estágio enxuto
  (CDG → letra/tempo/capa, sem demucs) ou paralelizar antes de rodar em massa.
- 41 músicas do manifesto só existem nos itens por música (HM/Sunfly/MP3+CDG)
  e podem ser baixadas individualmente, ~1,6 MB por CDG, sem o Rigmar.

## Na biblioteca (02/11/2026)

Part12+part13 baixados. Regra: pastas
existentes ignoradas; 6.883 pastas novas com 19.529 `.cdg` originais, sem áudio.
