#!/usr/bin/env bash
# Gera node-map.json (IPv4 de tailnet -> nome do user Headscale; nó tagueado com tag do
# catálogo `tags:` -> a tag) para o app de aplicações (host/apps). Lê `headscale nodes list -o json`; grava atômico.
#
# Uso: node-map.sh [--dry-run]
#   APPS_DIR      pasta de dados do app (padrão: /srv/vpn/apps)
#   HEADSCALE_CMD comando do CLI do Headscale (padrão: docker exec headscale headscale)
set -euo pipefail

APPS_DIR="${APPS_DIR:-/srv/vpn/apps}"
HEADSCALE_CMD="${HEADSCALE_CMD:-docker exec headscale headscale}"
dry_run=0
[[ "${1:-}" == "--dry-run" ]] && dry_run=1

command -v jq >/dev/null || { echo "precisa de jq" >&2; exit 1; }

# Tags que o catálogo mapeia para grupos (chaves tag:... de `people` no apps.json). Um nó com
# uma dessas tags vale como a tag; os demais valem pelo user. Sem apps.json, nenhuma.
mapped_tags="$(jq -c '[(.people // {}) | keys[] | select(startswith("tag:"))]' "$APPS_DIR/apps.json" 2>/dev/null || echo '[]')"

map="$($HEADSCALE_CMD nodes list -o json | jq --argjson mapped "$mapped_tags" '
  [ .[] | . as $node
    | ((($node.tags // []) + ($node.forced_tags // []) + ($node.valid_tags // [])) | map(select(. as $t | $mapped | index($t)))) as $hit
    | ($node.user.name // "") as $user
    | (if ($hit | length) > 0 then $hit[0] else $user end) as $who
    | $node.ip_addresses[]
    | select(test(":") | not)
    | { key: ., value: $who } ]
  | from_entries
')"

if (( dry_run )); then
  echo "$map"
  exit 0
fi

mkdir -p "$APPS_DIR"
tmp="$(mktemp "$APPS_DIR/.node-map.XXXXXX")"
printf '%s\n' "$map" > "$tmp"
chmod 0644 "$tmp"   # o app roda sem root no container e precisa ler
mv -f "$tmp" "$APPS_DIR/node-map.json"
echo "node-map.json atualizado em $APPS_DIR"
