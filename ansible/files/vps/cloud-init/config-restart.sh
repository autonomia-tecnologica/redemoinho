#!/usr/bin/env bash
# Reinício por mudança de config. Biblioteca: só define funções, sem efeito ao ser
# lida. Quem chama é o bootstrap.sh (up), depois do `docker compose up -d`.
#
# Motivo: Authelia (configuration.yml, users.yml, segredos) e Headscale (config.yaml,
# policy.hujson) leem a config só na subida, e o `compose up -d` não recria o container quando
# só o conteúdo de um bind mount muda. Por isso aqui cada serviço tem um manifesto: sha256 de
# cada arquivo que ele lê. Manifesto diferente do guardado -> docker restart do serviço ->
# healthcheck HTTP -> só então grava o manifesto novo. Falhou: não grava, e a próxima subida
# tenta de novo. Sem mudança: não reinicia nada.
#
# Registro: $CONFIG_STATE_DIR/<serviço>.manifest (padrão /srv/vpn/.state, 0700, root). Não tem
# conteúdo de arquivo: só nome e sha256. Sem registro (primeira vez) conta como mudança.
# Nunca imprime conteúdo de arquivo; o hash é calculado com sha256sum sobre o arquivo.
#
# Ordem: authelia antes de headscale (o configtest do Headscale exige o issuer no ar).
# Caddy: nunca reiniciado; se o Caddyfile ou o internal.caddy mudou, `caddy reload` (sem queda).
# O bind mount não muda o container, então sem o reload a config nova não entra (visto).
#
# Variáveis (padrões da VPS; os testes apontam para diretórios temporários e para DOCKER/CURL falsos):
#   INFRA, EDGE (config do serviço de borda), VPN_ROOT, SECRETS, CONFIG_STATE_DIR, DOCKER, CURL,
#   AUTHELIA_HEALTH_URL, HEADSCALE_HEALTH_URL, HEALTH_TRIES, HEALTH_SLEEP

: "${INFRA:=/srv/infra}"
: "${EDGE:=$INFRA/edge}"
: "${VPN_ROOT:=/srv/vpn}"
: "${SECRETS:=/etc/infra/secrets}"
: "${CONFIG_STATE_DIR:=$VPN_ROOT/.state}"
: "${DOCKER:=docker}"
: "${CURL:=curl}"
# O Authelia escuta só no IP da tailnet (compose: VPS_TAILNET_IP:9091); em 127.0.0.1
# a porta não existe. O fallback local vale só para teste/ambiente sem tailnet.
: "${AUTHELIA_HEALTH_URL:=http://${VPS_TAILNET_IP:-127.0.0.1}:9091/api/health}"
: "${HEADSCALE_HEALTH_URL:=http://127.0.0.1:8080/health}"
: "${HEALTH_TRIES:=30}"
: "${HEALTH_SLEEP:=2}"

# Arquivos que cada serviço lê na subida (caminhos no host, como o compose os monta).
cr_files() {
  case "$1" in
    authelia)
      printf '%s\n' \
        "$EDGE/authelia/configuration.yml" \
        "$VPN_ROOT/authelia/users.yml" \
        "$SECRETS/authelia/authelia_session_secret" \
        "$SECRETS/authelia/authelia_storage_key" \
        "$SECRETS/authelia/authelia_reset_jwt_secret" \
        "$SECRETS/authelia/authelia_oidc_hmac_secret" \
        "$SECRETS/authelia/authelia_oidc_jwk.pem" \
        "$SECRETS/authelia/headscale_oidc_client_secret_digest" \
        "$SECRETS/authelia/photos_oidc_client_secret_digest" \
        "$SECRETS/authelia/authelia_redis_password"
      ;;
    headscale)
      printf '%s\n' \
        "$INFRA/host/headscale/config.yaml" \
        "$INFRA/host/headscale/policy.hujson" \
        "$SECRETS/headscale/headscale_oidc_client_secret"
      ;;
    caddy)
      # tls.caddy é o ponto de troca do TLS; o certificado estático (lab) também pede reload.
      printf '%s\n' "$VPN_ROOT/caddy/Caddyfile" "$VPN_ROOT/caddy/internal.caddy" \
        "$VPN_ROOT/caddy/tls.caddy" "$VPN_ROOT/caddy/tls/server.crt"
      ;;
    *) return 1 ;;
  esac
}

