#!/usr/bin/env bash
# Recalcula o que o Caddy do nó lê e recarrega o container só quando algo mudou (NAS: --node nas).
#
#   1. render.py (deploy/desktop) gera o Caddyfile do nó a partir de services.yaml (num stage temporário);
#   2. gates.py (deploy/desktop) calcula admin-ips.caddy a partir de `tailscale status --json`, dos
#      tags/node_tags do people.yaml público e dos nomes/grupos do `redemoinho.yaml` da instância;
#   3. a imagem do Caddy valida o stage inteiro (se falhar, nada é trocado);
#   4. install copia só os arquivos que mudaram para ~/.config/caddy/site (montado em /etc/caddy);
#   5. se mudou algo e o container roda, `caddy reload` (sem reiniciar o container).
#
# `--node NOME` (padrão desktop) escolhe o nó do catálogo: o arquivo é desktop.caddy no desktop e
# desktop-<NOME>.caddy nos outros. O Caddy do nó tem de montar o site e apontar CADDY_CONFIG para ele.
#
# Catálogo extra (mídia, extras/media/services.yaml): mesclado no núcleo com `--extra-catalog`.
# Procura no checkout aninhado (`$repo/extras/...`) e no repo irmão do NAS (`$repo/../redemoinho-extras/...`);
# `EXTRAS_CATALOG` sobrepõe e aceita mais de um caminho separado por `:` (o drop-in do NAS usa
# dois: a mídia e o catálogo da instância). Ausente, o render segue só com o catálogo núcleo.
#
# Roda como o próprio usuário (systemd --user, caddy-sync.timer). Sem SSH, sem root.
set -euo pipefail

# Valores da casa (domínio e IPs da tailnet) vêm do deploy em /etc/redemoinho/caddy.env,
# gerado a partir de instance/redemoinho.yaml. Sem o arquivo, o catálogo público (placeholders)
# continua valendo; render.py só sobrepõe o que existir no ambiente.
house_env="${CADDY_ENV_FILE:-/etc/redemoinho/caddy.env}"
if [[ -r "$house_env" ]]; then
  set -a
  # shellcheck source=/dev/null
  . "$house_env"
  set +a
fi

node="desktop"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --node) node="${2:?--node pede o nome do nó}"; shift 2 ;;
    *) echo "uso: caddy-sync.sh [--node NOME]" >&2; exit 2 ;;
  esac
done

here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"      # ansible/files/trusted-device
repo="$(cd "$here/../../.." && pwd)"                          # raiz do checkout
deploy="$repo/tools/desktop/redemoinho-cli/deploy/desktop"    # render.py e gates.py
people="${PEOPLE_TEMPLATE:-$repo/ansible/files/border-server/people.yaml}"  # público: só tags/node_tags/formato
config="${INSTANCE_CONFIG:-}"                                      # privado: BORDER_SERVER_ADMIN_USERS/BORDER_SERVER_GUEST_USERS
site="${CADDY_SITE_DIR:-$HOME/.config/caddy/site}"
image="${CADDY_IMAGE:-infra/caddy:2.11.9-dns01}"
container="${CADDY_CONTAINER:-caddy}"
dns_provider="${DNS_PROVIDER:?caddy-sync: falta DNS_PROVIDER em $house_env (chave de instance/redemoinho.yaml; o deploy do NAS grava)}"

# `EXTRAS_CATALOG` aceita mais de um catálogo, separados por `:` (como PATH). O drop-in do NAS
# aponta para o catálogo da extensão de mídia e para o da instância (serviços legados). Sem a
# variável, procura o extras no checkout aninhado e no repo irmão do NAS.
extra_args=()
added=0
if [[ -n "${EXTRAS_CATALOG:-}" ]]; then
  IFS=: read -r -a extra_paths <<< "$EXTRAS_CATALOG"
  for candidate in "${extra_paths[@]}"; do
    [[ -n "$candidate" && -f "$candidate" ]] || continue
    extra_args+=(--extra-catalog "$candidate")
    added=1
  done
fi
if (( ! added )); then
  for candidate in "$repo/extras/media/services.yaml" \
      "$repo/../redemoinho-extras/media/services.yaml"; do
    if [[ -f "$candidate" ]]; then
      extra_args+=(--extra-catalog "$candidate")
      break
    fi
  done
fi

stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT

# Serviços ligados (SERVICES_ENABLED em instance/redemoinho.yaml): o render só gera rota do que a
# instância ligou; sem a chave na lista, nenhum serviço fica ligado; arquivo ilegível como YAML para o sync.
if [[ -z "${REDEMOINHO_SERVICES_ENABLED+x}" && -n "$config" && -r "$config" ]]; then
  enabled_json="$(python3 -I -c 'import json,sys,yaml; v=(yaml.safe_load(open(sys.argv[1])) or {}).get("values") or {}; print(json.dumps(v.get("SERVICES_ENABLED") or []))' "$config")"
  export REDEMOINHO_SERVICES_ENABLED="$enabled_json"
fi
cfg="$(basename "$(python3 -I "$deploy/render.py" "$stage" --node "$node" ${extra_args[@]+"${extra_args[@]}"})")"
# Arquivos TLS que o Caddyfile referencia em /etc/caddy (cert/chave do servidor e CA
# do client_auth do Redemoinho). Eles moram no site, instalados pelo role `api`, e
# entram no stage só para a validação; o install não os toca.
if [[ -f "$stage/tls-files.txt" ]]; then
  while IFS= read -r name; do
    [[ -z "$name" ]] && continue
    [[ -f "$site/$name" ]] || {
      echo "caddy-sync: falta $site/$name (instale os arquivos TLS que o Caddyfile referencia)" >&2
      exit 1
    }
    cp -p "$site/$name" "$stage/$name"
  done < "$stage/tls-files.txt"
fi
config_args=()
[[ -n "$config" && -r "$config" ]] && config_args=(--config "$config")
tailscale status --json | python3 -I "$deploy/gates.py" gates --status - --people "$people" ${config_args[@]+"${config_args[@]}"} --out "$stage"

# Token falso só para o validador: o Caddyfile lê {env.DNS_API_TOKEN} na hora de emitir cert.
docker run --rm -e DNS_PROVIDER="$dns_provider" -e DNS_API_TOKEN=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa -v"$stage":/etc/caddy:ro "$image" \
  caddy validate --config "/etc/caddy/$cfg" --adapter caddyfile

changed="$(python3 -I "$deploy/gates.py" install --stage "$stage" --dest "$site" --config "$cfg")"
if [[ -z "$changed" ]]; then
  echo "sem mudança nos gates"
  exit 0
fi
echo "trocados: $changed"

# Um container em laço de reinício (Caddyfile ainda ausente no primeiro sync) aparece como Running e
# recusa o `docker exec`; nesse caso os arquivos já gravados entram no próximo reinício dele.
if [[ "$(docker inspect -f '{{.State.Running}} {{.State.Restarting}}' "$container" 2>/dev/null || echo false)" == "true false" ]]; then
  docker exec "$container" caddy reload --config "/etc/caddy/$cfg" --adapter caddyfile
  echo "caddy recarregado"
else
  echo "container $container parado ou reiniciando: arquivos gravados, sem reload"
fi
