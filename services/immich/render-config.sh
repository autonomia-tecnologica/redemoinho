#!/usr/bin/env bash
# Gera a config OAuth do Immich (login SÓ pelo Authelia da VPS) em ~/.config/immich/immich.json.
#
# O arquivo tem o segredo do cliente OIDC `immich` em claro, então:
#   - mora FORA do repo (~/Biblioteca/Tecnologia/README.md), modo 0600, pasta 0700;
#   - o segredo vem da VPS por ssh (`sudo cat` do arquivo que o `bootstrap.sh gen` criou)
#     e entra por pipe: nunca em argv, nunca em variável de ambiente, nunca no chat;
#   - o compose monta o arquivo ro e aponta IMMICH_CONFIG_FILE para ele.
#
# Login: o `oauth` fica ligado e a senha local (`passwordLogin`) desligada, para o Immich
# aceitar só o OIDC do Authelia. A recuperação de emergência (editar o JSON com
# passwordLogin.enabled true e reiniciar o immich-server) está no README.
#
# Idempotente: regera; só reescreve o arquivo se o conteúdo mudou.
# Pré-requisito: `bootstrap.sh gen` já rodou na VPS (depois do deploy.sh).
#
# Uso:  services/immich/render-config.sh            (gera ~/.config/immich/immich.json)
#       services/immich/render-config.sh --dry-run   (mostra o que faria, sem ssh e sem gravar)
#
# Variáveis (opcionais): VPS (padrão 192.0.2.10, tailnet), ADMIN_USER (admin), PUBKEY_FILE
# (chave dedicada, como no deploy.sh), VPN_DOMAIN (padrão: `domain:` de desktop/services.yaml).
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"            # .../services/immich
catalog="$here/../../hosts/desktop/services.yaml"
VPS="${VPS:-192.0.2.10}"
ADMIN_USER="${ADMIN_USER:-admin}"
PUBKEY_FILE="${PUBKEY_FILE:-$HOME/.ssh/agent_ed25519.pub}"
SECRET_PATH="/etc/infra/secrets/immich/oidc_client_secret"
DEST_DIR="${IMMICH_CONFIG_DIR:-$HOME/.config/immich}"
DEST="$DEST_DIR/immich.json"

die() { echo "render-config: $*" >&2; exit 1; }

dry_run=0
case "${1:-}" in
  "") ;;
  --dry-run) dry_run=1 ;;
  *) die "uso: render-config.sh [--dry-run]" ;;
esac

# Domínio: VPN_DOMAIN, ou o `domain:` do catálogo (uma linha, sem parser de YAML).
DOMAIN="${VPN_DOMAIN:-}"
if [[ -z "$DOMAIN" ]]; then
  [[ -r "$catalog" ]] || die "não achei $catalog"
  DOMAIN="$(sed -n 's/^domain:[[:space:]]*//p' "$catalog" | head -n1 | tr -d '[:space:]')"
fi
[[ -n "$DOMAIN" ]] || die "domínio vazio (VPN_DOMAIN ou desktop/services.yaml)"

if (( dry_run )); then
  echo "dry-run: gravaria $DEST (0600) com issuerUrl https://auth.$DOMAIN, senha local desligada e o segredo lido de $ADMIN_USER@$VPS:$SECRET_PATH (valor não exibido)."
  exit 0
fi

[[ -r "$PUBKEY_FILE" ]] || die "chave dedicada ausente: $PUBKEY_FILE (PUBKEY_FILE)"
install -d -m0700 "$DEST_DIR"

# Segredo: ssh -> stdout do `sudo cat` -> stdin do python. O python lê o segredo do stdin
# e grava o JSON; o código do python vai em -c (não é segredo), o segredo não aparece em argv.
# shellcheck disable=SC2016
PY='
import json, os, sys, tempfile
domain, dest = sys.argv[1], sys.argv[2]
secret = sys.stdin.read().rstrip("\n")
if not secret or "\n" in secret or " " in secret:
    sys.exit("segredo vazio ou com formato inesperado")
cfg = {"oauth": {
    "enabled": True,
    "issuerUrl": "https://auth." + domain,
    "clientId": "immich",
    "clientSecret": secret,
    "scope": "openid profile email",
    "buttonText": "Entrar com Authelia",
    "autoRegister": False,
    "autoLaunch": False,
    "mobileOverrideEnabled": True,
    "mobileRedirectUri": "https://immich.%s/api/oauth/mobile-redirect" % domain,
    "tokenEndpointAuthMethod": "client_secret_post",
}, "passwordLogin": {
    # Só SSO: o Immich não aceita senha local (o `/auth/login` do e-mail/senha fica fechado).
    # Recuperação de emergência no README (editar o JSON e reiniciar o immich-server).
    "enabled": False,
}, "storageTemplate": {
    # Fotos do celular: library/<rótulo do usuário>/<data-hora>.<ext>, dentro de Fotos/Celular no HD.
    "enabled": True,
    "hashVerificationEnabled": True,
    "template": "{{y}}-{{MM}}-{{dd}}T{{HH}}-{{mm}}-{{ss}}",
}}
text = json.dumps(cfg, indent=2, ensure_ascii=False) + "\n"
try:
    old = open(dest, encoding="utf-8").read()
except OSError:
    old = None
if old == text:
    print("sem mudança: " + dest)
    sys.exit(0)
fd, tmp = tempfile.mkstemp(dir=os.path.dirname(dest), prefix=".immich.json.")
with os.fdopen(fd, "w", encoding="utf-8") as f:
    f.write(text)
os.chmod(tmp, 0o600)
os.replace(tmp, dest)
print("gravado: " + dest + " (0600)")
'

umask 077
ssh -i "${PUBKEY_FILE%.pub}" -o IdentitiesOnly=yes "$ADMIN_USER@$VPS" \
    "sudo cat $SECRET_PATH" \
  | python3 -I -c "$PY" "$DOMAIN" "$DEST" \
  || die "falhou (ssh, sudo ou o segredo ausente na VPS: rode bootstrap.sh gen antes)"
