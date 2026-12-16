#!/usr/bin/env bash
# Prepara o pacote da API do Redemoinho para o NAS, sem falar com o NAS.
#
# Gera o certificado de admin (CN redemoinho-admin) com a CA de ~/.config/redemoinho-api,
# monta o modelo do upstream.env (Beszel e ntfy no loopback do NAS, sem token) e
# deixa o pacote em instance/api/deploy/. O role `api` copia o pacote no
# deploy. O TLS do servidor é o do Caddy (Let's Encrypt); a CA do Redemoinho só
# valida o certificado de aparelho no client_auth.
#
# Uso: ansible/roles/api/files/prepare-deploy.sh
#
# A passphrase da CA é pedida pelo admin.py no terminal; nada é impresso nem
# gravado em argv, ambiente ou arquivo em claro.
set -euo pipefail

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repo=$(cd -- "$here/../../../.." && pwd)
config=${REDEMOINHO_APP_CONFIG:-$repo/instance/apps/redemoinho/config.json}
ca_dir=${API_CA_DIR:-$HOME/.config/redemoinho-api}
stage=${API_STAGE_DIR:-$repo/instance/api/deploy}
admin="$repo/apps/redemoinho/backend/admin.py"

die() { echo "prepare-deploy: $*" >&2; exit 1; }

command -v python3 >/dev/null 2>&1 || die "python3 não encontrado"
[ -f "$admin" ] || die "admin.py ausente em $admin"
[ -f "$ca_dir/ca.pem" ] || die "CA ausente em $ca_dir; rode $admin init"
[ -f "$ca_dir/ca.key" ] || die "chave da CA ausente em $ca_dir/ca.key"
[ -f "$config" ] || die "config do app ausente em $config"

host=$(python3 - "$config" <<'PY'
import json
import sys
from urllib.parse import urlparse

print(urlparse(json.load(open(sys.argv[1], encoding="utf-8"))["api_url"]).hostname)
PY
)
[ -n "$host" ] || die "não consegui ler o host da API de $config"

echo "certificado de admin (CN redemoinho-admin)" >&2
python3 "$admin" --ca-dir "$ca_dir" admin

[ -f "$ca_dir/revoked.txt" ] || printf '# séries revogadas, uma por linha (hexadecimal)\n' > "$ca_dir/revoked.txt"

mkdir -p "$stage"
umask 077
install -m 0444 "$ca_dir/ca.pem" "$stage/ca.pem"
install -m 0444 "$ca_dir/revoked.txt" "$stage/revoked.txt"
if [ ! -f "$stage/upstream.env" ]; then
  cat > "$stage/upstream.env" <<EOF
# URLs locais das fontes de leitura. Os tokens são provisionados pelo deploy/instância
# quando os usuários de leitura existirem (itens 402/403); vazio = fonte unknown, nunca
# uma tarefa de preenchimento manual. O arquivo é privado (instance/).
REDEMOINHO_API_BESZEL_URL=http://127.0.0.1:8090
REDEMOINHO_API_BESZEL_TOKEN=
REDEMOINHO_API_NTFY_URL=http://127.0.0.1:8093
REDEMOINHO_API_NTFY_TOKEN=
EOF
  chmod 0440 "$stage/upstream.env"
fi

netmap_build="$repo/services/nas/netmap/build.py"
netmap_model="$repo/docs/network/model.example.json"
if [ -f "$netmap_build" ] && [ -f "$netmap_model" ] \
   && python3 -I "$netmap_build" --model "$netmap_model" --api-out "$stage/netmap.json" >/dev/null 2>&1; then
  chmod 0644 "$stage/netmap.json"
else
  printf '{}\n' > "$stage/netmap.json"
  chmod 0644 "$stage/netmap.json"
  echo "aviso: netmap.json não gerou; o mapa fica vazio até o próximo prepare" >&2
fi

cat <<EOF

Pacote pronto em $stage:
  ca.pem revoked.txt upstream.env netmap.json

1. Aplique no NAS (o role copia o pacote e sobe o container):
   redemoinho deploy nas --tags api
2. O Caddy do NAS serve $host com o certificado Let's Encrypt e mTLS no próximo caddy-sync:
   systemctl --user start caddy-sync.service
3. No celular, faça o enrollment; no desktop, aprove com:
   python3 $admin approve <nonce> --csr celular.csr --config $config
4. Confira: getent hosts $host deve devolver o IP da tailnet do NAS.

O pacote tem chave privada: ele fica em instance/ (privado) e não vai para o git.
EOF
