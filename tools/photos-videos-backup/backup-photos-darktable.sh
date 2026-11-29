#!/bin/bash
set -uo pipefail

SRC="${1:-/run/media/desktop/Dados/Images/2026/raw_curados}"
DST="${2:-/mnt/Backup/Media/Fotos}"
LOG="${3:-/tmp/jxl_export.log}"

: > "$LOG"
mkdir -p "$DST"

total=$(ls "$SRC"/*.nef.xmp "$SRC"/*.dng.xmp 2>/dev/null | wc -l)
count=0

temp_pacote() {
    sensors 2>/dev/null | awk '/^Package id 0:/ { gsub(/[^0-9.]/, "", $4); print $4; exit }'
}

# Nome igual ao do organize.py (pipeline do Takeout): ISO em "UTC" sem
# conversão de fuso quando a data vem do EXIF — só reformata
# "YYYY:MM:DD HH:MM:SS" -> "YYYY-MM-DDTHH-MM-SSZ". O sufixo "_N" (se o nome
# de origem já carregar um, pra fotos no mesmo segundo) é preservado, em vez
# de decidido por colisão em tempo de escrita — fica determinístico e
# retomável entre execuções.
iso_name() {
    echo "$1" | sed -E 's/^([0-9]{4}):([0-9]{2}):([0-9]{2}) ([0-9]{2}):([0-9]{2}):([0-9]{2})$/\1-\2-\3T\4-\5-\6Z/'
}

for xmp in "$SRC"/*.nef.xmp "$SRC"/*.dng.xmp; do
    [ -e "$xmp" ] || continue
    case "$xmp" in
        *.nef.xmp) base="$(basename "$xmp" .nef.xmp)"; raw="$SRC/$base.nef" ;;
        *.dng.xmp) base="$(basename "$xmp" .dng.xmp)"; raw="$SRC/$base.dng" ;;
    esac
    count=$((count + 1))

    # Lê do .xmp, não do RAW: é o .xmp que carrega a correção de data (ex.:
    # o deslocamento de relógio da câmera), o RAW original fica intocado.
    exifdate=$(grep -o 'exif:DateTimeOriginal="[^"]*"' "$xmp" | head -1 | sed -E 's/exif:DateTimeOriginal="([0-9]{4}:[0-9]{2}:[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2})(\.[0-9]+)?"/\1/')
    if [ -z "$exifdate" ]; then
        echo "[$count/$total] ERRO (sem exif no xmp) $base" >> "$LOG"
        continue
    fi

    suffix=""
    if [[ "$base" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}(_[0-9]+)$ ]]; then
        suffix="${BASH_REMATCH[1]}"
    fi
    isoname="$(iso_name "$exifdate")${suffix}.jxl"
    out="$DST/$isoname"

    if [ -f "$out" ]; then
        echo "[$count/$total] SKIP (já existe) $base -> $isoname" >> "$LOG"
        continue
    fi

    t=$(temp_pacote)
    if [ -n "$t" ] && awk -v t="$t" 'BEGIN{exit !(t+0 >= 90)}'; then
        echo "[$count/$total] PAUSA térmica ($t°C) antes de $base" >> "$LOG"
        sleep 30
    fi

    taskset -c 0,1 nice -n 15 darktable-cli "$raw" "$xmp" "$out" \
        --core --disable-opencl >> "$LOG" 2>&1

    if [ ! -s "$out" ]; then
        echo "[$count/$total] ERRO (sem saída) $base" >> "$LOG"
        continue
    fi

    touchdate=$(echo "$exifdate" | sed -E 's/^([0-9]{4}):([0-9]{2}):([0-9]{2}) /\1-\2-\3 /')
    touch -d "$touchdate" "$out" 2>>"$LOG"

    echo "[$count/$total] OK $base -> $isoname" >> "$LOG"

    if (( count % 15 == 0 )); then
        sleep 8
    fi
done

echo "EXPORT_DONE total=$total" >> "$LOG"
