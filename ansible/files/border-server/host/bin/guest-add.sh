#!/usr/bin/env bash
# Cria um guest na rede. Roda no desktop, onde estão o repo e a
# chave do sops. Não roda na VPS.
#
# Uso: guest-add.sh NOME [--grupos guest] [--nome "Nome de exibição"] [--email E] [--dry-run]
#   NOME       minúsculas, dígitos e hífen (2 a 31). É o usuário no Authelia e no Headscale.
# --grupos grupos em people: (padrão: guest; único grupo de guest).
#
# Faz, nesta ordem; qualquer falha antes da gravação não altera nada:
#   1. confere NOME e que não existe em people: (people.yaml);
#   2. monta o catálogo novo e roda render.py sobre ele (catálogo inválido para aqui);
#   3. gera senha aleatória e hash argon2id pela imagem do Authelia (tag fixa). Nenhuma senha
#      em argv: o próprio Authelia sorteia a senha com --random;
#   4. grava o usuário em vpn_authelia_users_yml (instance/dotfiles/secrets.enc.yaml, sops, por pipe);
#   5. grava people: em people.yaml e a policy regenerada em host/headscale/policy.hujson.
# A senha sai UMA vez, no terminal. Não é gravada em lugar nenhum: passe ao guest por fora.
#
# Depois: `redemoinho deploy vps` (policy) e `redemoinho deploy nas` (users.yml; o Authelia mora no NAS desde o
# arch-328). Não precisa reiniciar o Authelia à mão: o deploy do NAS reinicia o Authelia quando o users.yml muda.
#
# Variáveis (opcionais): VPN_DOMAIN, SECRETS, SOPSCFG, CATALOG, TRUSTED_DEVICE_CATALOG, BORDER_SERVER_CONFIG, POLICY_OUT,
#   GUEST_HASH_CMD (teste: substitui o docker; deve imprimir "Random Password:" e "Digest:").
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"   # .../ansible/files/border-server/host/bin
vps="$(cd "$here/../.." && pwd)"                     # .../ansible/files/border-server
repo="$(cd "$here/../../../../.." && pwd)"               # raiz do checkout (tem dotfiles/)
scripts="$(cd "$repo/tools/desktop/redemoinho-cli/deploy/vps" && pwd)"  # deploy/vps

DOMAIN="${VPN_DOMAIN:-example.test}"
SECRETS="${SECRETS:-$repo/instance/dotfiles/secrets.enc.yaml}"
SOPSCFG="${SOPSCFG:-$repo/dotfiles/.sops.yaml}"
CATALOG="${CATALOG:-$vps/people.yaml}"
TRUSTED_DEVICE_CATALOG="${TRUSTED_DEVICE_CATALOG:-$vps/../desktop/services.yaml}"
BORDER_SERVER_CONFIG="${BORDER_SERVER_CONFIG:-$vps/vps.yaml}"
POLICY_OUT="${POLICY_OUT:-$vps/host/headscale/policy.hujson}"
AUTHELIA_IMAGE="authelia/authelia:4.39.28"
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

die() { echo "guest-add: $*" >&2; exit 1; }
usage() { awk 'NR==1{next} /^#/{sub(/^# ?/,""); print; next} {exit}' "${BASH_SOURCE[0]}"; }

name=""; groups="guest"; display=""; email=""; dry=0
while (( $# )); do
  case "$1" in
    --grupos) groups="${2:?--grupos pede valor}"; shift ;;
    --nome) display="${2:?--nome pede valor}"; shift ;;
    --email) email="${2:?--email pede valor}"; shift ;;
    --dry-run) dry=1 ;;
    -h|--help) usage; exit 0 ;;
    -*) die "opção desconhecida: $1 (ver --help)" ;;
    *) [[ -z "$name" ]] || die "nome repetido: $1"; name="$1" ;;
  esac
  shift
done
[[ -n "$name" ]] || { usage >&2; exit 2; }

re_name='^[a-z][a-z0-9-]{1,30}$'
[[ "$name" =~ $re_name ]] || die "nome inválido: $name (minúsculas, dígitos e hífen; 2 a 31)"
if [[ -n "$email" ]]; then
  [[ "$email" =~ ^[^[:space:]@]+@[^[:space:]@]+$ ]] || die "e-mail inválido: $email"
