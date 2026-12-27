#!/usr/bin/env bash
# Confere a ACL da rede contra a realidade.
#
# Uso: acl-probe.sh [--dry-run] [--ao-vivo] [--como NOME]... [--help]
#   --dry-run   (padrão) lê policy.hujson (bloco tests), trusted-device/services.yaml e people.yaml, e mostra o que seria
#               conferido e o resultado ESPERADO por identidade. Não toca a VPS nem a rede.
#   --ao-vivo   cria um usuário Headscale efêmero (sem grupo: deve enxergar NADA) e, para cada
#               --como NOME, um nó efêmero extra no usuário NOME (usuário real, sem tocar nos
#               nós dele). Cada identidade vira um tailscale em container (userspace, SOCKS5 em
#               loopback). Confere: cada linha de `tests` cujo src é um usuário, as portas
#               (accept deve conectar, deny não) e cada rota por curl (esperado: 2xx/3xx se a
#               identidade tem acesso, 403/404 se não). Ao fim, apaga só os nós e usuários
#               que criou (limpeza em trap).
#   --como      identidade real a imitar (um por vez, repetível). Não cria grupo nem muda policy.
#
# Limites conhecidos (ver também o relatório da fatia):
#   - srcs `tag:...` dos tests não são conferidos ao vivo (exigiria nó tagueado): só offline.
#   - "conectou" = curl não recebeu connection refused (7) nem timeout (28) via SOCKS.
#   - Caddy responde 404 (não 403) para IP fora do gate; 403/404 são tratados como negado.
#   - Ao vivo usa o headscale e o docker da VPS por SSH; sem validação contra a VPS real ainda.
#
# Saída: uma linha por verificação (ok/FALHA) e exit 0 só se tudo bateu.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"   # .../deploy/vps
repo="$(cd "$here/../../../../.." && pwd)"               # raiz do checkout
vps="$repo/ansible/files/border-server"                        # .../ansible/files/border-server
POLICY="${POLICY:-$vps/host/headscale/policy.hujson}"
CATALOG="${CATALOG:-$vps/people.yaml}"
TRUSTED_DEVICE_CATALOG="${TRUSTED_DEVICE_CATALOG:-$vps/../trusted-device/services.yaml}"
BORDER_SERVER_CONFIG="${BORDER_SERVER_CONFIG:-$vps/vps.yaml}"
# Catálogo extra de mídia (extras/media/services.yaml): entra no render quando existir.
EXTRA_CATALOG="${EXTRA_CATALOG:-}"
if [[ -z "$EXTRA_CATALOG" ]]; then
  for candidate in "$repo/extras/media/services.yaml" "$repo/../redemoinho-extras/media/services.yaml"; do
    [[ -f "$candidate" ]] && { EXTRA_CATALOG="$candidate"; break; }
  done
fi
DOMAIN="${VPN_DOMAIN:-example.test}"
BORDER_SERVER_SSH="${BORDER_SERVER_SSH:-deploy@vps.$DOMAIN}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
TS_IMAGE="${TS_IMAGE:-tailscale/tailscale:v1.102.5}"   # tag fixa, igual ao tailscale do desktop
SOCKS_BASE="${SOCKS_BASE:-11055}"

die() { echo "acl-probe: $*" >&2; exit 1; }
usage() { awk 'NR==1{next} /^#/{sub(/^# ?/,""); print; next} {exit}' "${BASH_SOURCE[0]}"; }

live=0; comos=()
while (( $# )); do
  case "$1" in
    --dry-run) live=0 ;;
    --ao-vivo) live=1 ;;
    --como) comos+=("${2:?--como pede um nome}"); shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "opção desconhecida: $1 (ver --help)" ;;
  esac
  shift
done

command -v jq >/dev/null || die "precisa de jq"
[[ -f "$POLICY" && -f "$CATALOG" && -f "$TRUSTED_DEVICE_CATALOG" && -f "$BORDER_SERVER_CONFIG" ]] || die "faltam $POLICY, $CATALOG, $TRUSTED_DEVICE_CATALOG ou $BORDER_SERVER_CONFIG"

# Rotas (trusted-device/services.yaml) e pessoas (people.yaml) pelo render_border_server.py: sem duplicar regra.
catalog_info() {
  python3 -I - "$here" "$TRUSTED_DEVICE_CATALOG" "$CATALOG" "$BORDER_SERVER_CONFIG" "$EXTRA_CATALOG" <<'PY'
import sys, json
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import render_border_server as render
extra = [Path(sys.argv[5])] if len(sys.argv) > 5 and sys.argv[5] else None
cat = render.load_catalog(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]), extra)
out = {
    "domain": cat["domain"],
    "vps_ip": cat["border_server_tailnet_ip"],
    "desktop": cat["trusted_device_pc"],
    "nas": cat["nodes"]["nas"],
    "routes": [{"host": s["host"], "exposure": s["exposure"], "gate": (s.get("gate") or
               ("admin" if s["exposure"] == "admin" else "")),
               "port": s["port"]} for s in render.routed(cat)],
    "people": {p["name"]: list(p.get("groups") or []) for p in cat["people"]},
}
print(json.dumps(out))
PY
}
info="$(catalog_info)"
jget() { jq -r "$1" <<<"$info"; }

