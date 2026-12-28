#!/usr/bin/env bash
# Religa o OIDC do Headscale quando o Authelia do NAS volta (arch-328, sec-208).
#
# O Headscale sobe com `only_start_if_oidc_is_available: false` (host/headscale/config.yaml): o emissor
# auth.<dominio> é o Authelia do NAS, alcançado pela tailnet que o próprio Headscale coordena, então no
# boot da VPS ele ainda não responde. Sem o emissor na subida, o Headscale cai para o registro por CLI e
# não registra a rota /oidc/callback (404); com o OIDC ativo a rota existe (400 sem code/state). Conferido
# na imagem headscale/headscale:0.29.7.
#
# A cada rodada (headscale-oidc.timer, 1 min): se o /oidc/callback é 404 e o discovery do emissor responde
# 200 pelo Caddy local, reinicia o Headscale uma vez. O túnel WireGuard não depende do servidor de
# controle, então o reinício não derruba a tailnet. Sem mudança, não faz nada.
#
# Uso: headscale-oidc.sh [--dry-run]
#   VPN_DOMAIN     domínio (obrigatório; a unit headscale-oidc.service do role border_server_host o define)
#   HEADSCALE_URL  Headscale local (padrão: http://127.0.0.1:8080)
#   CURL, DOCKER   comandos (o teste troca por falsos)
set -euo pipefail

HEADSCALE_URL="${HEADSCALE_URL:-http://127.0.0.1:8080}"
CURL="${CURL:-curl}"
DOCKER="${DOCKER:-docker}"
dry_run=0
[[ "${1:-}" == "--dry-run" ]] && dry_run=1

domain="${VPN_DOMAIN:-}"
[[ "$domain" =~ ^[A-Za-z0-9.-]+$ ]] || { echo "headscale-oidc: domínio ausente ou inválido" >&2; exit 1; }

code() { "$CURL" -s -o /dev/null --max-time 5 -w '%{http_code}' "$@" || true; }

callback="$(code "$HEADSCALE_URL/oidc/callback")"
if [[ "$callback" == 000 ]]; then
  echo "headscale-oidc: o headscale não responde; nada a fazer (o compose o sobe)"
  exit 0
fi
if [[ "$callback" != 404 ]]; then
  echo "headscale-oidc: OIDC ativo (/oidc/callback $callback)"
  exit 0
fi
# O discovery pelo Caddy desta VPS: o mesmo caminho que o Headscale usa (auth. -> repasse -> NAS).
discovery="$(code --resolve "auth.${domain}:443:127.0.0.1" "https://auth.${domain}/.well-known/openid-configuration")"
if [[ "$discovery" != 200 ]]; then
  echo "headscale-oidc: sem OIDC e o emissor ainda não responde ($discovery); tenta na próxima rodada"
  exit 0
fi
if (( dry_run )); then
  echo "headscale-oidc: reiniciaria o headscale (emissor de volta, OIDC desligado)"
  exit 0
fi
"$DOCKER" restart headscale >/dev/null
echo "headscale-oidc: headscale reiniciado para religar o OIDC"
