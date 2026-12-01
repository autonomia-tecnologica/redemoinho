#!/usr/bin/env bash
# Instala e abre os APKs da suíte Redemoinho no Waydroid, sem root.
#
# O pacote de cada APK vem do próprio arquivo (`aapt2 dump badging`); quando o aapt2 não está
# disponível, cai no mapa de reserva `packages.json`, ao lado deste script.
#
# Uso: waydroid-apk.sh <comando> [argumentos]
#   status
#   install --all | --apk CAMINHO...
#   list
#   launch <pacote|slug>
#   test
#
# Variáveis:
#   WAYDROID          binário do Waydroid (padrão: waydroid)
#   APK_DIR           pasta dos APKs (padrão: dist/ na raiz do repo)
#   AAPT2             binário do aapt2 (padrão: aapt2)
#   PACKAGES_FILE     mapa slug -> pacote (padrão: packages.json ao lado do script)
#   WAYDROID_TIMEOUT  segundos esperando a sessão ficar RUNNING (padrão: 120)
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")" && pwd)
WAYDROID=${WAYDROID:-waydroid}
APK_DIR=${APK_DIR:-$SCRIPT_DIR/../../dist}
AAPT2=${AAPT2:-aapt2}
PACKAGES_FILE=${PACKAGES_FILE:-$SCRIPT_DIR/packages.json}
WAYDROID_TIMEOUT=${WAYDROID_TIMEOUT:-120}
CACHE_DIR=${XDG_CACHE_HOME:-$HOME/.cache}/waydroid-apk
SESSION_LOG=$CACHE_DIR/session.log

usage() {
  cat <<'EOF'
Uso: waydroid-apk.sh <comando> [argumentos]

Comandos:
  status                         Mostra o estado da sessão do Waydroid.
  install --all                  Instala os quatro APKs da suíte (apps, alertas, lauda, visualizer).
  install --apk CAMINHO...       Instala os APKs indicados.
  list                           Lista os apps instalados no Waydroid.
  launch <pacote|slug>           Abre um app pelo pacote ou pelo slug (apps, alertas, lauda, visualizer).
  test                           Instala e abre os quatro APKs da suíte.

Variáveis:
  WAYDROID          binário do Waydroid (padrão: waydroid)
  APK_DIR           pasta dos APKs (padrão: dist/ na raiz do repo)
  AAPT2             binário do aapt2 (padrão: aapt2)
  PACKAGES_FILE     mapa slug -> pacote (padrão: packages.json ao lado do script)
  WAYDROID_TIMEOUT  segundos esperando a sessão ficar RUNNING (padrão: 120)

Exemplos:
  ./waydroid-apk.sh test
  ./waydroid-apk.sh install --apk dist/lauda.apk
  ./waydroid-apk.sh launch lauda
EOF
}

die() {
  echo "erro: $*" >&2
  exit 1
}

require_waydroid() {
  command -v "$WAYDROID" >/dev/null 2>&1 \
    || die "waydroid não encontrado no PATH (aponte WAYDROID=... ou instale o Waydroid)"
}

# --- mapa slug -> pacote / arquivo --------------------------------------------------------------

load_slugs() {
  python3 - "$PACKAGES_FILE" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    data = json.load(handle)
for slug in data:
    print(slug)
PY
}

package_for_slug() {
  python3 - "$PACKAGES_FILE" "$1" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    data = json.load(handle)
value = data.get(sys.argv[2])
if isinstance(value, dict):
    value = value.get("package")
if isinstance(value, str) and value:
    print(value)
else:
    sys.exit(1)
PY
}

apk_for_slug() {
  python3 - "$PACKAGES_FILE" "$1" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    data = json.load(handle)
value = data.get(sys.argv[2])
if isinstance(value, dict):
    print(value.get("apk", sys.argv[2] + ".apk"))
else:
    print(sys.argv[2] + ".apk")
PY
}

# Lê o pacote real do APK; sem aapt2 (ou sem a linha `package:`) usa o mapa de reserva.
package_for_apk() {
  local apk=$1 slug badging pkg
  slug=$(basename -- "$apk" .apk)
  if command -v "$AAPT2" >/dev/null 2>&1; then
    badging=$("$AAPT2" dump badging "$apk" 2>/dev/null || true)
    pkg=$(printf '%s\n' "$badging" | sed -n "s/^package: name='\([^']*\)'.*/\1/p" | sed -n '1p')
    if [ -n "$pkg" ]; then
      printf '%s\n' "$pkg"
      return 0
    fi
  fi
  pkg=$(package_for_slug "$slug" 2>/dev/null || true)
  [ -n "$pkg" ] || return 1
  printf '%s\n' "$pkg"
}

# --- sessão ------------------------------------------------------------------------------------