fi
for cmd in sops python3; do command -v "$cmd" >/dev/null || die "precisa de $cmd"; done
[[ -f "$SECRETS" && -f "$SOPSCFG" && -f "$CATALOG" && -f "$TRUSTED_DEVICE_CATALOG" && -f "$BORDER_SERVER_CONFIG" ]] \
  || die "faltam arquivos: $SECRETS, $SOPSCFG, $CATALOG, $TRUSTED_DEVICE_CATALOG ou $BORDER_SERVER_CONFIG"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# 1 e 2: catálogo novo e render de teste (nada gravado ainda).
python3 -I "$GUESTS_PY" catalog-add --name "$name" --groups "$groups" < "$CATALOG" > "$tmp/people.yaml" \
  || die "não foi possível incluir $name em people: (nada gravado)"
python3 -I "$RENDER_PY" "$tmp/render" --domain "$DOMAIN" --people "$tmp/people.yaml" \
  --desktop-catalog "$TRUSTED_DEVICE_CATALOG" --vps "$BORDER_SERVER_CONFIG" \
  ${extra_args[@]+"${extra_args[@]}"} >/dev/null \
  || die "render falhou com o catálogo novo (nada gravado)"

if (( dry )); then
  echo "== plano (dry-run, nada gravado nem gerado)"
  echo "  usuário Authelia: $name (groups: vpn; displayname: ${display:-$name}; email: ${email:-não informado})"
  echo "  people: + $name groups: [$groups]"
  echo "  secrets: $SECRETS (vpn_authelia_users_yml)"
  echo "  policy: $POLICY_OUT (regenerada)"
  echo "  catálogo novo renderiza sem erro."
  exit 0
fi

# 3: senha e hash. O Authelia sorteia a senha (--random) e imprime a senha e o digest.
if [[ -n "${GUEST_HASH_CMD:-}" ]]; then
  gen_out="$($GUEST_HASH_CMD)"
else
  command -v docker >/dev/null || die "precisa de docker (ou GUEST_HASH_CMD para teste)"
  gen_out="$(docker run --rm "$AUTHELIA_IMAGE" authelia crypto hash generate argon2 --random --random.length 24)"
fi
PW="$(sed -n 's/^Random Password: *//p' <<<"$gen_out" | head -n1)"
DIGEST="$(sed -n 's/^Digest: *//p' <<<"$gen_out" | head -n1)"
gen_out=""
[[ -n "$PW" && "$DIGEST" == '$argon2id$'* ]] || die "saída do Authelia sem senha ou digest (formato diferente?); nada gravado"

# 4: users.yml dentro do sops. Decifra -> acrescenta -> recifra, tudo por pipe (como request-secret.sh).
enc="$tmp/secrets.enc.yaml"
if ! { sops --config "$SOPSCFG" -d "$SECRETS" \
      | GUEST_NAME="$name" GUEST_DIGEST="$DIGEST" GUEST_DISPLAY="${display:-$name}" GUEST_EMAIL="$email" \
        python3 -I "$GUESTS_PY" users-add \
      | sops --config "$SOPSCFG" -e --input-type yaml --output-type yaml \
             --filename-override "$SECRETS" /dev/stdin > "$enc"; }; then
  die "gravação do users.yml falhou; instance/dotfiles/secrets.enc.yaml não foi alterado"
fi
chmod 600 "$enc"
mv "$enc" "$SECRETS"

# 5: catálogo e policy.
cp "$tmp/people.yaml" "$CATALOG"
cp "$tmp/render/policy.hujson" "$POLICY_OUT"

echo "guest-add: $name criado (grupos em people: [$groups]; Authelia: grupo vpn)."
echo
echo "Senha (mostrada UMA vez; não fica salva. Passe ao guest por fora):"
echo "  $PW"
PW=""
echo
echo "Próximos passos:"
echo "  1. Conferir: git -C $repo diff --stat"
echo "  2. redemoinho deploy vps --check; depois redemoinho deploy vps (envia a policy)."
echo "  3. redemoinho deploy nas (envia o users.yml; o deploy reinicia o Authelia porque users.yml mudou)"
echo "  4. Depois que o guest entrar, conferir com tools/desktop/redemoinho-cli/deploy/vps/acl-probe.sh --dry-run."
