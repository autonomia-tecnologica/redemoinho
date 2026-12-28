#!/usr/bin/env bash
#
# Backup diário do Authelia do NAS (arch-328) para o HD de backup:
#   /mnt/Backup/Authelia/authelia-AAAA-MM-DD.tar.gz. Retém os 30 mais novos no HD. O B2 pega o arquivo
#   depois (backup-b2.sh, cifrado pelo remote crypt).
#
# Entram: db.sqlite3 (dump pela API de backup do sqlite, consistente com o container rodando, conferido com
# PRAGMA integrity_check), notifications.txt e users.yml de $APPS_ROOT/authelia, e os segredos sem os quais o
# banco não serve: authelia_storage_key (cifra o banco; sem ela o TOTP e o consentimento OIDC se perdem),
# authelia_oidc_hmac_secret e authelia_oidc_jwk.pem (tokens do OIDC), de $AUTHELIA_SECRETS.
# Fora: o Redis da sessão ($APPS_ROOT/authelia-redis; sessão é descartável, cada pessoa loga de novo), a
# sessão e o reset (o deploy regera) e os segredos de cliente OIDC (nascem no NAS; perdidos, o deploy regera
# e reinicia quem os usa). O digest do Headscale vem da VPS a cada deploy.
#
# Se o tar de hoje já existe, não refaz. Sem o HD montado, sem o banco ou com o dump corrompido, falha sem
# gravar. Os arquivos são do root, 0600, dentro de pasta 0700.
#
# Restaurar: parar o stack authelia, pôr db.sqlite3, notifications.txt e users.yml em $APPS_ROOT/authelia e os
# três segredos em $AUTHELIA_SECRETS (dono 954, 0400), e rodar `redemoinho deploy nas` (docs/services/backup.md).
#
# Uso (como root, pela unit nas-backup.service):  backup-authelia.sh
set -euo pipefail

DATA="${APPS_ROOT:?defina APPS_ROOT em /etc/redemoinho/backup.env}/authelia"
SECRETS="${AUTHELIA_SECRETS:?defina AUTHELIA_SECRETS em /etc/redemoinho/backup.env}"
HD="${BACKUP_HD:-/mnt/Backup}"
OUT="$HD/Authelia"
KEEP=30

# Antes da migração (arch-328) o SSO ainda mora na VPS e entra no backup-vps.sh: aqui não há o que copiar.
[[ -d "$DATA" ]] || { echo "Authelia ainda não está no NAS ($DATA ausente); nada a fazer."; exit 0; }
mountpoint -q "$HD" && [[ -d "$HD/Media" ]] || { echo "ERRO: HD de backup não montado em $HD (sem Media/); nada foi gravado." >&2; exit 1; }
[[ -f "$DATA/db.sqlite3" ]] || { echo "ERRO: banco ausente em $DATA/db.sqlite3; nada foi gravado." >&2; exit 1; }
for key in authelia_storage_key authelia_oidc_hmac_secret authelia_oidc_jwk.pem; do
  [[ -s "$SECRETS/$key" ]] || { echo "ERRO: segredo ausente em $SECRETS/$key; nada foi gravado." >&2; exit 1; }
done

install -d -m 0700 -o root -g root "$OUT"
name="authelia-$(date +%Y-%m-%d).tar.gz"

if [[ -s "$OUT/$name" ]]; then
  echo "já existe $OUT/$name; não refaço."
else
  stage="$(mktemp -d)"
  trap 'rm -rf -- "$stage"' EXIT
  install -d -m 0700 "$stage/data" "$stage/secrets"

  echo "==> dump do banco (API de backup do sqlite) -> $stage/data/db.sqlite3"
  python3 -I - "$DATA/db.sqlite3" "$stage/data/db.sqlite3" <<'PY'
import sqlite3, sys
src = sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True)
try:
    dst = sqlite3.connect(sys.argv[2])
    try:
        src.backup(dst)
        result = dst.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        dst.close()
finally:
    src.close()
if result != "ok":
    sys.exit(f"ERRO: integrity_check do dump não deu ok: {result}")
print("    integrity_check: ok")
PY

  for item in notifications.txt users.yml; do
    if [[ -e "$DATA/$item" ]]; then cp -p -- "$DATA/$item" "$stage/data/$item"; fi
  done
  for key in authelia_storage_key authelia_oidc_hmac_secret authelia_oidc_jwk.pem; do
    cp -p -- "$SECRETS/$key" "$stage/secrets/$key"
  done
  (cd "$stage" && find data secrets -type f -print0 | sort -z | xargs -0 sha256sum > MANIFEST.sha256)

  echo "==> tar do Authelia -> $OUT/$name"
  (umask 077; tar -czf "$OUT/$name.partial" -C "$stage" data secrets MANIFEST.sha256)
  chmod 0600 "$OUT/$name.partial"
  mv -f -- "$OUT/$name.partial" "$OUT/$name"
  echo "    $(stat -c %s "$OUT/$name") bytes"
fi

echo "==> retenção no HD: mantém os $KEEP mais novos"
ls -1t -- "$OUT"/authelia-*.tar.gz | tail -n +"$((KEEP + 1))" | while IFS= read -r old; do
  echo "    apagando do HD: $(basename -- "$old")"
  rm -f -- "$old"
done
