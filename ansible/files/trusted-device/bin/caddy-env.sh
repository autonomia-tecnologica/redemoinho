#!/usr/bin/env bash
# Grava ~/.config/caddy/.env (0600) com DNS_API_TOKEN, lido do cofre sops por pipe.
# O valor nunca vai para argv, para log nem para o chat: sops escreve no stdout, o python lê do
# stdin e escreve no arquivo temporário (criado 0600), que vira o .env por mv. Idempotente.
#
# O nome da chave no cofre é valor da instância: DNS_TOKEN_VAULT_KEY em instance/redemoinho.yaml.
#
# Uso: caddy-env.sh   (sem root; precisa da chave age em ~/.config/sops/age/keys.txt)
set -euo pipefail
umask 077

here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"      # ansible/files/trusted-device
repo="$(cd "$here/../../.." && pwd)"                          # raiz do checkout (tem dotfiles/)
vault="${VAULT_FILE:-$repo/instance/dotfiles/secrets.enc.yaml}"
dest="${CADDY_ENV_FILE:-$HOME/.config/caddy/.env}"
config="${INSTANCE_CONFIG:-$repo/instance/redemoinho.yaml}"
key="$(python3 -I -c 'import sys, yaml
values = (yaml.safe_load(open(sys.argv[1], encoding="utf-8")) or {}).get("values") or {}
print(values.get("DNS_TOKEN_VAULT_KEY") or "")' "$config")"
if [[ ! "$key" =~ ^[A-Za-z0-9_-]+$ ]]; then
  echo "caddy-env: falta DNS_TOKEN_VAULT_KEY (nome da chave no cofre) em $config" >&2
  exit 1
fi

# Só uma linha `DNS_API_TOKEN=<valor>`; valor vazio ou com espaço/quebra aborta.
py='import sys
value = sys.stdin.read().strip()
if not value or "\n" in value or " " in value:
    sys.exit("token vazio ou com espaço/quebra de linha: nada gravado")
sys.stdout.write("DNS_API_TOKEN=" + value + "\n")'

mkdir -p "$(dirname "$dest")"
tmp="$(mktemp "$dest.XXXXXX")"          # mktemp cria com 0600
trap 'rm -f "$tmp"' EXIT

sops decrypt --extract "[\"$key\"]" "$vault" | python3 -I -c "$py" > "$tmp"
chmod 600 "$tmp"
mv -f "$tmp" "$dest"
trap - EXIT
echo "gravado: $dest (0600), chave $key do cofre"