# Pode acessar a rota? Regra do catálogo: admin -> grupo admins; guest -> guest ou admins
# (sem gate de IP). (Espelha render_border_server.py; se mudar a regra lá, mude aqui.)
allowed_route() {  # $1 = groups CSV, $2 = exposure, $3 = gate (não usado desde a fatia 68)
  local g=",$1,"
  case "$2" in
    vps) return 0 ;;  # apps: qualquer um na tailnet chega; o app filtra o que mostra
    admin) [[ "$g" == *,admins,* ]] ;;
    guest) [[ "$g" == *,guest,* || "$g" == *,admins,* ]] ;;
    *) return 1 ;;
  esac
}

# Linhas `tests` da policy: src usuário (sem tag) -> accept/deny, uma por linha.
tests_tsv() {
  jq -r '.tests[] | .src as $s | ((.accept // [])[] | [$s, "accept", .] | @tsv), ((.deny // [])[] | [$s, "deny", .] | @tsv)' "$POLICY"
}

tag_host() {  # tag:proxy[:443] -> host do nó (MagicDNS; o NAS vai pelo IP do catálogo)
  local tag="${1%:[0-9]*}"
  case "$tag" in
    tag:proxy) echo "vps.ts.$DOMAIN" ;;
    tag:homedesktop) echo "$(jget .desktop).ts.$DOMAIN" ;;
    tag:homenas) jget .nas ;;
    *) echo "" ;;
  esac
}

if (( ! live )); then
  echo "== dry-run: nada é executado contra a rede"
  echo "== tests da policy (src -> dst, esperado)"
  while IFS=$'\t' read -r src kind dst; do
    echo "  [$kind] $src -> $dst"
  done < <(tests_tsv)
  echo
  echo "== rotas (esperado por identidade; 2xx/3xx = acesso, 403/404 = negado)"
  printf '  %-44s sem grupo\n' "rota (exposição, gate)"
  jget '.routes[] | [.host, .exposure, .gate] | @tsv' | while IFS=$'\t' read -r host exp gate; do
    if allowed_route "" "$exp" "$gate"; then r=acesso; else r=negado; fi
    printf '  %-44s sem grupo: %s\n' "$host ($exp${gate:+, gate $gate})" "$r"
  done
  for c in "${comos[@]}"; do
    groups="$(jq -r --arg n "$c" '.people[$n] // empty | join(",")' <<<"$info")"
    [[ -n "$groups" || "$(jq -r --arg n "$c" '.people | has($n)' <<<"$info")" == true ]] \
      || die "--como $c: não está em people:"
    echo "  --como $c (grupos: ${groups:-nenhum})"
    jget '.routes[] | [.host, .exposure, .gate] | @tsv' | while IFS=$'\t' read -r host exp gate; do
      if allowed_route "$groups" "$exp" "$gate"; then r=acesso; else r=negado; fi
      echo "    $host: esperado $r"
    done
  done
  echo
  echo "dry-run: nada gravado, nada enviado. Use --ao-vivo para conferir na rede."
  exit 0
fi

