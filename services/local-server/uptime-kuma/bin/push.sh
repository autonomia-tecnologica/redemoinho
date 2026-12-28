#!/usr/bin/env bash
#
# Envia um heartbeat a um monitor Push do Uptime Kuma. Uso:
#
#   bash push.sh <nome> <up|down> "<mensagem>"
#
# O token de cada monitor fica em ~/.config/uptime-kuma/push-<nome>.token (0600, fora do repo); o
# nome do monitor é o do arquivo. Nunca é impresso: a URL com o token vai para o curl por config em
# stdin, fora da linha de comando. A unit do backup chama com KUMA_TOKEN_DIR (o root lê o token do nas).
#
# Sai com 1 se faltar o token ou o Kuma não aceitar o push (quem chama decide o que fazer com isso).
set -eu

if [ "$#" -ne 3 ]; then
  echo "uso: push.sh <nome> <up|down> \"<mensagem>\"" >&2
  exit 2
fi
name="$1"; status="$2"; msg="$3"
case "$name" in *[!A-Za-z0-9_-]*|"") echo "push: nome inválido" >&2; exit 2 ;; esac
case "$status" in up|down) ;; *) echo "push: status deve ser up ou down" >&2; exit 2 ;; esac

TOKEN_DIR="${KUMA_TOKEN_DIR:-$HOME/.config/uptime-kuma}"
KUMA_URL="${KUMA_URL:-http://127.0.0.1:3001}"
TOKEN_FILE="$TOKEN_DIR/push-$name.token"

if [ ! -r "$TOKEN_FILE" ]; then
  echo "push: falta o token do monitor $name em $TOKEN_FILE (services/local-server/uptime-kuma/README.md)" >&2
  exit 1
fi
TOKEN="$(tr -d '\n' < "$TOKEN_FILE")"
MSG_ENC="$(python3 -I -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$msg")"

printf 'url = "%s/api/push/%s?status=%s&msg=%s&ping="\n' "$KUMA_URL" "$TOKEN" "$status" "$MSG_ENC" \
  | curl -fsS -m 15 -K - -o /dev/null
