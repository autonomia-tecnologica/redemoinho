# media

Suíte arr (Radarr, Sonarr, Bazarr, Prowlarr) do NAS.

## Legenda

- Legenda é do Bazarr; o Jellyfin só lê o `.srt` externo (plugin Open Subtitles desinstalado).
- Embutida não conta (`use_embedded_subs: false`): o Jellyfin esconde a embutida.
- Mesmo nome do vídeo, sem sufixo de idioma (`Filme.srt`): o `postprocessing_cmd` chama
  `tools/subtitle-suffix/rename_suffix.py` (montado em `/scripts`); `language_equals: por:por-BR`.
- Filme brasileiro só sai da busca (`profileId` nulo) se for todo em português; com diálogo
  estrangeiro (ex. Bacurau) o perfil pt-BR fica ligado. Decisão por filme, à mão.

## Transmission e gluetun

O Transmission usa a rede do gluetun; se o gluetun reinicia, o Transmission fica no namespace antigo,
morto (sem RPC, sem download). O `depends_on` não cobre restart do Docker, então
`systemd/gluetun-watch.service` (no NAS) reinicia o Transmission a cada start do gluetun.
