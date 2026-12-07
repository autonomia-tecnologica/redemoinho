#!/usr/bin/env bash
# Prepara o que o deploy da API do painel precisa, sem tocar na VPS.
#
# Gera/renova o certificado do servidor (SAN painel.<dominio>, serverAuth) e o certificado de admin
# (CN painel-admin) com a CA de ~/.config/painel, monta o upstream.env (modelo, sem token) e deixa um
# pacote pronto em instance/painel/deploy/ para a pessoa copiar e instalar com root.
#
# Uso: ansible/files/vps/host/panel/prepare-deploy.sh [dominio]
#
# A passphrase da CA é pedida pelo openssl/panel_enroll.py; nada é impresso nem gravado em claro.
set -euo pipefail

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repo=$(cd -- "$here/../../.." && pwd)
config=${REDEMOINHO_PANEL_CONFIG:-$repo/instance/apps/panel/config.json}
ca_dir=${PANEL_CA_DIR:-$HOME/.config/painel}
stage=${PANEL_STAGE_DIR:-$repo/instance/painel/deploy}

die() { echo "prepare-deploy: $*" >&2; exit 1; }

command -v openssl >/dev/null 2>&1 || die "openssl não encontrado"
[ -f "$ca_dir/ca.pem" ] || die "CA ausente em $ca_dir; rode tools/panel-enroll/panel_enroll.py init"
[ -f "$ca_dir/ca.key" ] || die "chave da CA ausente em $ca_dir/ca.key"
[ -f "$config" ] || die "config do app ausente em $config"

domain=${1:-}
if [ -z "$domain" ]; then
  [ -f "$config" ] || die "informe o domínio"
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

if [ ! -f "$ca_dir/server.pem" ] || [ ! -f "$ca_dir/server.key" ]; then
  echo "gerando chave e CSR do servidor ($host)" >&2
  umask 077
  openssl ecparam -name prime256v1 -genkey -noout -out "$ca_dir/server.key"
  openssl req -new -key "$ca_dir/server.key" -subj "/CN=$host" -out "$ca_dir/server.csr"
  ext=$(mktemp)
  trap 'rm -f "$ext"' EXIT
  printf 'subjectAltName=DNS:%s\nbasicConstraints=CA:FALSE\nkeyUsage=digitalSignature\nextendedKeyUsage=serverAuth\n' "$host" > "$ext"
  # openssl pede a passphrase da CA no terminal.
  openssl x509 -req -in "$ca_dir/server.csr" -CA "$ca_dir/ca.pem" -CAkey "$ca_dir/ca.key" \
    -CAcreateserial -days 365 -sha256 -extfile "$ext" -out "$ca_dir/server.pem"
  rm -f "$ext"
  trap - EXIT
else
  echo "certificado do servidor já existe: $ca_dir/server.pem" >&2
fi

if [ ! -f "$ca_dir/admin.pem" ] || [ ! -f "$ca_dir/admin.key" ]; then
  echo "gerando chave e CSR do admin (CN painel-admin)" >&2
  umask 077
  openssl ecparam -name prime256v1 -genkey -noout -out "$ca_dir/admin.key"
  openssl req -new -key "$ca_dir/admin.key" -subj "/CN=painel-admin" -out "$ca_dir/admin.csr"
  python3 "$repo/tools/panel-enroll/panel_enroll.py" sign "$ca_dir/admin.csr" \
    --admin --out "$ca_dir/admin.pem"
else
  echo "certificado de admin já existe: $ca_dir/admin.pem" >&2
fi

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
PAINEL_BESZEL_URL=https://metrics.$domain
PAINEL_BESZEL_TOKEN=
PAINEL_NTFY_URL=
PAINEL_NTFY_TOKEN=
EOF
  chmod 0440 "$stage/upstream.env"
fi

cat <<EOF

Pacote pronto em $stage:
  ca.pem revoked.txt server.pem server.key upstream.env

1. Preencha PAINEL_BESZEL_TOKEN e o caminho do ntfy em $stage/upstream.env.
2. Copie o pacote e o host/panel para a VPS (o deploy normal já copia host/panel):
   scp $stage/* vps:/tmp/painel-deploy/
3. Na VPS, instale e suba (root):
   sudo install -d -m 0750 -o root -g 10002 /etc/infra/secrets/painel
   sudo install -m 0444 -o root -g 10002 /tmp/painel-deploy/{ca.pem,revoked.txt,server.pem} /etc/infra/secrets/painel/
   sudo install -m 0440 -o root -g 10002 /tmp/painel-deploy/server.key /etc/infra/secrets/painel/
   sudo install -m 0440 -o root -g 10002 /tmp/painel-deploy/upstream.env /etc/infra/secrets/painel/
   sudo install -d -m 0750 -o 10002 -g 10002 /srv/vpn/painel
   docker compose -f /srv/infra/host/panel/compose.yaml up -d --build
   docker logs --tail 20 painel
4. Confira o DNS: painel.$domain precisa apontar para o IP da tailnet da VPS, não para o NAS.
   getent hosts painel.$domain && nc -vz painel.$domain 8710
5. No celular, abra o painel e faça o enrollment; o admin aprova com:
   curl --cacert ~/.config/painel/ca.pem --cert ~/.config/painel/admin.pem --key ~/.config/painel/admin.key \\
     -X POST -H 'Content-Type: application/json' \\
     -d '{"certificate":"<PEM emitido>"}' \\
     https://painel.$domain:8710/api/enroll/<nonce>/approve

O pacote tem chave privada: apague /tmp/painel-deploy depois do deploy.
EOF
