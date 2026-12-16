# Borda da VPS (entrada da rede)

Stack de serviço da VPS: Caddy, Authelia, Headscale, o app de aplicações, o agente do Beszel e o
Redis da sessão. A definição e a config do Authelia moram em `services/vps/edge/`; a config da
máquina que o compose monta (Caddyfile, Headscale, `redis.conf`) e o firewall ficam em
`ansible/files/vps/host/`.

Imagens com tag exata: `infra/caddy:2.11.9-dns01`, `authelia/authelia:4.39.28`,
`headscale/headscale:0.29.7`, `henrygd/beszel-agent:0.21.2` e `redis:8.12.0-alpine`.

## Como o compose roda

`services/` é separado por local (`nas`, `desktop`, `vps`). O compose da borda fica em
`services/vps/edge/` e resolve `./authelia/` ao lado dele; a config da máquina entra pela variável
`MACHINE_CONFIG`, para o mesmo arquivo valer no checkout e na VPS (onde o deploy copia a pasta para
`/srv/infra/edge/` e a config para `/srv/infra/host/`). O nome do projeto é `host`, o mesmo de antes,
para não duplicar container.

    MACHINE_CONFIG="$PWD/ansible/files/vps/host" DNS_PROVIDER=exemplo DNS_MODULE_VERSION=v1.2.3 \
      docker compose -f services/vps/edge/compose.yaml config -q

## Onde está o resto

- Subida, domínio, segredos, validação e pendências: [`docs/ansible/vps/host.md`](../ansible/vps/host.md).
- Agente do Beszel da VPS: [`beszel`](beszel.md), seção dos agentes.
- O Caddy do desktop (borda do lado de casa) é outro stack: [`caddy`](caddy.md).
