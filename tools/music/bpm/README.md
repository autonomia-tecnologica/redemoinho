# music/bpm

`bpm_catalog.py`: catálogo de BPM por faixa para playlists de corrida. O Deezer
(`api.deezer.com`, sem chave) filtra as candidatas; a medição local por segmento
de 30 s decide. Dado em `Biblioteca/Música/BPM/bpm.json` (gerado, fora do
`biblioteca.json`). Regra da sessão: `tools/README.md` e `Biblioteca/README.md`.

`mixer.py`: mix contínuo da mesma playlist (módulo ao lado, chamado pelo `mix`).

    python3 bpm_catalog.py report
    python3 bpm_catalog.py playlist --minutes 60 --grades great,good [--order rank|bpm] [--dry-run]
    python3 bpm_catalog.py mix --minutes 60 --grades great,good [--overlap-bars N]
                               [--name NOME] [--output-dir PASTA] [--keep-work]
                               [--verify] [--dry-run]
    python3 bpm_catalog.py search [--artist NOME]     # top 100 do Deezer, só candidatas
    python3 bpm_catalog.py scan [--prune-bad]         # baixa com spotdl e mede

## Régua

Segmento de 30 s = BPM de grade, a mesma conta da coluna `grid` do
`industrial-visualizer/bpm_scan.py` (o `pace.py` é importado por caminho, do
`config.json`). Seja M a mediana dos segmentos. Fração = segmentos com
|grid − M| ≤ `tolerance_bpm` dividido pelo total de segmentos (segmento sem
batida conta como erro):

- `great` ≥ 0,90, `good` ≥ 0,70, `ok` ≥ 0,55, senão `bad`;
- M fora de `target_min`..`target_max` é sempre `bad`.

Limiares, tolerância e janela estão em `config.json`. A grade é relida dos
segmentos guardados a cada comando, então mudar a régua não mede de novo.

## Estados

`candidate` (veio do Deezer, sem medição), `scanned` (medida, com `grade`),
`download_failed` (tenta de novo até `max_retries`; `reason` diz o motivo). Após o
download, o arquivo novo é conferido contra a faixa (nome ou duração ±15 s); se não
bater, é apagado. Faixa com `grade` nunca é
baixada nem medida de novo. `--prune-bad` apaga só o áudio das `bad`; a entrada
fica, então ela não volta. Chave da entrada: id do Deezer; a deduplicação é por
artista + título sem sufixo `(live)` / `(remix)`, e fica a de maior `rank`.

## Dados

- `seed` (`config.json`): o `deezer-candidates-seed.json`, importado uma vez em
  qualquer comando; depois só acrescenta o que faltar.
- Áudio já em `audio_dir` e ainda sem medição é medido sem baixar.
- `playlist` escolhe por `rank` (popularidade) dentro da janela, sem passar de
  `max_per_artist` por artista nem `max_jump` bpm entre faixas vizinhas. Com
  `--dry-run` nada é gravado.

## Mix contínuo

`mix` usa a mesma seleção do `playlist` e grava, em `output_dir` (`config.json`),
`<nome>.mp3` (320 kbps) e `<nome>.tracklist.txt` (início de cada faixa no mix, BPM
original, e o ajuste local de cada transição). Cada faixa toca no andamento original.

- Transição: `overlap_bars` compassos (4 × 4 batidas) com crossfade de potência
  igual (`qsin`). O downbeat de entrada (primeiro depois de `intro_skip_s`) cai sobre
  o downbeat de saída.
- Só nas janelas de sobreposição (a última parte da saída e a primeira da entrada)
  o `rubberband` (`-M`, mapa de tempo) leva as duas faixas a um andamento comum
  (média dos dois). Fora delas o áudio fica intacto.
- `loudnorm` (`loudness`, −16 LUFS) em cada faixa antes de unir.
- Temporários em `work_dir` (`/tmp`), apagados ao fim, a não ser com `--keep-work`.

### Verificação do desvio (`mix --verify`)

Depois de renderizar, `--verify` mede cada transição no MP3 pronto
(`mixer.measure_mp3`): só as batidas reais de cada lado dentro da janela de
sobreposição, indexadas em períodos a partir do ponto de entrada (sem extrapolar o
grid). Os picos vêm do envelope da banda de clique (`pace.rms_envelope`, janela de
4 ms, passo de 1 ms) e não do `pace.detect_beats`, que devolve um grid integrado
e leria 0 por construção. Por transição: pares, desvio na entrada, mediana, p95 e
máximo, em ms. Resolução: abaixo de uns 5 ms dois cliques não se separam; o teste
sintético acerta 12 e 30 ms a ±2 ms e 0 quando alinhado.

## Testes

    python3 -m pytest tools/music/bpm/tests

Sem rede e sem ffmpeg: régua, deduplicação, seed, recusa de refazer faixa
classificada, limite de taxa do Deezer e playlist (`test_bpm_catalog.py`); fator de
alinhamento de downbeat, grafo do ffmpeg, tracklist e medição do desvio com
cliques sintéticos de offset conhecido (`test_mixer.py`).

## Preferências do Fulano Exemplo (corrida)

- Pouca variação: até 10 bpm na playlist, melhor 5; saltos pequenos entre vizinhas. Não normalizar num BPM só.
- Ordem por popularidade (`rank`). Até "ok" vale; foco em "ótima" e "boa". Faixa ruim fica no `bpm.json`.
- BPM do Deezer é só pré-filtro; manda a medição por segmento. `scan` longo roda em `systemd-run --user -p MemoryMax=4G`.
- Mix pronto vai para o Visualizador: ver `services/visualizer/README.md` (inclui `sync-library.sh` para o NAS).
