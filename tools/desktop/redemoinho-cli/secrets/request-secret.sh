#!/usr/bin/env bash
# Abre um popup (zenity) para o <usuario> digitar segredos e grava cada um em
# instance/dotfiles/secrets.enc.yaml (sops+age). O valor nunca passa pela sessão da LLM,
# nem por argv, nem por arquivo em claro: decifra -> acrescenta -> recifra via pipe.
#
# Uso: request-secret.sh <chave> [<chave>...]   ex.: opensubtitles_user opensubtitles_pass
# Chave que termina em _pass/_password/_key/_token/_secret abre campo oculto.
# Cancelar o popup, ou deixar vazio, pula a chave (não grava nada).
set -euo pipefail
SECRETS="${SECRETS:-$HOME/Repos/redemoinho/instance/dotfiles/secrets.enc.yaml}"
# sops acha o .sops.yaml pelo cwd quando lê de /dev/stdin; aponta explícito.
SOPSCFG="$(dirname "$SECRETS")/.sops.yaml"

for k in "$@"; do
  hide=()
  [[ "$k" =~ (_pass|_password|_key|_token|_secret)$ ]] && hide=(--hide-text)
  val=$(zenity --entry "${hide[@]}" --title="Segredo: $k" \
        --text="Valor para $k
Vai direto para o sops. A sessão não vê." --width=420) \
    || { echo "pulado: $k"; continue; }
  [ -n "$val" ] || { echo "vazio, pulado: $k"; continue; }
  # O temporário nasce fora da pasta versionada: a sessão commita a
  # árvore em qualquer momento e um `secrets.enc.yaml.XXXXXX` vira ruído.
  cachedir="${XDG_CACHE_HOME:-$HOME/.cache}/segredos"
  install -d -m 700 "$cachedir"
  tmp=$(mktemp "$cachedir/secrets.enc.yaml.XXXXXX")
  if KEY="$k" VAL="$val" python3 -I -c '
import os, sys, yaml
d = yaml.safe_load(sys.stdin) or {}
d[os.environ["KEY"]] = os.environ["VAL"]
yaml.safe_dump(d, sys.stdout, sort_keys=False, allow_unicode=True)
' < <(sops --config "$SOPSCFG" -d "$SECRETS") \
    | sops --config "$SOPSCFG" -e --input-type yaml --output-type yaml \
           --filename-override "$SECRETS" /dev/stdin > "$tmp"; then
    chmod 600 "$tmp"
    mv "$tmp" "$SECRETS"
    echo "gravado: $k"
  else
    rm -f "$tmp"
    echo "falhou: $k" >&2
  fi
done
