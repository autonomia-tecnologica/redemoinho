#!/usr/bin/env bash
#
# pkg-snapshot.sh
# Regenerate the machine package snapshots. They are personal data and live in
# the private instance, never in the public repo:
#
#   <instance>/dotfiles/pkg/pkglist.txt      explicit packages, official repositories
#   <instance>/dotfiles/pkg/pkglist-aur.txt  explicit packages, AUR (foreign)
#
# <instance> is $REDEMOINHO_INSTANCE when set, otherwise instance/ at the root of
# the checkout. The instance's dotfiles/pkg/ folder must already exist; the script
# fails with a clear message when it does not and never creates the instance.
#
# Both are machine data, not the desktop target: dotfiles/pkg/arch-base.txt is a
# curated Arch Linux target that stays in the public repo and is never touched
# here. The lists come from the local pacman database, are sorted with LC_ALL=C
# and deduplicated, so an unchanged machine yields byte-identical files.
#
# Usage:
#   bin/pkg-snapshot.sh                   # rewrite both snapshots in the instance
#   bin/pkg-snapshot.sh --dry-run         # show what would change, write nothing
#   bin/pkg-snapshot.sh --check           # exit 1 when a snapshot is stale
#   bin/pkg-snapshot.sh --output-dir DIR  # write elsewhere (tests)
#   bin/pkg-snapshot.sh --pacman CMD      # use another pacman (tests)
#
# It never elevates privilege, never touches the network and never opens a
# window: it only reads the pacman database and writes the two files.

set -euo pipefail

SCRIPT_PATH="$(readlink -f -- "${BASH_SOURCE[0]}")"
DOTFILES_DIR="$(cd -- "$(dirname -- "$SCRIPT_PATH")/.." && pwd)"
CHECKOUT_DIR="$(cd -- "$DOTFILES_DIR/.." && pwd)"
INSTANCE_DIR="${REDEMOINHO_INSTANCE:-$CHECKOUT_DIR/instance}"
OUTPUT_DIR="$INSTANCE_DIR/dotfiles/pkg"
OUTPUT_GIVEN=""
PACMAN="pacman"
MODE="write"
TMP_FILE=""

usage() {
    cat <<'EOF'
usage: pkg-snapshot.sh [--dry-run | --check] [--output-dir DIR] [--pacman CMD]

Refresh pkglist.txt (official repositories) and pkglist-aur.txt (AUR) from the
local pacman database, in <instance>/dotfiles/pkg/. <instance> is
$REDEMOINHO_INSTANCE, or instance/ at the checkout root when unset.

  --dry-run        print the files that would change, write nothing
  --check          exit 1 if a snapshot differs from the machine
  --output-dir DIR write the two files under DIR instead of the instance
  --pacman CMD     use CMD instead of pacman (tests)
  -h, --help       show this help

dotfiles/pkg/arch-base.txt is a declared target, not a machine snapshot, and is
never written by this script. See docs/dotfiles/pkg/listas-de-pacotes.md.
EOF
}

cleanup() {
    if [[ -n "$TMP_FILE" ]]; then
        rm -f -- "$TMP_FILE"
    fi
}
trap cleanup EXIT

while [[ $# -gt 0 ]]; do
    case "$1" in
        --dry-run) MODE="dry-run"; shift ;;
        --check) MODE="check"; shift ;;
        --output-dir)
            [[ $# -ge 2 ]] || { echo "pkg-snapshot: --output-dir needs a value" >&2; exit 2; }
            OUTPUT_DIR="$2"; OUTPUT_GIVEN=1; shift 2 ;;
        --pacman)
            [[ $# -ge 2 ]] || { echo "pkg-snapshot: --pacman needs a value" >&2; exit 2; }
            PACMAN="$2"; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *)
            echo "pkg-snapshot: unknown argument: $1" >&2
            usage >&2
            exit 2 ;;
    esac
done

if [[ -z "$OUTPUT_GIVEN" && ! -d "$OUTPUT_DIR" ]]; then
    echo "pkg-snapshot: pasta da instância não encontrada: $OUTPUT_DIR" >&2
    echo "pkg-snapshot: crie-a na instância ou aponte REDEMOINHO_INSTANCE para a instância (veja docs/dotfiles/pkg/listas-de-pacotes.md)" >&2
    exit 1
fi

if ! command -v -- "$PACMAN" >/dev/null 2>&1; then
    echo "pkg-snapshot: pacman not found: $PACMAN" >&2
    exit 1
fi

read_list() {
    local output
    if ! output="$(LC_ALL=C "$PACMAN" "$@" | LC_ALL=C sort -u)"; then
        echo "pkg-snapshot: '$PACMAN $*' failed" >&2
        exit 1
    fi
    if [[ -z "$output" ]]; then
        echo "pkg-snapshot: '$PACMAN $*' returned an empty list" >&2
        exit 1
    fi
    printf '%s' "$output"
}

sync_snapshot() {
    local name="$1" content="$2" target="$OUTPUT_DIR/$1"
    local current="" count

    if [[ -f "$target" ]]; then
        current="$(cat -- "$target" 2>/dev/null || true)"
    fi
    count="$(printf '%s\n' "$content" | wc -l | tr -d '[:space:]')"

    if [[ "$current" == "$content" ]]; then
        echo "unchanged  $name ($count packages)"
        return 0
    fi

    case "$MODE" in
        check)
            echo "stale      $name (run bin/pkg-snapshot.sh)" >&2
            return 1 ;;
        dry-run)
            echo "would write $name ($count packages)"
            return 0 ;;
    esac

    TMP_FILE="$(mktemp "$OUTPUT_DIR/.$name.XXXXXX")"
    printf '%s\n' "$content" > "$TMP_FILE"
    mv -- "$TMP_FILE" "$target"
    TMP_FILE=""
    echo "wrote      $name ($count packages)"
    return 0
}

mkdir -p -- "$OUTPUT_DIR"

native="$(read_list -Qqen)"
foreign="$(read_list -Qqem)"

status=0
sync_snapshot pkglist.txt "$native" || status=1
sync_snapshot pkglist-aur.txt "$foreign" || status=1
exit "$status"
