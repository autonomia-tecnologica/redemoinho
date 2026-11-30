# streaming

Streaming (filmes e séries) no NAS, container próprio, `services/streaming/compose.yaml`. Migrado do
desktop em 27/11/2026 (lá era o pacote nativo); os dados e a mídia ficam em `/home/fulano`.

- Subir ou atualizar, no NAS: `docker compose -f /srv/redemoinho/services/streaming/compose.yaml up -d`
- LAN: `<ip-nas-lan>:8096`, de propósito (a TV não está na tailnet). O Caddy do NAS atende
  `streaming.<dominio>` pela tailnet: no catálogo, `exposure: amigos` e `login: app`
  (`hosts/desktop/services.yaml`), ou seja, a ACL da tailnet decide quem chega e o login é o do
  próprio Streaming.
- Dados e mídia: os mounts repetem os caminhos de dentro do desktop (`/var/lib/streaming`,
  `/etc/streaming`, `/var/cache/streaming`, `/var/log/streaming` e `/home/fulano`), porque o banco guarda
  caminho absoluto de metadado. Não remapear.
- Dono e grupos: `user: "945:945"` (dono dos dados copiados), mais `944` (media, leitura da mídia e
  escrita de legenda/NFO) e `992` (render do NAS, Quick Sync em `/dev/dri`).

## Pegadinha: KnownProxies e o gateway da rede

O Caddy do NAS chega pelo gateway da rede do compose, `172.19.0.1`. Esse IP está em `KnownProxies`
(`network.xml`, no config em `/home/fulano/Apps/streaming/etc/streaming`); sem ele o Streaming vê todo
acesso pela tailnet como LAN e o limite de 10 Mbit/s do usuário `visitante` não vale. Se a rede
`streaming_default` for recriada com outro gateway, atualizar o `KnownProxies`.

O resto (imagem, variáveis, volumes, porta, `mem_limit`) está no cabeçalho do `compose.yaml`.
