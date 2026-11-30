#!/usr/bin/env bash
#
# Vigia do NAS para o Uptime Kuma ( e 145): empurra o estado dos itens que o Kuma não vê sozinho.
#
#   - containers: algum container do NAS está unhealthy (o Docker sabe; o Kuma não tem o socket)
#   - hd:         o HD de backup está montado (/mnt/Backup com Media/, como o nas-backup exige)
#   - smart-<disco>: SMART de cada disco físico (sudo -n smartctl -H /dev/<disco>; )
#
# Roda a cada 5 min pela unit uptime-kuma-vigia.service (usuário nas). Cada item vai num monitor Push do
# Kuma com token próprio (bin/push.sh). O SMART usa a regra estreita de /etc/sudoers.d/nas: só
# `smartctl -H /dev/sdX` (e NVMe) roda sem senha; falta de sudo/smartctl vira item down, sem parar os
# outros. Sai com 1 se algum push falhou (a unit marca a falha).
#
# Variáveis (opcionais; os testes apontam para stubs): PUSH (bin/push.sh), LSBLK, SUDO e SMARTCTL.
set -u

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
rc=0

: "${PUSH:=$here/push.sh}"
: "${LSBLK:=lsblk}"
: "${SUDO:=sudo}"
: "${SMARTCTL:=/usr/sbin/smartctl}"

push() { bash "$PUSH" "$@" || rc=1; }

# Uma linha, curta, sem salto de linha: o motivo vai na URL do push.
reason() { printf '%s' "$1" | tr '\n' ' ' | cut -c1-120; }

unhealthy="$(docker ps --filter health=unhealthy --format '{{.Names}}' 2>/dev/null | paste -sd ' ' -)"
if [ -z "$unhealthy" ]; then
  push containers up "containers OK"
else
  push containers down "unhealthy: $unhealthy"
fi

if mountpoint -q /mnt/Backup && [ -d /mnt/Backup/Media ]; then
  push hd up "HD de backup montado"
else
  push hd down "HD de backup NÃO montado (/mnt/Backup)"
fi

# SMART: um item por disco físico. `lsblk -d` exclui partições; o filtro deixa só sd* e nvme* (fora loop,
# sr, zram). Nome do monitor/token: smart-<disco> (ex.: smart-sda).
if disks="$("$LSBLK" -dn -o NAME,TYPE 2>/dev/null)"; then
  while read -r name type; do
    [ "$type" = disk ] || continue
    case "$name" in
      sd*|nvme*n*) ;;
      *) continue ;;
    esac
    st=0
    out="$("$SUDO" -n "$SMARTCTL" -H "/dev/$name" 2>&1)" || st=$?
    why="$(reason "$out")"
    if [ "$st" -eq 0 ] && printf '%s' "$out" | grep -q 'PASSED'; then
      push "smart-$name" up "PASSED"
    elif printf '%s' "$out" | grep -q 'FAILED'; then
      push "smart-$name" down "FAILED${why:+: $why}"
    elif [ "$st" -ne 0 ]; then
      push "smart-$name" down "erro (rc $st): ${why:-sem saída}"
    else
      push "smart-$name" down "sem PASSED/FAILED: ${why:-sem saída}"
    fi
  done <<< "$disks"
else
  echo "vigia: lsblk falhou; SMART não verificado" >&2
  rc=1
fi

exit "$rc"
