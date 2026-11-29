# Biblioteca de música — o norte é o JSON

O `biblioteca.json` (na pasta acima, `Biblioteca/`) é a lista completa do que
existe: todo karaokê do UltraStar, com capa, letra e o lugar de cada música no
ranking. Ele manda. Os scripts daqui só o geram e mantêm o destino sincronizado
com ele.

## O que existe e onde

| o quê | onde |
|---|---|
| o norte (o criado) | `Biblioteca/Música/Biblioteca/biblioteca.json` |
| o ranking (o idealizado) | `Biblioteca/Música/Biblioteca/ranking.json` (gerado por `mml publish`; é só isso e o `biblioteca.json` naquela pasta) |
| scripts | `tools/music/library/` |
| catálogo, mapa de pastas, relatórios | `/home/fulano/Músicas/Dados/biblioteca/` |
| workspaces do MML (pool, caches, logs) | `/home/fulano/Músicas/Dados/mml/` |
| chart, capa, letra e `.opus` completo (para ouvir) | `/home/fulano/Músicas/Biblioteca/<pasta>/` |
| fonte UltraStar (charts e áudio) | `/run/media/desktop/ROMS/ultrastar-songs/<pasta>/` |
| S24 (app UltraStar Play) | `/sdcard/Android/data/com.ultrastar.UltraStarPlay/files/Songs/` |
| dados brutos, caches, backups | `/home/fulano/Músicas/Dados/biblioteca/` |

A biblioteca **guarda áudio para ouvir**: o `<pasta>.opus` completo fica ao lado
do chart, e o chart não o cita. Cada pasta pode ter também a separação do
karaokê, `<pasta>.instrumental.opus` e `<pasta>.vocals.opus`, que o chart declara
em `#INSTRUMENTAL` e `#VOCALS` (sem `#AUDIO`/`#MP3`). O áudio do karaokê de
origem continua na fonte (`audio_original.existe = false` e o arquivo que o chart
cita em `karaoke.audio`); os áudios da separação estão em `faixas`.

## O JSON

Uma entrada por música (`musicas[]`), com `resumo` no topo. Campos principais:

- identidade: `pasta`, `artista`, `titulo`, `ano`, `pais`/`paises`, `lado`,
  `genero`, `idioma`, `origem_ultrastar`;
- ranking: `no_mml`, `fora_do_mml`, `bucket` (`biblioteca (curada)`,
  `cauda longa`, `título incerto`, `fora do mml`), `decada`, `rank`, `curada`,
  `score`, `match`, `mb_release_group`, `mb_recording`, `lastfm_listeners`;
- existência: `karaoke {existe, onde, pasta_sdcard, fontes, audio, ...}`,
  `capa {existe, arquivo, px, quadrada, fonte, url}`, `letra {existe, arquivo}`,
  `audio_original {existe}`;
- faixas: `faixas {completo, instrumental, vocals}`, cada uma com `existe`,
  `arquivo`, `origem` e `gravacao_original`. Existência e nome vêm do disco;
  `origem` e `gravacao_original` são preservados da rodada anterior do JSON (o
  disco não os diz). O `resumo` conta `com_completo`, `com_instrumental`,
  `com_vocals` e `com_instrumental_e_vocals`.

`fora_do_mml` é explícito: música fora do ranking não é erro de casamento, é
música que vive fora dele.

## Scripts

| script | função |
|---|---|
| `collection.py` | gera o `biblioteca.json` a partir do disco + ranking (`--json-only` só regrava o JSON) |
| `fetch_covers.py` | busca capa de álbum (CAA → Deezer → iTunes), grava `<pasta>.jpg`, reescreve `#COVER` |
| `retry_covers.py` | segunda tentativa para quem falhou, com nome limpo e outros grupos do MusicBrainz |
| `fallback_covers.py` | último recurso: recorta a capa antiga no centro (quadrado) |
| `normalize_audio_tag.py` | troca `#MP3` por `#AUDIO` **na fonte** (biblioteca e, com `--source`, o SD card) |
| `split_tracks.py` | nas pastas com `.instrumental.opus` e `.vocals.opus`, troca `#AUDIO`/`#MP3` por `#INSTRUMENTAL`/`#VOCALS` no chart (backup `.txt.bak-<data>`; rodar de novo não faz nada; `--root` aponta outra pasta, p. ex. uma cópia de teste) |
| `sync_sdcard.py` | espelha a biblioteca nos destinos (SD card e S24) |

Todos rodam sem argumento em modo seco; `--apply` é que altera.

## Capas

Critério: quadrada (proporção 0,8–1,25), lado ≥ 500 px, máximo 1400. A capa
canônica é `<pasta>.jpg` e o `#COVER` do chart aponta para ela. A rodada de
02/11 fechou **1.701/1.701 quadradas**: 887 buscadas em catálogo (CAA, Deezer,
iTunes), 60 recortadas da capa antiga (não existe capa de álbum para elas) e o
resto mantido. As antigas ficam em `Dados/biblioteca/old-covers/<pasta>/`.

## Sincronização — espelho puro

`sync_sdcard.py` **não altera conteúdo**: compara md5 e copia o arquivo da
biblioteca byte a byte para o destino. Se o `.txt` ou a capa do destino tem
outro nome — inclusive com outra caixa, porque FAT e armazenamento do Android
são case-insensitive — mantém o nome que já está lá para não duplicar. Qualquer
mudança de conteúdo (tag, `#COVER`, correção de letra) é feita **na fonte**,
antes do sync. O relatório de "áudio ausente" é só leitura: ele aponta charts
cujo `#AUDIO` não existe naquela pasta do destino.

- `python3 sync_sdcard.py` — mostra o plano (charts/capas a copiar, áudio que o
  chart cita e não existe no destino, pastas fora da fonte);
- `--apply` — copia e confere md5 no destino;
- `--no-sdcard` / `--no-s24` — restringe o destino (o S24 precisa de adb);
- `--clean-covers` — apaga capas antigas não citadas pelo chart (opcional);
- `--pull-extras` — puxa para `Dados/biblioteca/sync-extras/` as pastas que só
  existem no destino.

O destino guarda também os áudios do karaokê, então ele não é um espelho de
tudo: o sync só governa charts e capas.

## Conferência

Antes de fechar: `collection.py --json-only` e conferir que `resumo` mostra
`com_karaoke = com_capa = capa_quadrada = 1701`, `com_audio_original = 0`, e que
nenhum chart da fonte/biblioteca ainda tem `#MP3`.
