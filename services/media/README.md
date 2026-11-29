# media

Suíte arr (Movie-manager, Series-manager, Subtitles, Indexer) do NAS.

## Legenda

- Legenda é do Subtitles; o Streaming só lê o `.srt` externo (plugin Open Subtitles desinstalado).
- Embutida não conta (`use_embedded_subs: false`): o Streaming esconde a embutida.
- Mesmo nome do vídeo, sem sufixo de idioma (`Filme.srt`): o `postprocessing_cmd` chama
  `tools/subtitle-suffix/rename_suffix.py` (montado em `/scripts`); `language_equals: por:por-BR`.
- Filme brasileiro só sai da busca (`profileId` nulo) se for todo em português; com diálogo
  estrangeiro (ex. Bacurau) o perfil pt-BR fica ligado. Decisão por filme, à mão.

## Torrent-client e vpn-client

O Torrent-client usa a rede do vpn-client; se o vpn-client reinicia, o Torrent-client fica no namespace antigo,
morto (sem RPC, sem download). O `depends_on` não cobre restart do Docker, então
`systemd/vpn-client-watch.service` (no NAS) reinicia o Torrent-client a cada start do vpn-client.
