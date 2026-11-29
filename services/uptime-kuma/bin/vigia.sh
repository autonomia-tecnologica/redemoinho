#!/usr/bin/env bash
#
# Vigia do NAS para o Uptime Kuma (): empurra o estado de dois itens que o Kuma não vê sozinho.
#
#   - containers: algum container do NAS está unhealthy (o Docker sabe; o Kuma não tem o socket)
#   - hd:         o HD de backup está montado (/mnt/Backup com Media/, como o nas-backup exige)
#
# Roda a cada 5 min pela unit uptime-kuma-vigia.service (usuário nas). Cada item vai num monitor Push do
# Kuma com token próprio (bin/push.sh). Sai com 1 se algum push falhou (a unit marca a falha).
set -u

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
rc=0

unhealthy="$(docker ps --filter health=unhealthy --format '{{.Names}}' 2>/dev/null | paste -sd ' ' -)"
if [ -z "$unhealthy" ]; then
  bash "$here/push.sh" containers up "containers OK" || rc=1
else
  bash "$here/push.sh" containers down "unhealthy: $unhealthy" || rc=1
fi

if mountpoint -q /mnt/Backup && [ -d /mnt/Backup/Media ]; then
  bash "$here/push.sh" hd up "HD de backup montado" || rc=1
else
  bash "$here/push.sh" hd down "HD de backup NÃO montado (/mnt/Backup)" || rc=1
fi

exit "$rc"
