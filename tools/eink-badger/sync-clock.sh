#!/usr/bin/env bash
# Resincroniza o relógio do e-ink (sem bateria no RTC, zera pra 2021-01-01 sempre que perde energia total).
set -euo pipefail

PORT="${1:-/dev/ttyACM0}"
read -r YEAR MONTH DAY HOUR MIN SEC ISO_WEEKDAY < <(date "+%Y %m %d %H %M %S %u")
RP2_WEEKDAY=$((ISO_WEEKDAY - 1))  # RP2 machine.RTC usa 0=segunda

mpremote connect "$PORT" exec "
import machine
machine.RTC().datetime(($YEAR, $MONTH, $DAY, $RP2_WEEKDAY, $HOUR, $MIN, $SEC, 0))
with open('/clock.txt', 'w') as f:
    f.write(' '.join(str(v) for v in machine.RTC().datetime()))
print('RTC ajustado:', machine.RTC().datetime())
"

mpremote connect "$PORT" reset

echo "Relógio sincronizado e main.py reiniciado."
