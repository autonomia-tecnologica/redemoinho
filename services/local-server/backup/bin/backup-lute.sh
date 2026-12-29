#!/usr/bin/env bash
#
# Tar full diário do Lute (dados em $APPS_ROOT/lute, SQLite + config do app) para o HD de
# backup: /mnt/Backup/Lute/lute-AAAA-MM-DD.tar.gz. Retém os 30 mais novos no HD.
# O B2 pega o arquivo depois, no backup-b2.sh (mesma unit).
#
# Se o tar de hoje já existe, não refaz (uma segunda execução no dia não gera arquivo novo nem reenvia).
# Sem o HD montado, falha sem gravar nada (a unit aparece em systemctl --failed).
#
# Uso (como root, pela unit nas-backup.service):  backup-lute.sh
set -euo pipefail

DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
HD=/mnt/Backup
OUT="$HD/Lute"
KEEP=30
APPS="${APPS_ROOT:?defina APPS_ROOT em /etc/redemoinho/backup.env}"

mountpoint -q "$HD" && [[ -d "$HD/Media" ]] || { echo "ERRO: HD de backup não montado em $HD (sem Media/); nada foi gravado." >&2; exit 1; }

# Lute nunca ligado nesta instância: nada a copiar, e a unit segue para o próximo backup.
[[ -d "$APPS/lute" ]] || { echo "sem $APPS/lute; nada a fazer."; exit 0; }

install -d -m 0755 -o 953 -g 944 "$OUT"
name="lute-$(date +%Y-%m-%d).tar.gz"

if [[ -s "$OUT/$name" ]]; then
  echo "já existe $OUT/$name; não refaço."
else
  echo "==> tar do Lute -> $OUT/$name"
  # O arquivo é gravado pelo host: o root do container, sem DAC_OVERRIDE, não escreve em pasta de outro dono.
  docker run --rm --network none \
    -v "$APPS/lute:/data:ro" \
    --user 0:0 --cap-drop ALL --cap-add DAC_READ_SEARCH \
    --security-opt no-new-privileges:true \
    --entrypoint tar infra/lute:3.10.3 -czf - -C /data . > "$OUT/$name.partial"
  mv -f -- "$OUT/$name.partial" "$OUT/$name"
  echo "    $(stat -c %s "$OUT/$name") bytes"
fi

echo "==> retenção no HD: mantém os $KEEP mais novos"
ls -1t -- "$OUT"/lute-*.tar.gz | tail -n +"$((KEEP + 1))" | while IFS= read -r old; do
  echo "    apagando do HD: $(basename -- "$old")"
  rm -f -- "$old"
done
