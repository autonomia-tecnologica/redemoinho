#!/usr/bin/env bash
#
# link-configs.sh
# Links every file under home/ to the matching path in $HOME, so the configs are
# owned by dotfiles/ (edit live == edit the repo file). The tree IS the reference:
# home/.zshrc lands on ~/.zshrc, home/.config/ghostty/config.ghostty lands on
# ~/.config/ghostty/config.ghostty. There is no table to keep in sync, and no
# ignore list either: everything under home/ is material, and nothing outside it
# is ever linked (bin/, env/, pkg/, secrets.enc.yaml, README.md and .sops.yaml
# are the repo's own machinery).
#
# Two payload trees are linked, the public one and the private instance one:
#   home/                          dotfiles/home/ (público, no repo)
#   instance/dotfiles/home/        raiz do checkout + instance/dotfiles/home/
#                                  (privado, gitignored; sem a pasta, é ignorado)
# When both have the same path, the instance wins: that is how personal files
# (for example the .zshrc) live only in the instance and still land on $HOME.
#
# Files are linked one by one, never a directory as a whole. That is what keeps
# ~/.config/ghostty/ a real directory instead of a symlink into the repo: Ghostty
# writes crash/ there, and that must not land inside the repository.
#
# Idempotent: re-run after anything overwrites a target (reinstalling oh-my-zsh
# clobbers ~/.zshrc) to restore the links. The repo files are never touched.
#
# Usage:
#   bin/link-configs.sh              # ensure every file under home/ is linked
#   bin/link-configs.sh --force      # replace targets that diverge (backed up first)
#   bin/link-configs.sh --dry-run    # show what would be linked, change nothing
#   bin/link-configs.sh --only .config/sway --only .local/bin/sway-
#                                    # link only the paths that start with a prefix
#                                    # (relative to home/; repeatable; a prefix that
#                                    # matches nothing is an error, exit 2)
#
# Moving a file inside home/, or moving dotfiles/ itself, needs this script re-run:
# the $HOME pointers follow the path, not the file.

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PAYLOAD_DIR="${REPO_DIR}/home"
# A instância mora na raiz do checkout (instance/, gitignored); só o dotfiles dela entra.
CHECKOUT_DIR="$(cd "${REPO_DIR}/.." && pwd)"
INSTANCE_DIR="${CHECKOUT_DIR}/instance/dotfiles"
INSTANCE_PAYLOAD_DIR="${INSTANCE_DIR}/home"

FORCE=""
DRY=""
ONLY=()
while [[ $# -gt 0 ]]; do
    case "$1" in
        --force) FORCE=1; shift ;;
        --dry-run) DRY=1; shift ;;
        --only)
            [[ $# -ge 2 ]] || { echo "error: --only needs a prefix" >&2; exit 2; }
            ONLY+=("$2"); shift 2 ;;
        --only=*) ONLY+=("${1#--only=}"); shift ;;
        *)
            echo "usage: link-configs.sh [--force] [--dry-run] [--only PREFIXO]..." >&2
            exit 2
            ;;
    esac
