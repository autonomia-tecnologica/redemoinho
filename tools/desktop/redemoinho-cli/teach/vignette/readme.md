# Vinheta escura antiga (legado)

Este gerador produzia a vinheta em MP4 para o OBS. Ele **não é mais usado na aula**:
a vinheta agora é conteúdo da curtain web (logo + `assets/morse.m4a`, tecla `Ctrl+4`), sem vídeo.
Interlúdios não existem ao vivo; vivem na edição.

O arquivo fica como legado do asset de 4 segundos, 1920x1080 a 30 fps, com o logo
horizontal escuro do Autonomia Tecnológica centralizado sobre um fundo quase preto
arroxeado. O MP4 branco em `~/Videos/vinheta-autonomia.mp4` é apenas lido para
reaproveitar o áudio e nunca é alterado.

## Arquivos

- `make-vignette.sh`: gera tudo de forma reproduzível.
- `morse.m4a`: áudio de 4 s extraído da vinheta antiga, ou sintetizado se a extração falhar.
- `preview.png`: folha de contato com os quadros de 0,5 s, 1,5 s, 2,5 s e 3,5 s.
- `build/logo-dark.png`: logo renderizado em PNG transparente (intermediário).
- `../assets/vignette-at-dark.mp4`: o MP4 legado; a aula atual não o usa.

## Como regenerar

```sh
cd tools/desktop/redemoinho-cli/teach/vignette
./make-vignette.sh
```

Ou, a partir de `instance/tools/obs`, pelo alvo que a coleção já usa:

```sh
make vignette
```

Dependências: `ffmpeg`, `ffprobe`, `rsvg-convert` e `python3`. O script também pode ser
chamado de qualquer diretório, porque resolve os caminhos a partir dele mesmo.

Variáveis opcionais:

| Variável | Padrão |
| --- | --- |
| `SOURCE_VIDEO` | `~/Videos/vinheta-autonomia.mp4` |
| `LOGO_SVG` | `brand/identity/autonomia/svg/logo-horizontal-dark.svg` |
| `OUTPUT_MP4` | `instance/tools/obs/assets/vignette-at-dark.mp4` |
| `MORSE_AUDIO` | `morse.m4a` nesta pasta |
| `PREVIEW_PNG` | `preview.png` nesta pasta |
| `BUILD_DIR` | `build/` nesta pasta |

O resultado é determinístico: duas execuções seguidas produzem o mesmo MP4 e o mesmo PNG
(seed fixa no gradiente e no *dither*).

## Uso no OBS

Adicione `vignette-at-dark.mp4` como fonte de mídia em tela cheia ou como transição do tipo
*stinger*. O fundo é opaco de propósito, então não espere transparência no MP4. Para
sobrepor o logo a outra cena sem o fundo, use o PNG transparente gerado em
`build/logo-dark.png` e anime a opacidade no próprio OBS.

## Validação que o script faz

- `ffprobe` confirma H.264, 1920x1080, 30 fps, `yuv420p`, AAC 48 kHz e 4,0 s.
- Mede a luminância média do primeiro quadro com `signalstats` e falha se passar de 48.
- Mede a luminância média máxima do vídeo inteiro e falha se passar de 90, o que pega
  qualquer quadro claro acidental.
- Decodifica o arquivo inteiro com `ffmpeg -v error -i ... -f null -` e falha se houver erro.
- Confirma que o átomo `moov` está antes de `mdat` (*faststart*).

## Cores e medidas

- Fundo: `#0B0714` nas bordas, `#150C24` no centro, em gradiente radial suave.
- Logo: SVG oficial `logo-horizontal-dark.svg`, disco `#7C3AED`, fita branca, texto `#C4B5FD`.
- Logo com 1400 px de largura, centralizado em 1920x1080.
- *Dither* de luminância fixo para o degradê escuro não mostrar faixas depois do H.264.

## Caveat

O áudio é reaproveitado da vinheta antiga, sem remix. Se a extração falhar, o script gera
um padrão de tons discreto em 620 Hz, bem mais baixo que o áudio original, só para o asset
não ficar mudo.
