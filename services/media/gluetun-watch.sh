#!/bin/sh
# Reinicia o Transmission sempre que o gluetun (re)inicia.
#
# O Transmission usa a rede do gluetun (`network_mode: service:gluetun`). Quando o gluetun reinicia,
# o Transmission fica preso no namespace de rede antigo, morto: não baixa nem atende o RPC. O
# `depends_on` só vale no `docker compose up`; o restart policy do Docker não o respeita.
# Aconteceu no boot de 29/11/2026: o gluetun caiu uma vez ao subir e voltou depois do Transmission.
set -u
G=infra-desktop-gluetun-1
T=infra-desktop-transmission-1

docker events --filter "container=$G" --filter event=start --format '{{.ID}}' |
while read -r _; do
  i=0
  until [ "$(docker inspect -f '{{.State.Health.Status}}' "$G" 2>/dev/null)" = healthy ]; do
    i=$((i + 1)); [ "$i" -gt 60 ] && break
    sleep 5
  done
  echo "gluetun reiniciou; reiniciando $T"
  docker restart "$T"
done
