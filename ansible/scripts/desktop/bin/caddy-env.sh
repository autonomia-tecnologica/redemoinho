#!/usr/bin/env bash
# Grava ~/.config/caddy/.env (0600) com CLOUDFLARE_API_TOKEN, lido do cofre sops por pipe.
# O valor nunca vai para argv, para log nem para o chat: sops escreve no stdout, o python lê do
# stdin e escreve no arquivo temporário (criado 0600), que vira o .env por mv. Idempotente.
#
# Uso: caddy-env.sh   (sem root; precisa da chave age em ~/.config/sops/age/keys.txt)
set -euo pipefail
umask 077

here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"      # ansible/scripts/desktop
repo="$(cd "$here/../../.." && pwd)"                          # raiz do checkout (tem dotfiles/)
vault="${VAULT_FILE:-$repo/instance/dotfiles/secrets.enc.yaml}"
dest="${CADDY_ENV_FILE:-$HOME/.config/caddy/.env}"
key="cloudflare_dns01_token"

# Só uma linha `CLOUDFLARE_API_TOKEN=<valor>`; valor vazio ou com espaço/quebra aborta.
py='import sys
value = sys.stdin.read().strip()
if not value or "\n" in value or " " in value:
    sys.exit("token vazio ou com espaço/quebra de linha: nada gravado")
sys.stdout.write("CLOUDFLARE_API_TOKEN=" + value + "\n")'

mkdir -p "$(dirname "$dest")"
tmp="$(mktemp "$dest.XXXXXX")"          # mktemp cria com 0600
trap 'rm -f "$tmp"' EXIT

sops decrypt --extract "[\"$key\"]" "$vault" | python3 -I -c "$py" > "$tmp"
chmod 600 "$tmp"
mv -f "$tmp" "$dest"
trap - EXIT
echo "gravado: $dest (0600), chave $key do cofre"
