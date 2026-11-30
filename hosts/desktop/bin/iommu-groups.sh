#!/usr/bin/env bash
# Lista os grupos IOMMU e os dispositivos de cada um, para o diagnóstico do passthrough
# da VL805 ( do BACKLOG). Roda sem root.
#
# Uso: iommu-groups.sh [SYSFS]   (padrão SYSFS=/sys)
# Lê SYSFS/kernel/iommu_groups; um sysfs falso serve ao teste, sem tocar o kernel.
set -euo pipefail

sysfs="${1:-/sys}"
groups="$sysfs/kernel/iommu_groups"

if [[ ! -d "$groups" ]]; then
  echo "sem grupos IOMMU em $groups (IOMMU desligado?)" >&2
  exit 1
fi

shopt -s nullglob
group_dirs=("$groups"/*)
if ((${#group_dirs[@]} == 0)); then
  echo "sem grupos IOMMU em $groups (IOMMU desligado?)" >&2
  exit 1
fi
mapfile -t sorted < <(printf '%s\n' "${group_dirs[@]}" | sort -V)

for g in "${sorted[@]}"; do
  echo "IOMMU Group ${g##*/}:"
  devices=("$g"/devices/*)
  for d in "${devices[@]}"; do
    printf '\t%s\n' "$(lspci -nns "${d##*/}")"
  done
done