done
for prefix in "${ONLY[@]+"${ONLY[@]}"}"; do
    if [[ -z "${prefix}" || "${prefix}" == /* ]]; then
        echo "error: --only takes a path relative to home/ (got '${prefix}')" >&2
        exit 2
    fi
done

skipped=0

# Shows a path under $HOME as ~/... for the messages. A helper, not a
# ${var/#$HOME/~} expansion: the tilde in a pattern replacement is expanded by
# bash, so the expansion depends on the shell version and on HOME.
tilde() {
    local path="$1"
    if [[ "${path}" == "${HOME}"/* ]]; then
        printf '~%s' "${path#"${HOME}"}"
    else
        printf '%s' "${path}"
    fi
}

# True when $1 is a symlink whose target lives inside the repo or inside the
# instance. Compared on the raw link target, without resolving it: the whole
# point is the dangling case, where the path the link points at has just been
# moved away and readlink -f fails on it.
points_into_repo() {
    local link="$1" target abs
    target="$(readlink "${link}" 2>/dev/null)" || return 1
    [[ -n "${target}" ]] || return 1
    case "${target}" in
        /*) abs="${target}" ;;
        *)  abs="$(dirname "${link}")/${target}" ;;
    esac
    [[ "${abs}" == "${REPO_DIR}" || "${abs}" == "${REPO_DIR}/"* ]] && return 0
    [[ "${abs}" == "${INSTANCE_DIR}" || "${abs}" == "${INSTANCE_DIR}/"* ]] && return 0
    return 1
}

# Turn every ancestor of a target that is a symlink into the repo (or the
# instance) into a real directory. Without this, linking ~/.config/ghostty/themes/<tema>
# while ~/.config/ghostty/themes is still a symlink into the repo would write
# symlinks inside the repository itself. An ancestor that is a symlink anywhere
# else is left alone: it is not ours to replace.
#
# Takes the *target* ($HOME/...), never the repo source. Walking a path inside
# the repo here would be a silent no-op, or worse: the repo lives under $HOME, so
# its own path would pass the prefix strip and the loop would create
# ~/home/<...> from scratch.
ensure_real_dirs() {
    local link="$1" dir prefix rel part
    dir="$(dirname "${link}")"
    if [[ "${link}" != "${HOME}/"* ]]; then
        echo "error: ${link} is not under \$HOME" >&2
        return 1
    fi
    [[ "${dir}" == "${HOME}" ]] && return 0
    rel="${dir#"${HOME}"/}"
    prefix="${HOME}"
    local IFS=/
    for part in ${rel}; do
        prefix="${prefix}/${part}"
        if [[ -L "${prefix}" ]]; then
            if points_into_repo "${prefix}"; then
                if [[ -n "${DRY}" ]]; then
                    echo "would unfold: $(tilde "${prefix}") (symlink into the repo becomes a real directory)"
                else
                    rm "${prefix}"
                    mkdir "${prefix}"
                    echo "unfold: $(tilde "${prefix}") pointed into the repo; made it a real directory"
                fi
            else
                echo "warn:   $(tilde "${prefix}") is a symlink outside the repo; leaving it alone" >&2
                return 1
            fi
        elif [[ ! -d "${prefix}" ]]; then
            [[ -n "${DRY}" ]] || mkdir "${prefix}"
        fi
    done
}

# Collects every file under a payload tree into WINNER[<rel>] = <absolute source>.
# Called for the public tree first, then the instance tree, so the instance
# overrides the public file at the same path.
declare -A WINNER=()
collect() {
    local base="$1" src
    while IFS= read -r -d '' src; do
        WINNER["${src#"${base}"/}"]="${src}"
    done < <(find "${base}" -type f ! -path '*__pycache__*' -print0)
}

if [[ ! -d "${PAYLOAD_DIR}" ]]; then
    echo "error: $(tilde "${PAYLOAD_DIR}") not found (nothing to link)" >&2
    exit 1
fi
collect "${PAYLOAD_DIR}"
if [[ -d "${INSTANCE_PAYLOAD_DIR}" ]]; then
    collect "${INSTANCE_PAYLOAD_DIR}"
fi

# --only PREFIXO: a plain string prefix of the path relative to home/ (so
# .config/sway also takes .config/sway/x, and .local/bin/sway- takes sway-menu).
# Applied to the winners, so an instance override is still the file that lands.
selected() {
    local rel="$1" prefix
    [[ ${#ONLY[@]} -eq 0 ]] && return 0
    for prefix in "${ONLY[@]}"; do
        [[ "${rel}" == "${prefix}"* ]] && return 0
    done
    return 1
}

if [[ ${#ONLY[@]} -gt 0 ]]; then
    for prefix in "${ONLY[@]}"; do
        matched=""
        for rel in "${!WINNER[@]}"; do
            if [[ "${rel}" == "${prefix}"* ]]; then
                matched=1
                break
            fi
        done
        if [[ -z "${matched}" ]]; then
            echo "error: --only ${prefix}: nenhum arquivo em home/ ou instance/dotfiles/home/ começa com esse prefixo" >&2
            exit 2
        fi
    done
fi

while IFS= read -r -d '' rel; do
    selected "${rel}" || continue
    src="${WINNER[${rel}]}"
    link="${HOME}/${rel}"
    if [[ "${src}" == "${INSTANCE_DIR}/"* ]]; then
        label="instance/dotfiles/home/${rel}"
    else
        label="home/${rel}"
    fi

    # Already linked to the winning copy? Nothing to do.
    if [[ -L "${link}" ]] && [[ "$(readlink -f "${link}")" == "$(readlink -f "${src}")" ]]; then
        echo "ok:     $(tilde "${link}") already points to ${label}"
        continue
    fi

    if ! ensure_real_dirs "${link}"; then
        skipped=1
        continue
    fi

    if [[ -e "${link}" ]] || [[ -L "${link}" ]]; then
        if points_into_repo "${link}"; then
            # Our own link (repo or instance), pointing at a path that is not this
            # file any more: a file was moved, or the instance now overrides it.
            # Re-point it, no backup.
            if [[ -z "${DRY}" ]]; then
                rm "${link}"
            fi
        elif [[ -f "${link}" ]] && cmp -s "${link}" "${src}"; then
            # A plain copy whose content is already versioned: drop it, no backup.
            if [[ -n "${DRY}" ]]; then
                echo "would drop: $(tilde "${link}") (duplicate of ${label})"
            else
                rm "${link}"
                echo "drop:   removed duplicate $(tilde "${link}") (content is versioned)"
            fi
        elif [[ -z "${FORCE}" ]]; then
            echo "warn:   $(tilde "${link}") exists and is not the repo link." >&2
            echo "        Re-run with --force to back it up and replace it." >&2
            skipped=1
            continue
        else
            backup="${link}.bak.$(date +%Y%m%d_%H%M%S)"
            if [[ -n "${DRY}" ]]; then
                echo "would backup: $(tilde "${link}") -> $(tilde "${backup}")"
            else
                mv "${link}" "${backup}"
                echo "backup: $(tilde "${backup}")"
            fi
        fi
    fi

    if [[ -n "${DRY}" ]]; then
        echo "would link: $(tilde "${link}") -> ${label}"
        continue
    fi

    # A failing ln must not abort the run midway: a half-linked $HOME is the one
    # state this script exists to prevent.
    if ln -s "${src}" "${link}"; then
        echo "link:   $(tilde "${link}") -> ${label}"
    else
        echo "error:  could not link $(tilde "${link}")" >&2
        skipped=1
    fi
done < <(printf '%s\0' "${!WINNER[@]}" | sort -z)

if [[ -n "${DRY}" ]]; then
    echo "dry-run: nada foi alterado"
fi
exit "${skipped}"
