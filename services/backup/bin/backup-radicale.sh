#!/usr/bin/env bash
#
# Tar full diário do Radicale (dados em /home/fulano/Apps/radicale, texto puro, ~5 MB) para o HD de
# backup: /mnt/Backup/Radicale/radicale-AAAA-MM-DD.tar.gz. Retém os 30 mais novos no HD.
# O B2 pega o arquivo depois, no backup-b2.sh (mesma unit).
#
# Se o tar de hoje já existe, não refaz (uma segunda execução no dia não gera arquivo novo nem reenvia).
# Sem o HD montado, falha sem gravar nada (a unit aparece em systemctl --failed).
#
# Uso (como root, pela unit nas-backup.service):  backup-radicale.sh
set -euo pipefail

DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
HD=/mnt/Backup
OUT="$HD/Radicale"
KEEP=30

mountpoint -q "$HD" && [[ -d "$HD/Media" ]] || { echo "ERRO: HD de backup não montado em $HD (sem Media/); nada foi gravado." >&2; exit 1; }

install -d -m 0755 -o 946 -g 944 "$OUT"
name="radicale-$(date +%Y-%m-%d).tar.gz"

if [[ -s "$OUT/$name" ]]; then
  echo "já existe $OUT/$name; não refaço."
else
  echo "==> tar do Radicale -> $OUT/$name"
  docker compose -f "$DIR/compose.yaml" run -T --rm --no-deps radicale-tar -czf "/out/$name.partial" -C /data .
  mv -f -- "$OUT/$name.partial" "$OUT/$name"
  echo "    $(stat -c %s "$OUT/$name") bytes"
fi

echo "==> retenção no HD: mantém os $KEEP mais novos"
ls -1t -- "$OUT"/radicale-*.tar.gz | tail -n +"$((KEEP + 1))" | while IFS= read -r old; do
  echo "    apagando do HD: $(basename -- "$old")"
  rm -f -- "$old"
done
