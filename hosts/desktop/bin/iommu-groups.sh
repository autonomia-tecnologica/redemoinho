#!/usr/bin/env bash
# Lista os grupos IOMMU e os dispositivos de cada um, para o diagnóstico do passthrough
# da VL805 ( do BACKLOG). Roda sem root e avisa quando a VL805 não está sozinha.
#
# Uso: iommu-groups.sh [SYSFS]   (padrão SYSFS=/sys)
# Lê SYSFS/kernel/iommu_groups; um sysfs falso serve ao teste, sem tocar o kernel.
# A ID PCI procurada pode ser trocada por VL805_ID=fornecedor:dispositivo.
set -euo pipefail

sysfs="${1:-/sys}"
vl805_id="${VL805_ID:-1106:3483}"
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

vl805_group=""
vl805_count=0

for g in "${sorted[@]}"; do
  echo "IOMMU Group ${g##*/}:"
  devices=("$g"/devices/*)
  for d in "${devices[@]}"; do
    bdf="${d##*/}"
    line="$(lspci -nns "$bdf" 2>/dev/null || echo "$bdf [sem lspci]")"
    printf '\t%s\n' "$line"
    if [[ "$line" == *"[$vl805_id]"* ]]; then
      vl805_group="${g##*/}"
      vl805_count="${#devices[@]}"
    fi
  done
done

if [[ -z "$vl805_group" ]]; then
  echo "AVISO: VL805 ($vl805_id) não encontrada nos grupos IOMMU" >&2
  exit 0
fi

if ((vl805_count == 1)); then
  echo "VL805 ($vl805_id) isolada no grupo $vl805_group"
else
  echo "AVISO: VL805 ($vl805_id) no grupo $vl805_group com $vl805_count dispositivos," \
    "sem isolamento; o passthrough exige um grupo só dela" >&2
  exit 1
fi
