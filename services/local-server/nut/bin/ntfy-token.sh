#!/usr/bin/env bash
#
# Cria no ntfy do NAS o publicador `nut` (só escrita em `alerts*`) e imprime o token, e só ele, na
# saída padrão, para entrar direto no install.sh pelo pipe, sem passar pelo terminal nem pelo chat:
#
#   ssh -t nas '/srv/redemoinho/services/local-server/nut/bin/ntfy-token.sh \
#     | sudo /srv/redemoinho/services/local-server/nut/bin/install.sh ... --ntfy-token-stdin'
#
# Roda no NAS como o usuário `admin` (que fala com o docker), a partir do stack do ntfy
# (services/local-server/ntfy/README.md, seção Contas e tokens). A senha da conta é aleatória, nunca impressa, e
# ninguém a usa: o acesso é pelo token. Cada execução cria um token novo (o anterior segue válido até
# `ntfy token remove`); o usuário e a permissão são criados uma vez.
set -euo pipefail

COMPOSE="${NTFY_COMPOSE:-/srv/redemoinho/services/local-server/ntfy/compose.yaml}"
USER_NAME="nut"

die() { echo "erro: $*" >&2; exit 1; }
ntfyc() { docker compose -f "$COMPOSE" run --rm -T "$@"; }

[[ -f $COMPOSE ]] || die "não achei $COMPOSE (rode no NAS; ou defina NTFY_COMPOSE)"

# Usuário: cria se não existir. A senha vai ao container por variável de ambiente (padrão do README
# do ntfy) e some em seguida.
if ! ntfyc ntfy user list 2>/dev/null | grep -qw "$USER_NAME"; then
  NTFY_PASSWORD="$(openssl rand -hex 24)"
  export NTFY_PASSWORD
  ntfyc -e NTFY_PASSWORD ntfy user add "$USER_NAME" >&2 || die "não consegui criar o usuário $USER_NAME"
  unset NTFY_PASSWORD
fi
ntfyc ntfy access "$USER_NAME" 'alerts*' wo >&2 || die "não consegui dar escrita em alerts* a $USER_NAME"

out="$(ntfyc ntfy token add --label nut "$USER_NAME" 2>&1)" || die "não consegui criar o token"
token="$(grep -o 'tk_[A-Za-z0-9]\+' <<<"$out" | head -n1 || true)"
[[ -n $token ]] || die "o ntfy não devolveu um token (saída não impressa por conter segredo)"
printf '%s\n' "$token"