is_running() {
  local out
  out=$("$WAYDROID" status 2>/dev/null || true)
  [[ $out =~ Session:[[:space:]]*RUNNING ]]
}

# Só inicia a sessão quando ela está parada. Nunca encerra uma sessão que já existia.
ensure_session() {
  if is_running; then
    return 0
  fi
  [[ $WAYDROID_TIMEOUT =~ ^[0-9]+$ ]] || die "WAYDROID_TIMEOUT inválido: $WAYDROID_TIMEOUT"
  echo "sessão do Waydroid parada; iniciando..." >&2
  mkdir -p "$CACHE_DIR"
  nohup "$WAYDROID" session start >"$SESSION_LOG" 2>&1 &
  local pid=$! deadline=$((SECONDS + WAYDROID_TIMEOUT))
  while ((SECONDS < deadline)); do
    if is_running; then
      echo "sessão do Waydroid RUNNING." >&2
      return 0
    fi
    if ! kill -0 "$pid" 2>/dev/null; then
      # Pode ter virado daemon e saído: confere uma última vez antes de desistir.
      if is_running; then
        return 0
      fi
      echo "a sessão do Waydroid não subiu (log: $SESSION_LOG)." >&2
      tail -n 5 "$SESSION_LOG" >&2 || true
      return 1
    fi
    sleep 1
  done
  echo "timeout de ${WAYDROID_TIMEOUT}s esperando a sessão do Waydroid." >&2
  echo "confira o log: $SESSION_LOG" >&2
  return 1
}

# --- comandos ----------------------------------------------------------------------------------

install_one() {
  local apk=$1 pkg
  [ -f "$apk" ] || die "APK não encontrado: $apk"
  if pkg=$(package_for_apk "$apk"); then
    echo "instalando $(basename -- "$apk") ($pkg)"
  else
    echo "instalando $(basename -- "$apk") (pacote não identificado)" >&2
  fi
  "$WAYDROID" app install "$apk"
}

cmd_install() {
  local all=0 apks=() slug
  while (($#)); do
    case $1 in
      --all)
        all=1
        shift
        ;;
      --apk)
        shift
        (($#)) || die "install --apk precisa de pelo menos um caminho"
        while (($#)) && [[ $1 != --* ]]; do
          apks+=("$1")
          shift
        done
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        die "argumento desconhecido em install: $1"
        ;;
    esac
  done

  if ((all)); then
    ((${#apks[@]} == 0)) || die "--all e --apk são exclusivos"
    while IFS= read -r slug; do
      [ -n "$slug" ] || continue
      apks+=("$APK_DIR/$(apk_for_slug "$slug")")
    done < <(load_slugs)
  fi

  ((${#apks[@]} > 0)) || die "uso: waydroid-apk.sh install --all | --apk CAMINHO..."
  ensure_session
  local apk
  for apk in "${apks[@]}"; do
    install_one "$apk"
  done
}

cmd_launch() {
  (($# == 1)) || die "uso: waydroid-apk.sh launch <pacote|slug>"
  local target=$1 pkg
  if [[ $target == *.* ]]; then
    pkg=$target
  elif pkg=$(package_for_slug "$target" 2>/dev/null) && [ -n "$pkg" ]; then
    :
  elif [ -f "$APK_DIR/$target.apk" ] && pkg=$(package_for_apk "$APK_DIR/$target.apk"); then
    :
  else
    die "pacote/slug desconhecido: $target"
  fi
  ensure_session
  "$WAYDROID" app launch "$pkg"
}

cmd_test() {
  ensure_session
  local slug apk pkg
  while IFS= read -r slug; do
    [ -n "$slug" ] || continue
    apk="$APK_DIR/$(apk_for_slug "$slug")"
    install_one "$apk"
    pkg=$(package_for_apk "$apk") || die "não descobri o pacote de $apk"
    echo "abrindo $slug ($pkg)"
    "$WAYDROID" app launch "$pkg"
  done < <(load_slugs)
  echo "pronto: suíte instalada e aberta no Waydroid."
}

main() {
  (($#)) || { usage >&2; exit 2; }
  local command=$1
  shift
  case $command in
    -h|--help|help)
      usage
      ;;
    status)
      (($# == 0)) || die "status não aceita argumentos"
      require_waydroid
      "$WAYDROID" status
      ;;
    install)
      require_waydroid
      cmd_install "$@"
      ;;
    list)
      (($# == 0)) || die "list não aceita argumentos"
      require_waydroid
      ensure_session
      "$WAYDROID" app list
      ;;
    launch)
      require_waydroid
      cmd_launch "$@"
      ;;
    test)
      (($# == 0)) || die "test não aceita argumentos"
      require_waydroid
      cmd_test
      ;;
    *)
      usage >&2
      die "comando desconhecido: $command"
      ;;
  esac
}

main "$@"
