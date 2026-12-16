#!/usr/bin/env bash
#
# Backup diário do Vaultwarden ($APPS_ROOT/vaultwarden) para o HD de backup:
#   /mnt/Backup/Vaultwarden/vaultwarden-AAAA-MM-DD.tar.gz, com o banco como dump consistente e o resto
#   dos dados como estão. Retém os 30 mais novos no HD. O B2 pega o arquivo depois, no backup-b2.sh.
#
# O banco (db.sqlite3) não é copiado cru: sai pela API de backup do sqlite (snapshot consistente mesmo
# com o container rodando, WAL incluído) e o dump passa por PRAGMA integrity_check antes de entrar no tar.
# Entram: db.sqlite3 (dump), attachments/, sends/, rsa_key*.pem e config.json, quando existem.
# Fora: icon_cache/ (regenerável).
#
# Se o tar de hoje já existe, não refaz. Sem o HD montado, ou com o dump corrompido, falha sem gravar.
# Os arquivos são do root, 0600, dentro de pasta 0700: contêm o cofre cifrado e as chaves do servidor.
#
# Uso (como root, pela unit nas-backup.service):  backup-vaultwarden.sh
set -euo pipefail

DATA="${APPS_ROOT:?defina APPS_ROOT em /etc/redemoinho/backup.env}/vaultwarden"
HD=/mnt/Backup
OUT="$HD/Vaultwarden"
KEEP=30

mountpoint -q "$HD" && [[ -d "$HD/Media" ]] || { echo "ERRO: HD de backup não montado em $HD (sem Media/); nada foi gravado." >&2; exit 1; }
[[ -f "$DATA/db.sqlite3" ]] || { echo "ERRO: banco ausente em $DATA/db.sqlite3; nada foi gravado." >&2; exit 1; }

install -d -m 0700 -o root -g root "$OUT"
name="vaultwarden-$(date +%Y-%m-%d).tar.gz"

if [[ -s "$OUT/$name" ]]; then
  echo "já existe $OUT/$name; não refaço."
else
  stage="$(mktemp -d)"
  trap 'rm -rf -- "$stage"' EXIT

  echo "==> dump do banco (API de backup do sqlite) -> $stage/db.sqlite3"
  python3 -I - "$DATA/db.sqlite3" "$stage/db.sqlite3" <<'PY'
import sqlite3, sys
src = sqlite3.connect(sys.argv[1])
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

  extras=()
  for item in attachments sends config.json rsa_key.pem rsa_key.der rsa_key.pub.pem; do
    if [[ -e "$DATA/$item" ]]; then extras+=("$item"); fi
  done

  echo "==> tar do Vaultwarden -> $OUT/$name"
  tar -czf "$OUT/$name.partial" -C "$stage" db.sqlite3 -C "$DATA" "${extras[@]}"
  chmod 0600 "$OUT/$name.partial"
  mv -f -- "$OUT/$name.partial" "$OUT/$name"
  echo "    $(stat -c %s "$OUT/$name") bytes"
fi

echo "==> retenção no HD: mantém os $KEEP mais novos"
ls -1t -- "$OUT"/vaultwarden-*.tar.gz | tail -n +"$((KEEP + 1))" | while IFS= read -r old; do
  echo "    apagando do HD: $(basename -- "$old")"
  rm -f -- "$old"
done
