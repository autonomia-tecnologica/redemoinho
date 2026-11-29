#!/usr/bin/env bash
#
# link-configs.sh
# Links every file under home/ to the matching path in $HOME, so the configs are
# owned by dotfiles/ (edit live == edit the repo file). The tree IS the reference:
# home/.zshrc lands on ~/.zshrc, home/.config/ghostty/config.ghostty lands on
# ~/.config/ghostty/config.ghostty. There is no table to keep in sync — and no
# ignore list either: everything under home/ is material, and nothing outside it
# is ever linked (bin/, env/, pkg/, secrets.enc.yaml, README.md and .sops.yaml
# are the repo's own machinery).
#
# Files are linked one by one, never a directory as a whole. That is what keeps
# ~/.config/ghostty/ a real directory instead of a symlink into the repo: Ghostty
# writes crash/ there, and that must not land inside the repository.
#
# Idempotent: re-run after anything overwrites a target (reinstalling oh-my-zsh
# clobbers ~/.zshrc) to restore the links. The repo files are never touched.
#
# Usage:
#   bin/link-configs.sh            # ensure every file under home/ is linked
#   bin/link-configs.sh --force    # replace targets that diverge (backed up first)
#
# Moving a file inside home/, or moving dotfiles/ itself, needs this script re-run:
# the $HOME pointers follow the path, not the file.

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PAYLOAD_DIR="${REPO_DIR}/home"

FORCE=""
if [[ "${1:-}" == "--force" ]]; then
    FORCE=1
fi

skipped=0

# True when $1 is a symlink whose target lives inside the repo. Compared on the
# raw link target, without resolving it: the whole point is the dangling case,
# where the repo path the link points at has just been moved away and readlink -f
# fails on it.
points_into_repo() {
    local link="$1" target abs
    target="$(readlink "${link}" 2>/dev/null)" || return 1
    [[ -n "${target}" ]] || return 1
    case "${target}" in
        /*) abs="${target}" ;;
        *)  abs="$(dirname "${link}")/${target}" ;;
    esac
    [[ "${abs}" == "${REPO_DIR}" || "${abs}" == "${REPO_DIR}/"* ]]
}

# Turn every ancestor of a target that is a symlink into the repo into a real
# directory. Without this, linking ~/.config/ghostty/themes/<tema> while
# ~/.config/ghostty/themes is still a symlink into the repo would write symlinks
# inside the repository itself. An ancestor that is a symlink anywhere else is
# left alone: it is not ours to replace.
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
                rm "${prefix}"
                mkdir "${prefix}"
                echo "unfold: ${prefix/#$HOME/~} pointed into the repo; made it a real directory"
            else
                echo "warn:   ${prefix/#$HOME/~} is a symlink outside the repo; leaving it alone" >&2
                return 1
            fi
        elif [[ ! -d "${prefix}" ]]; then
            mkdir "${prefix}"
        fi
    done
}

if [[ ! -d "${PAYLOAD_DIR}" ]]; then
    echo "error: ${PAYLOAD_DIR/#$HOME/~} not found (nothing to link)" >&2
    exit 1
fi

while IFS= read -r -d '' src; do
    rel="${src#"${PAYLOAD_DIR}"/}"
    link="${HOME}/${rel}"

    # Already linked to the repo copy? Nothing to do.
    if [[ -L "${link}" ]] && [[ "$(readlink -f "${link}")" == "$(readlink -f "${src}")" ]]; then
        echo "ok:     ${link/#$HOME/~} already points to home/${rel}"
        continue
    fi

    if ! ensure_real_dirs "${link}"; then
        skipped=1
        continue
    fi

    if [[ -e "${link}" ]] || [[ -L "${link}" ]]; then
        if points_into_repo "${link}"; then
            # Our own link, pointing at a path inside the repo that is not this
            # file any more: a file was moved. Re-point it, no backup.
            rm "${link}"
        elif [[ -f "${link}" ]] && cmp -s "${link}" "${src}"; then
            # A plain copy whose content is already versioned: drop it, no backup.
            rm "${link}"
            echo "drop:   removed duplicate ${link/#$HOME/~} (content is versioned)"
        elif [[ -z "${FORCE}" ]]; then
            echo "warn:   ${link/#$HOME/~} exists and is not the repo link." >&2
            echo "        Re-run with --force to back it up and replace it." >&2
            skipped=1
            continue
        else
            backup="${link}.bak.$(date +%Y%m%d_%H%M%S)"
            mv "${link}" "${backup}"
            echo "backup: ${backup/#$HOME/~}"
        fi
    fi

    # A failing ln must not abort the run midway: a half-linked $HOME is the one
    # state this script exists to prevent.
    if ln -s "${src}" "${link}"; then
        echo "link:   ${link/#$HOME/~} -> home/${rel}"
    else
        echo "error:  could not link ${link/#$HOME/~}" >&2
        skipped=1
    fi
# __pycache__ is pruned because it is a build artifact, not material: compiling a
# script in place would otherwise link its .pyc into ~/.local/bin/.
done < <(find "${PAYLOAD_DIR}" -type f ! -path '*__pycache__*' -print0 | sort -z)

exit "${skipped}"
