#!/usr/bin/env bash
#
# Heartbeat da central de alertas: publica uma mensagem em `alerts-heartbeat` pelo loopback
# do NAS. Roda pela unit `ntfy-heartbeat.service` (timer de 5 min, usuário admin), que chama
# `/usr/bin/bash <este arquivo>` (o Syncthing grava 0644, então não há exec direto).
#
# O token é só de escrita em `alerts-heartbeat` (criado no ntfy do NAS, services/local-server/ntfy/README.md, seção
# Heartbeat). Fica em ~/.config/ntfy/heartbeat.token (0600, fora do repo). Nunca é impresso: vai para o
# curl por config em stdin, fora da linha de comando.
#
# Sai com 1 se o token não existir ou o ntfy não aceitar a mensagem (o timer marca a unit como falha).
set -eu

TOKEN_FILE="${HEARTBEAT_TOKEN_FILE:-$HOME/.config/ntfy/heartbeat.token}"
NTFY_URL="${NTFY_URL:-http://127.0.0.1:8093}"

if [ ! -r "$TOKEN_FILE" ]; then
  echo "heartbeat: falta o token em $TOKEN_FILE (services/local-server/ntfy/README.md, seção Heartbeat)" >&2
  exit 1
fi
TOKEN="$(tr -d '\n' < "$TOKEN_FILE")"

printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" \
  | curl -fsS -m 15 -K - -H "Title: heartbeat" \
      --data-binary "heartbeat $(date -Iseconds)" \
      "$NTFY_URL/alerts-heartbeat" -o /dev/null
