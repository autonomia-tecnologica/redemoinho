#!/usr/bin/env bash
# Prepara o pacote da API do painel para o NAS, sem falar com o NAS.
#
# Gera/renova o certificado do servidor (SAN painel.<dominio>, serverAuth) e o
# certificado de admin (CN painel-admin) com a CA de ~/.config/painel, monta o
# modelo do upstream.env (Beszel e ntfy no loopback do NAS, sem token) e deixa o
# pacote em instance/painel/deploy/. O role `panel` copia o pacote no deploy.
#
# Uso: ansible/roles/panel/files/prepare-deploy.sh [dominio]
#
# A passphrase da CA é pedida pelo admin.py no terminal; nada é impresso nem
# gravado em argv, ambiente ou arquivo em claro.
set -euo pipefail

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repo=$(cd -- "$here/../../../.." && pwd)
config=${REDEMOINHO_PANEL_CONFIG:-$repo/instance/apps/panel/config.json}
ca_dir=${PANEL_CA_DIR:-$HOME/.config/painel}
stage=${PANEL_STAGE_DIR:-$repo/instance/painel/deploy}
admin="$repo/apps/panel/backend/admin.py"

die() { echo "prepare-deploy: $*" >&2; exit 1; }

command -v python3 >/dev/null 2>&1 || die "python3 não encontrado"
[ -f "$admin" ] || die "admin.py ausente em $admin"
[ -f "$ca_dir/ca.pem" ] || die "CA ausente em $ca_dir; rode $admin init"
[ -f "$ca_dir/ca.key" ] || die "chave da CA ausente em $ca_dir/ca.key"
[ -f "$config" ] || die "config do app ausente em $config"

domain=${1:-}
if [ -z "$domain" ]; then
  domain=$(python3 - "$config" <<'PY'
import json
import sys
from urllib.parse import urlparse

print(urlparse(json.load(open(sys.argv[1], encoding="utf-8"))["api_url"]).hostname)
PY
)
fi
[ -n "$domain" ] || die "não consegui ler o domínio de $config"
host="painel.$domain"

echo "certificado do servidor ($host)" >&2
python3 "$admin" --ca-dir "$ca_dir" server "$host"

echo "certificado de admin (CN painel-admin)" >&2
python3 "$admin" --ca-dir "$ca_dir" admin

[ -f "$ca_dir/revoked.txt" ] || printf '# séries revogadas, uma por linha (hexadecimal)\n' > "$ca_dir/revoked.txt"

mkdir -p "$stage"
umask 077
install -m 0444 "$ca_dir/ca.pem" "$stage/ca.pem"
install -m 0444 "$ca_dir/revoked.txt" "$stage/revoked.txt"
install -m 0444 "$ca_dir/server.pem" "$stage/server.pem"
install -m 0440 "$ca_dir/server.key" "$stage/server.key"
if [ ! -f "$stage/upstream.env" ]; then
  cat > "$stage/upstream.env" <<EOF
# Preencha os tokens fora do chat e deste arquivo; ele é privado (instance/).
PAINEL_BESZEL_URL=http://127.0.0.1:8090
PAINEL_BESZEL_TOKEN=
PAINEL_NTFY_URL=http://127.0.0.1:8093
PAINEL_NTFY_TOKEN=
EOF
  chmod 0440 "$stage/upstream.env"
fi

cat <<EOF

Pacote pronto em $stage:
  ca.pem revoked.txt server.pem server.key upstream.env

1. Preencha PAINEL_BESZEL_TOKEN e PAINEL_NTFY_TOKEN em $stage/upstream.env.
2. Aplique no NAS (o role copia o pacote e sobe o container):
   redemoinho deploy nas --tags panel
3. O Caddy do NAS gera painel.$domain com mTLS no próximo caddy-sync:
   systemctl --user start caddy-sync.service
4. No celular, faça o enrollment; no desktop, aprove com:
   python3 $admin approve <nonce> --csr celular.csr --config $config
5. Confira: getent hosts painel.$domain deve devolver o IP da tailnet do NAS.

O pacote tem chave privada: ele fica em instance/ (privado) e não vai para o git.
EOF
