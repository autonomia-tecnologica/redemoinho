#!/usr/bin/env bash
# Instala o tema de ícones Redemoinho no usuário. Userland: nada de sudo, /etc ou /usr.
#
# Uso:
#   bash apps/brand-generator/desktop/install.sh                # gera e instala em ~/.local/share/icons
#   bash apps/brand-generator/desktop/install.sh --dry-run      # só mostra
#   bash apps/brand-generator/desktop/install.sh --no-generate  # usa o dist/ atual
#   bash apps/brand-generator/desktop/install.sh --uninstall    # remove o tema do usuário
#   bash apps/brand-generator/desktop/install.sh --dest DIR     # destino dentro de $HOME
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CODE_ROOT="$(dirname "$SCRIPT_DIR")"
REPO_ROOT="$(dirname "$(dirname "$CODE_ROOT")")"
BRAND="$REPO_ROOT/brand"
THEME="Redemoinho"
SRC="$BRAND/dist/icon-theme/$THEME"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
DEST="$DATA_HOME/icons"

dry_run=0
generate=1
uninstall=0

usage() {
    sed -n '2,10p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

die() { echo "install.sh: $*" >&2; exit 1; }

run() {
    if (( dry_run )); then
        printf 'executa:'
        printf ' %q' "$@"
        printf '\n'
    else
        "$@"
    fi
}

while (( $# )); do
    case "$1" in
        --dry-run)     dry_run=1 ;;
        --no-generate) generate=0 ;;
        --uninstall)   uninstall=1 ;;
        --dest)
            (( $# >= 2 )) || die "--dest precisa de um diretório"
            DEST="$2"
            shift
            ;;
        -h|--help) usage; exit 0 ;;
        *) die "opção desconhecida: $1" ;;
    esac
    shift
done

[[ -n "${HOME:-}" ]] || die "HOME não definido"
HOME_REAL="$(realpath -m -- "$HOME")"
DEST_REAL="$(realpath -m -- "$DEST")"
case "$DEST_REAL" in
    "$HOME_REAL"/*) ;;
    *) die "destino fora de \$HOME: $DEST_REAL" ;;
esac
THEME_DIR="$DEST_REAL/$THEME"

if (( uninstall )); then
    [[ -d "$THEME_DIR" ]] || { echo "install.sh: $THEME_DIR não existe"; exit 0; }
    run rm -rf -- "$THEME_DIR"
    echo "install.sh: tema removido de $THEME_DIR"
    exit 0
fi

if (( generate )); then
    command -v python3 >/dev/null || die "python3 não encontrado"
    run python3 "$CODE_ROOT/desktop/make_icon_theme.py"
fi

[[ -d "$SRC" ]] || die "não achei $SRC; rode python3 apps/brand-generator/desktop/make_icon_theme.py"
run mkdir -p -- "$DEST_REAL"
run rm -rf -- "$THEME_DIR"
run cp -a -- "$SRC" "$THEME_DIR"

if command -v gtk-update-icon-cache >/dev/null; then
    run gtk-update-icon-cache -f -t "$THEME_DIR" >/dev/null 2>&1 || true
fi

echo "install.sh: tema $THEME em $THEME_DIR"
echo "  Rofi:  rofi -show drun -icon-theme $THEME"
echo "  GTK:   gtk-icon-theme-name=$THEME em ~/.config/gtk-3.0/settings.ini"
echo "  Sway:  o menu de apps (Rofi/Fuzzel) consome o tema; o launcher Android é o item 191"
