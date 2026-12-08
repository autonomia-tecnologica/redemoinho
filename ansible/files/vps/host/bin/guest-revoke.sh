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
#   5. na VPS, por SSH: apaga os nós de NOME no Headscale (corte imediato), envia o users.yml
#      novo e roda o `up` da VPS (bootstrap.sh up), que reinicia o Authelia só porque users.yml
#      mudou. Sem `docker restart` à mão. A conta do Headscale fica, sem nós.
# A policy da VPS só muda no próximo `redemoinho deploy vps`; o corte não depende dela.
#
# --sem-vps: só o lado do repo (passos 1 a 4). Os nós e o login continuam até o próximo deploy.
# --dry-run: confere e mostra o plano; não grava nem fala com a VPS.
#
# Variáveis: VPS_SSH (padrão deploy@vps.<dominio>), SSH_KEY (padrão ~/.ssh/id_ed25519),
#   VPN_DOMAIN, SECRETS, SOPSCFG, CATALOG, DESKTOP_CATALOG, VPS_CONFIG, POLICY_OUT.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"   # .../ansible/files/vps/host/bin
vps="$(cd "$here/../.." && pwd)"                     # .../ansible/files/vps
repo="$(cd "$here/../../../../.." && pwd)"               # raiz do checkout
scripts="$(cd "$repo/tools/desktop/redemoinho-cli/deploy/vps" && pwd)"  # deploy/vps

DOMAIN="${VPN_DOMAIN:-example.test}"
SECRETS="${SECRETS:-$repo/instance/dotfiles/secrets.enc.yaml}"
SOPSCFG="${SOPSCFG:-$repo/dotfiles/.sops.yaml}"
CATALOG="${CATALOG:-$vps/people.yaml}"
DESKTOP_CATALOG="${DESKTOP_CATALOG:-$vps/../desktop/services.yaml}"
VPS_CONFIG="${VPS_CONFIG:-$vps/vps.yaml}"
POLICY_OUT="${POLICY_OUT:-$vps/host/headscale/policy.hujson}"
VPS_SSH="${VPS_SSH:-deploy@vps.$DOMAIN}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
GUESTS_PY="$scripts/guests.py"
RENDER_PY="$scripts/render_vps.py"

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

name=""; sem_vps=0; dry=0
while (( $# )); do
  case "$1" in
    --sem-vps) sem_vps=1 ;;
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
[[ -f "$SECRETS" && -f "$SOPSCFG" && -f "$CATALOG" && -f "$DESKTOP_CATALOG" && -f "$VPS_CONFIG" ]] \
  || die "faltam arquivos: $SECRETS, $SOPSCFG, $CATALOG, $DESKTOP_CATALOG ou $VPS_CONFIG"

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
  --desktop-catalog "$DESKTOP_CATALOG" --vps "$VPS_CONFIG" \
  ${extra_args[@]+"${extra_args[@]}"} >/dev/null \
  || die "render falhou sem $name (nada gravado; o catálogo teria zero guest?)"

if (( dry )); then
  echo "== plano (dry-run, nada gravado nem enviado)"
  echo "  people: - $name (grupos: [$groups])"
  echo "  vpn_authelia_users_yml: remove $name"
  echo "  policy: $POLICY_OUT (regenerada)"
  if (( sem_vps )); then echo "  VPS: não (--sem-vps)"; else
    echo "  VPS ($VPS_SSH): apaga nós de $name no Headscale; envia users.yml; roda bootstrap.sh up"
  fi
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

if (( sem_vps )); then
  echo "VPS não tocada (--sem-vps). Rode `redemoinho deploy vps` para cortar."
  exit 0
fi

# 5: VPS. Nós primeiro (corte imediato), depois o login e o Authelia.
ssh_vps() { ssh -i "$SSH_KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=15 "$VPS_SSH" "$@"; }

nodes_json="$(ssh_vps "sudo docker exec headscale headscale nodes list -o json")" \
  || die "não consegui listar os nós na VPS ($VPS_SSH); o repo já foi alterado, rode de novo ou use --sem-vps"
mapfile -t ids < <(jq -r --arg u "$name" '.[] | select(.user.name == $u) | .id' <<<"$nodes_json")
echo "VPS: ${#ids[@]} nó(s) de $name para apagar."
for id in "${ids[@]}"; do
  [[ "$id" =~ ^[0-9]+$ ]] || die "id de nó inesperado: $id"
  ssh_vps "sudo docker exec headscale headscale nodes delete --identifier $id --force" >/dev/null
done

sops --config "$SOPSCFG" -d --extract '["vpn_authelia_users_yml"]' "$SECRETS" \
  | ssh_vps "sudo sh -c 'umask 077; cat > /srv/vpn/authelia/users.yml && chmod 0400 /srv/vpn/authelia/users.yml'"
ssh_vps "sudo /srv/infra/cloud-init/bootstrap.sh up >/dev/null" \
  || die "nós apagados e users.yml enviado, mas o up da VPS falhou; rode o up de novo na VPS"
echo "VPS: nós apagados, users.yml enviado, up rodado (Authelia reiniciado pelo manifesto). Tempo: $(( $(date +%s) - t0 )) s."
echo "A policy da VPS só muda no próximo `redemoinho deploy vps` (o corte não depende dela)."
