#!/usr/bin/env bash
# Tira um guest da rede. Roda no desktop. A parte da VPS
# é feita por SSH, com o mesmo padrão do deploy sem segredo em argv.
#
# Uso: guest-revoke.sh NOME [--sem-vps] [--dry-run]
#   Faz, nesta ordem:
#   1. confere que NOME está em people: e que não é admin (admin não se revoga por aqui);
#   2. monta o catálogo sem NOME e roda render.py (catálogo inválido para aqui);
#   3. tira NOME de vpn_authelia_users_yml (instance/dotfiles/secrets.enc.yaml, sops, por pipe);
#   4. grava people.yaml e a policy regenerada (host/headscale/policy.hujson);
#   5. na VPS, por SSH: apaga os nós de NOME no Headscale (corte imediato: sem nó, nada da casa
#      responde). A conta do Headscale fica, sem nós.
# O login sai do Authelia (no NAS desde o arch-328) no próximo `redemoinho deploy nas`, que envia o
# users.yml do cofre e reinicia o Authelia porque ele mudou; sem `docker restart` à mão e sem tocar
# bootstrap.sh up na VPS. A policy da VPS só muda no próximo `redemoinho deploy vps`.
#
# --sem-vps: só o lado do repo (passos 1 a 4). Os nós e o login continuam até o próximo deploy.
# --dry-run: confere e mostra o plano; não grava nem fala com a VPS.
#
# Variáveis: BORDER_SERVER_SSH (padrão deploy@vps.<dominio>), SSH_KEY (padrão ~/.ssh/id_ed25519),
#   VPN_DOMAIN, SECRETS, SOPSCFG, CATALOG, TRUSTED_DEVICE_CATALOG, BORDER_SERVER_CONFIG, POLICY_OUT.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"   # .../ansible/files/border-server/host/bin
vps="$(cd "$here/../.." && pwd)"                     # .../ansible/files/border-server
repo="$(cd "$here/../../../../.." && pwd)"               # raiz do checkout
scripts="$(cd "$repo/tools/desktop/redemoinho-cli/deploy/vps" && pwd)"  # deploy/vps

DOMAIN="${VPN_DOMAIN:-example.test}"
SECRETS="${SECRETS:-$repo/instance/dotfiles/secrets.enc.yaml}"
SOPSCFG="${SOPSCFG:-$repo/dotfiles/.sops.yaml}"
CATALOG="${CATALOG:-$vps/people.yaml}"
TRUSTED_DEVICE_CATALOG="${TRUSTED_DEVICE_CATALOG:-$vps/../desktop/services.yaml}"
BORDER_SERVER_CONFIG="${BORDER_SERVER_CONFIG:-$vps/vps.yaml}"
POLICY_OUT="${POLICY_OUT:-$vps/host/headscale/policy.hujson}"
BORDER_SERVER_SSH="${BORDER_SERVER_SSH:-deploy@vps.$DOMAIN}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
GUESTS_PY="$scripts/guests.py"
RENDER_PY="$scripts/render_border_server.py"

# Catálogo extra (mídia): mesclado no núcleo para a policy não perder esses serviços.
EXTRA_CATALOG="${EXTRA_CATALOG:-}"
if [[ -z "$EXTRA_CATALOG" ]]; then
  for candidate in "$repo/extras/media/services.yaml" "$repo/../redemoinho-extras/media/services.yaml"; do
    [[ -f "$candidate" ]] && { EXTRA_CATALOG="$candidate"; break; }
  done
fi
extra_args=()
[[ -n "$EXTRA_CATALOG" && -f "$EXTRA_CATALOG" ]] && extra_args=(--extra-catalog "$EXTRA_CATALOG")

die() { echo "guest-revoke: $*" >&2; exit 1; }
usage() { awk 'NR==1{next} /^#/{sub(/^# ?/,""); print; next} {exit}' "${BASH_SOURCE[0]}"; }

name=""; sem_border_server=0; dry=0
while (( $# )); do
  case "$1" in
    --sem-vps) sem_border_server=1 ;;
    --dry-run) dry=1 ;;
    -h|--help) usage; exit 0 ;;
    -*) die "opção desconhecida: $1 (ver --help)" ;;
    *) [[ -z "$name" ]] || die "nome repetido: $1"; name="$1" ;;
  esac
  shift
done
[[ -n "$name" ]] || { usage >&2; exit 2; }

