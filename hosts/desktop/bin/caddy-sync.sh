#!/usr/bin/env bash
# Recalcula o que o Caddy do nó lê e recarrega o container só quando algo mudou (NAS: --node nas;
# o padrão desktop é legado, só para o opencode).
#
#   1. render.py gera o Caddyfile do nó a partir de services.yaml (num stage temporário);
#   2. gates.py calcula admin-ips.caddy a partir de `tailscale status --json` e dos grupos de
#      people.yaml (dado de hosts/vps/, só leitura);
#   3. a imagem do Caddy valida o stage inteiro (se falhar, nada é trocado);
#   4. install copia só os arquivos que mudaram para ~/.config/caddy/site (montado em /etc/caddy);
#   5. se mudou algo e o container roda, `caddy reload` (sem reiniciar o container).
#
# `--node NOME` (padrão desktop) escolhe o nó do catálogo: o arquivo é desktop.caddy no desktop e
# desktop-<NOME>.caddy nos outros. O Caddy do nó tem de montar o site e apontar CADDY_CONFIG para ele.
#
# Roda como o próprio usuário (systemd --user, caddy-sync.timer). Sem SSH, sem root.
set -euo pipefail

node="desktop"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --node) node="${2:?--node pede o nome do nó}"; shift 2 ;;
    *) echo "uso: caddy-sync.sh [--node NOME]" >&2; exit 2 ;;
  esac
done

here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"      # hosts/desktop
repo="$(cd "$here/../.." && pwd)"                            # raiz do checkout
people="${PEOPLE_FILE:-$repo/hosts/vps/people.yaml}"     # dado; este script não importa nada de lá
site="${CADDY_SITE_DIR:-$HOME/.config/caddy/site}"
image="${CADDY_IMAGE:-infra/caddy:2.11.9-cf0.2.4}"
container="${CADDY_CONTAINER:-caddy}"

stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT

cfg="$(basename "$(python3 -I "$here/scripts/render.py" "$stage" --node "$node")")"
tailscale status --json | python3 -I "$here/scripts/gates.py" gates --status - --people "$people" --out "$stage"

# Token falso só para o validador: o Caddyfile lê {env.CLOUDFLARE_API_TOKEN} na hora de emitir cert.
docker run --rm -e CLOUDFLARE_API_TOKEN=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa -v"$stage":/etc/caddy:ro "$image" \
  caddy validate --config "/etc/caddy/$cfg" --adapter caddyfile

changed="$(python3 -I "$here/scripts/gates.py" install --stage "$stage" --dest "$site" --config "$cfg")"
if [[ -z "$changed" ]]; then
  echo "sem mudança nos gates"
  exit 0
fi
echo "trocados: $changed"

if [[ "$(docker inspect -f '{{.State.Running}}' "$container" 2>/dev/null || echo false)" == "true" ]]; then
  docker exec "$container" caddy reload --config "/etc/caddy/$cfg" --adapter caddyfile
  echo "caddy recarregado"
else
  echo "container $container parado: arquivos gravados, sem reload"
fi