cr_health_url() {
  case "$1" in
    authelia) printf '%s\n' "$AUTHELIA_HEALTH_URL" ;;
    headscale) printf '%s\n' "$HEADSCALE_HEALTH_URL" ;;
    *) return 1 ;;
  esac
}

# Manifesto atual: linha "total <sha256 do resto>" e uma linha "<nome> <sha256|ausente>" por arquivo.
cr_manifest() {
  local svc="$1" f h total body=""
  cr_files "$svc" >/dev/null || return 1
  while IFS= read -r f; do
    if [[ -f "$f" ]]; then
      h="$(sha256sum -- "$f")" || return 1
      h="${h%% *}"
    else
      h="ausente"
    fi
    body+="$(basename -- "$f") $h"$'\n'
  done < <(cr_files "$svc")
  total="$(printf '%s' "$body" | sha256sum)" || return 1
  total="${total%% *}"
  printf 'total %s\n%s' "$total" "$body"
}

# Compara o manifesto atual com o registro. Imprime: "igual", "sem-registro" ou
# "mudou: <nomes dos arquivos que mudaram>" (só nomes).
cr_reason() {
  local svc="$1" now="$2" sf stored line changed=""
  sf="$CONFIG_STATE_DIR/$svc.manifest"
  if [[ ! -f "$sf" ]]; then
    echo "sem-registro"
    return 0
  fi
  stored="$(cat -- "$sf")" || return 1
  if [[ "${stored%%$'\n'*}" == "${now%%$'\n'*}" ]]; then
    echo "igual"
    return 0
  fi
  while IFS= read -r line; do
    case "$line" in
      total\ *) continue ;;
    esac
    if ! grep -qxF -- "$line" <<<"$stored"; then
      changed+="${line%% *} "
    fi
  done <<<"$now"
  echo "mudou: ${changed% }"
}

# Grava o manifesto (o que o serviço foi subido com) de forma atômica.
cr_store() {
  local svc="$1" manifest="$2" tmp
  install -d -m0700 "$CONFIG_STATE_DIR" || return 1
  tmp="$CONFIG_STATE_DIR/$svc.manifest.tmp"
  (umask 077; printf '%s\n' "$manifest" > "$tmp") || return 1
  mv -f -- "$tmp" "$CONFIG_STATE_DIR/$svc.manifest"
}

# Espera a URL responder 2xx: HEALTH_TRIES tentativas, HEALTH_SLEEP segundos entre elas.
cr_healthy() {
  local url="$1" i
  for ((i = 1; i <= HEALTH_TRIES; i++)); do
    if "$CURL" -fsS --max-time 3 -o /dev/null -- "$url" >/dev/null 2>&1; then
      return 0
    fi
    sleep "$HEALTH_SLEEP"
  done
  return 1
}

# Reinicia só o que mudou. Retorna 1 no primeiro erro (o registro do serviço que falhou não é
# gravado; o serviço seguinte não é tocado).
restart_changed() {
  local svc manifest reason url
  install -d -m0700 "$CONFIG_STATE_DIR" || return 1
  for svc in authelia headscale caddy; do
    manifest="$(cr_manifest "$svc")" || { echo "config $svc: falha ao calcular o hash" >&2; return 1; }
    reason="$(cr_reason "$svc" "$manifest")" || { echo "config $svc: falha ao comparar com o registro" >&2; return 1; }
    if [[ "$svc" == caddy ]]; then
      if [[ "$reason" == igual ]]; then
        echo "config caddy: sem mudança, não recarrega"
        continue
      fi
      echo "config caddy: $reason; caddy reload (sem restart)"
      if ! "$DOCKER" exec caddy caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null; then
        echo "config caddy: caddy reload falhou; registro não gravado (a próxima subida tenta de novo)" >&2
        return 1
      fi
      cr_store "$svc" "$manifest" || return 1
      echo "config caddy: recarregado; registro gravado"
      continue
    fi
    if [[ "$reason" == igual ]]; then
      echo "config $svc: sem mudança, não reinicia"
      continue
    fi
    echo "config $svc: $reason; docker restart $svc"
    if ! "$DOCKER" restart "$svc" >/dev/null; then
      echo "config $svc: docker restart falhou" >&2
      return 1
    fi
    url="$(cr_health_url "$svc")"
    if ! cr_healthy "$url"; then
      echo "config $svc: não ficou saudável em $url; registro não gravado (a próxima subida tenta de novo)" >&2
      return 1
    fi
    cr_store "$svc" "$manifest" || return 1
    echo "config $svc: saudável; registro gravado"
  done
}