re_name='^[a-z][a-z0-9-]{1,30}$'
[[ "$name" =~ $re_name ]] || die "nome inválido: $name"
for cmd in sops python3; do command -v "$cmd" >/dev/null || die "precisa de $cmd"; done
[[ -f "$SECRETS" && -f "$SOPSCFG" && -f "$CATALOG" && -f "$TRUSTED_DEVICE_CATALOG" && -f "$BORDER_SERVER_CONFIG" ]] \
  || die "faltam arquivos: $SECRETS, $SOPSCFG, $CATALOG, $TRUSTED_DEVICE_CATALOG ou $BORDER_SERVER_CONFIG"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
t0=$(date +%s)

# 1: existe e não é admin.
groups="$(python3 -I "$GUESTS_PY" catalog-groups --name "$name" < "$CATALOG")" \
  || die "$name não está em people: (nada alterado)"
case ",$groups," in
  *,admins,*) die "$name está em admins; revogar admin não é feito por este script" ;;
esac

# 2: catálogo sem o guest e render de teste.
python3 -I "$GUESTS_PY" catalog-remove --name "$name" < "$CATALOG" > "$tmp/people.yaml"
python3 -I "$RENDER_PY" "$tmp/render" --domain "$DOMAIN" --people "$tmp/people.yaml" \
  --desktop-catalog "$TRUSTED_DEVICE_CATALOG" --vps "$BORDER_SERVER_CONFIG" \
  ${extra_args[@]+"${extra_args[@]}"} >/dev/null \
  || die "render falhou sem $name (nada gravado; o catálogo teria zero guest?)"

if (( dry )); then
  echo "== plano (dry-run, nada gravado nem enviado)"
  echo "  people: - $name (grupos: [$groups])"
  echo "  vpn_authelia_users_yml: remove $name"
  echo "  policy: $POLICY_OUT (regenerada)"
  if (( sem_border_server )); then echo "  VPS: não (--sem-vps)"; else
    echo "  VPS ($BORDER_SERVER_SSH): apaga nós de $name no Headscale"
  fi
  echo "  depois: redemoinho deploy nas (login sai do Authelia) e redemoinho deploy vps (policy)"
  exit 0
fi

# 3 e 4: repo.
enc="$tmp/secrets.enc.yaml"
if ! { sops --config "$SOPSCFG" -d "$SECRETS" \
      | GUEST_NAME="$name" python3 -I "$GUESTS_PY" users-remove \
      | sops --config "$SOPSCFG" -e --input-type yaml --output-type yaml \
             --filename-override "$SECRETS" /dev/stdin > "$enc"; }; then
  die "gravação do users.yml falhou; instance/dotfiles/secrets.enc.yaml não foi alterado"
fi
chmod 600 "$enc"
mv "$enc" "$SECRETS"
cp "$tmp/people.yaml" "$CATALOG"
cp "$tmp/render/policy.hujson" "$POLICY_OUT"
echo "repo: $name saiu de people: e de users.yml; policy regenerada."

if (( sem_border_server )); then
  echo "VPS não tocada (--sem-vps). Rode 'redemoinho deploy nas' e 'redemoinho deploy vps' para cortar."
  exit 0
fi

# 5: VPS. Só os nós (corte imediato); o login sai no deploy do NAS.
ssh_border_server() { ssh -i "$SSH_KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=15 "$BORDER_SERVER_SSH" "$@"; }

nodes_json="$(ssh_border_server "sudo docker exec headscale headscale nodes list -o json")" \
  || die "não consegui listar os nós na VPS ($BORDER_SERVER_SSH); o repo já foi alterado, rode de novo ou use --sem-vps"
mapfile -t ids < <(jq -r --arg u "$name" '.[] | select(.user.name == $u) | .id' <<<"$nodes_json")
echo "VPS: ${#ids[@]} nó(s) de $name para apagar."
for id in "${ids[@]}"; do
  [[ "$id" =~ ^[0-9]+$ ]] || die "id de nó inesperado: $id"
  ssh_border_server "sudo docker exec headscale headscale nodes delete --identifier $id --force" >/dev/null
done
echo "VPS: nós apagados. Tempo: $(( $(date +%s) - t0 )) s."
echo "Falta: redemoinho deploy nas (tira o login do Authelia) e redemoinho deploy vps (policy)."
