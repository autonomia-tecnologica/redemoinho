#!/bin/sh
# Reinicia o Torrent-client sempre que o vpn-client (re)inicia.
#
# O Torrent-client usa a rede do vpn-client (`network_mode: service:vpn-client`). Quando o vpn-client reinicia,
# o Torrent-client fica preso no namespace de rede antigo, morto: não baixa nem atende o RPC. O
# `depends_on` só vale no `docker compose up`; o restart policy do Docker não o respeita.
# Aconteceu no boot de 29/11/2026: o vpn-client caiu uma vez ao subir e voltou depois do Torrent-client.
set -u
G=infra-desktop-vpn-client-1
T=infra-desktop-torrent-client-1

docker events --filter "container=$G" --filter event=start --format '{{.ID}}' |
while read -r _; do
  i=0
  until [ "$(docker inspect -f '{{.State.Health.Status}}' "$G" 2>/dev/null)" = healthy ]; do
    i=$((i + 1)); [ "$i" -gt 60 ] && break
    sleep 5
  done
  echo "vpn-client reiniciou; reiniciando $T"
  docker restart "$T"
done
