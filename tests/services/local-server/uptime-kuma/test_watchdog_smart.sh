#!/usr/bin/env bash
#
# Teste do SMART no vigia do Uptime Kuma: services/local-server/uptime-kuma/bin/watchdog.sh.
#
# Roda sem root, sem NAS e sem rede: lsblk, sudo, smartctl, docker e push são stubs numa pasta
# temporária. Cobre PASSED -> up, FAILED -> down, falha de sudo -> down com motivo, mais de um disco
# e dispositivo que não é disco físico (loop/partição) ignorado.
#
# Uso: bash tests/services/local-server/uptime-kuma/test_watchdog_smart.sh
set -u

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/../../../.." && pwd)"
vigia="$repo/services/local-server/uptime-kuma/bin/watchdog.sh"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/vigia-smart.XXXXXX")" || exit 1
trap 'rm -rf "$tmp"' EXIT

fail=0
say_fail() { echo "FALHOU: $*"; fail=1; }

mkdir -p "$tmp/bin"

cat > "$tmp/bin/lsblk" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "${DISKS:-}"
EOF

cat > "$tmp/bin/docker" <<'EOF'
#!/usr/bin/env bash
exit 0
EOF

cat > "$tmp/bin/sudo" <<'EOF'
#!/usr/bin/env bash
# Exige o -n (automação não pode pedir senha); simula "sudo pede senha" para o disco em FAIL_DISK.
[[ "${1:-}" == -n ]] || { echo "stub: faltou -n no sudo" >&2; exit 9; }
shift
if [[ -n "${FAIL_DISK:-}" && "${@: -1}" == *"$FAIL_DISK"* ]]; then
  echo "sudo: a password is required" >&2
  exit 1
fi
exec "$@"
EOF

cat > "$tmp/bin/smartctl" <<'EOF'
#!/usr/bin/env bash
case "${@: -1}" in
  */sda) echo "SMART overall-health self-assessment test result: PASSED"; exit 0 ;;
  */sdb) echo "SMART overall-health self-assessment test result: FAILED"; exit 0 ;;
  */sdc) echo "SMART overall-health self-assessment test result: PASSED"; exit 0 ;;
  *) echo "smartctl: disco desconhecido" >&2; exit 2 ;;
esac
EOF

cat > "$tmp/bin/push" <<'EOF'
#!/usr/bin/env bash
printf '%s|%s|%s\n' "$1" "$2" "$3" >> "${PUSH_LOG:?}"
EOF

chmod +x "$tmp/bin/"*

run() {
  : > "$tmp/push.log"
  DISKS="$1" FAIL_DISK="${2:-}" PUSH_LOG="$tmp/push.log" \
  PUSH="$tmp/bin/push" LSBLK="$tmp/bin/lsblk" SUDO="$tmp/bin/sudo" SMARTCTL="$tmp/bin/smartctl" \
  PATH="$tmp/bin:$PATH" bash "$vigia" >/dev/null 2>"$tmp/err"
}

# 1) Um disco PASSED; loop0 (não físico) não vira item.
run $'sda disk\nloop0 loop'
[[ $? -eq 0 ]] || say_fail "PASSED: rc diferente de 0"
grep -qx 'smart-sda|up|PASSED' "$tmp/push.log" || say_fail "PASSED: item smart-sda não subiu"
grep -q '^smart-loop0|' "$tmp/push.log" && say_fail "PASSED: loop0 não devia virar item"

# 2) Mais de um disco: sda PASSED e sdb FAILED; a partição sda1 não vira item.
run $'sda disk\nsda1 part\nsdb disk'
[[ $? -eq 0 ]] || say_fail "FAILED: rc diferente de 0"
grep -qx 'smart-sda|up|PASSED' "$tmp/push.log" || say_fail "FAILED: smart-sda não subiu"
grep -q '^smart-sdb|down|FAILED' "$tmp/push.log" || say_fail "FAILED: smart-sdb não caiu com FAILED"
grep -q '^smart-sda1|' "$tmp/push.log" && say_fail "FAILED: sda1 não devia virar item"

# 3) Falha de sudo: down com o motivo, sem abortar o outro disco.
run $'sda disk\nsdc disk' sdc
[[ $? -eq 0 ]] || say_fail "sudo: rc diferente de 0"
grep -qx 'smart-sda|up|PASSED' "$tmp/push.log" || say_fail "sudo: smart-sda não subiu"
grep -q '^smart-sdc|down|.*sudo.*password' "$tmp/push.log" || say_fail "sudo: smart-sdc não caiu com o motivo"

if [[ $fail -ne 0 ]]; then
  echo "--- saída do vigia (último caso):"
  cat "$tmp/err"
  exit 1
fi
echo "ok: SMART (PASSED, FAILED, sudo e mais de um disco)"