# ---------------------------------------------------------------- ao vivo
command -v docker >/dev/null || die "precisa de docker"
command -v curl >/dev/null || die "precisa de curl"
ssh_border_server() { ssh -i "$SSH_KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=15 "$BORDER_SERVER_SSH" "$@"; }
hs() {  # headscale na VPS, argumentos quotados para o shell remoto
  local q; q="$(printf '%q ' "$@")"
  ssh_border_server "sudo docker exec headscale headscale $q"
}

rand="$(tr -dc 'a-z0-9' </dev/urandom | head -c 6)"
probe_user="acl-probe-$rand"
tmp="$(mktemp -d)"
created_users=("$probe_user")
containers=()
fails=0; checks=0

cleanup() {
  for c in "${containers[@]:-}"; do docker rm -f "$c" >/dev/null 2>&1 || true; done
  # só nós criados por este run (given_name começa com acl-probe-$rand)
  hs nodes list -o json 2>/dev/null \
    | jq -r --arg p "acl-probe-$rand" '.[] | select((.given_name // .name // "") | startswith($p)) | .id' \
    | while read -r id; do [[ "$id" =~ ^[0-9]+$ ]] && hs nodes delete --identifier "$id" --force >/dev/null 2>&1 || true; done
  for u in "${created_users[@]}"; do hs users destroy --name "$u" --force >/dev/null 2>&1 || true; done
  rm -rf "$tmp"
}
trap cleanup EXIT

ok()   { checks=$((checks+1)); echo "  ok     $*"; }
fail() { checks=$((checks+1)); fails=$((fails+1)); echo "  FALHA  $*"; }

user_id() { hs users list -o json | jq -r --arg u "$1" '.[] | select(.name == $u) | .id' | head -n1; }

# Sobe um tailscale em container para uma identidade. $1 = nome do usuário, $2 = porta SOCKS local.
start_identity() {
  local user="$1" port="$2" uid key hn cname envf
  uid="$(user_id "$user")"; [[ -n "$uid" ]] || die "usuário $user não existe no Headscale"
  key="$(hs preauthkeys create --user "$uid" --ephemeral --expiration 1h -o json | jq -r '.key')"
  [[ -n "$key" && "$key" != null ]] || die "não consegui chave efêmera para $user"
  hn="$probe_user-$user"; cname="acl-probe-$rand-$user"
  envf="$tmp/$cname.env"; umask 077
  printf 'TS_AUTHKEY=%s\n' "$key" > "$envf"; unset key
  docker run -d --name "$cname" --env-file "$envf" \
    -e TS_USERSPACE=true -e TS_STATE_DIR=/tmp/ts -e TS_HOSTNAME="$hn" \
    -e TS_EXTRA_ARGS="--login-server=https://vpn.$DOMAIN" \
    -e TS_SOCKS5_SERVER=0.0.0.0:1055 -p "127.0.0.1:$port:1055" "$TS_IMAGE" >/dev/null
  containers+=("$cname")
  for _ in $(seq 1 60); do
    if docker exec "$cname" tailscale status --json 2>/dev/null | jq -e '.BackendState == "Running"' >/dev/null; then
      return 0
    fi
    sleep 1
  done
  die "identidade $user não subiu em 60 s (ver: docker logs $cname)"
}

probe_http() {  # $1 porta SOCKS, $2 host; imprime código HTTP ou 000
  curl -s -m 10 -o /dev/null -w '%{http_code}' --socks5-hostname "127.0.0.1:$1" \
    --resolve "$2:443:$(jget .vps_ip)" "https://$2/" 2>/dev/null || true
}
probe_tcp() {  # $1 porta SOCKS, $2 host, $3 porta; 0 = conectou, 1 = negado
  local rc=0
  curl -s -m 8 -o /dev/null --socks5-hostname "127.0.0.1:$1" "http://$2:$3/" 2>/dev/null || rc=$?
  case $rc in 7|28) return 1 ;; *) return 0 ;; esac
}

check_identity() {  # $1 = usuário (ou probe), $2 = porta, $3 = grupos CSV
  local user="$1" port="$2" groups="$3" src
  echo "== identidade: $user (grupos: ${groups:-nenhum})"
  # tests da policy cujo src é este usuário
  while IFS=$'\t' read -r src kind dst; do
    [[ "$src" == "$user@" ]] || continue
    if [[ "$dst" =~ ^(tag:[a-z]+):([0-9]+)$ ]]; then
      h="$(tag_host "${BASH_REMATCH[1]}")"; p="${BASH_REMATCH[2]}"
      if probe_tcp "$port" "$h" "$p"; then got=accept; else got=deny; fi
      [[ "$got" == "$kind" ]] && ok "test $kind $dst" || fail "test $kind $dst (conectou: $got)"
    fi
  done < <(tests_tsv)
  # rotas (process substitution: os contadores ok/fail precisam ficar no shell atual)
  while IFS=$'\t' read -r host exp gate; do
    code="$(probe_http "$port" "$host.$DOMAIN")"
    if allowed_route "$groups" "$exp" "$gate"; then
      if [[ "$code" =~ ^[23] ]]; then ok "rota $host.$DOMAIN -> $code"; else fail "rota $host.$DOMAIN -> $code (esperado 2xx/3xx)"; fi
    else
      if [[ "$code" == 403 || "$code" == 404 ]]; then ok "rota $host.$DOMAIN -> $code (negado)"; else fail "rota $host.$DOMAIN -> $code (esperado 403/404)"; fi
    fi
  done < <(jget '.routes[] | [.host, .exposure, .gate] | @tsv')
}

# Identidade sem grupo: tudo negado.
start_identity "$probe_user" "$SOCKS_BASE"
check_identity "$probe_user" "$SOCKS_BASE" ""

i=1
for c in "${comos[@]}"; do
  groups="$(jq -r --arg n "$c" '.people[$n] // empty | join(",")' <<<"$info")"
  port=$((SOCKS_BASE + i)); i=$((i+1))
  start_identity "$c" "$port"
  check_identity "$c" "$port" "$groups"
done

echo
echo "acl-probe: $checks verificações, $fails falha(s)."
(( fails == 0 )) || exit 1
exit 0
