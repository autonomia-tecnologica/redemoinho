#!/usr/bin/env bash
# Grava ~/.config/media/.env (0600) com a chave e o endereço WireGuard do Surfshark, lidos do cofre
# sops por pipe: o valor nunca vai para argv, log nem chat. Idempotente.
# Cofre: `vpn-client` = chave privada WireGuard do Surfshark; `surfshark_wireguard_addresses` = endereço.
#
# Uso: media-env.sh   (sem root; precisa da chave age em ~/.config/sops/age/keys.txt)
set -euo pipefail
umask 077

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"        # services/media
repo="$(cd "$here/../.." && pwd)"                            # raiz do checkout (tem dotfiles/)
vault="${VAULT_FILE:-$repo/dotfiles/secrets.enc.yaml}"
dest="${MEDIA_ENV_FILE:-$HOME/.config/media/.env}"

mkdir -p "$(dirname "$dest")"
tmp="$(mktemp "$dest.XXXXXX")"          # mktemp cria com 0600
trap 'rm -f "$tmp"' EXIT

for pair in "vpn-client:SURFSHARK_WIREGUARD_PRIVATE_KEY" \
            "surfshark_wireguard_addresses:SURFSHARK_WIREGUARD_ADDRESSES"; do
  key="${pair%%:*}"; var="${pair##*:}"
  value="$(sops decrypt --extract "[\"$key\"]" "$vault")"
  [[ -n "$value" && "$value" != *$'\n'* && "$value" != *" "* ]] \
    || { echo "$key vazio ou com espaço/quebra de linha: nada gravado" >&2; exit 1; }
  printf '%s=%s\n' "$var" "$value" >> "$tmp"
done

chmod 600 "$tmp"
mv -f "$tmp" "$dest"
trap - EXIT
