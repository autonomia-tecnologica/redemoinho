#!/usr/bin/env bash
#
# Copia os repos git bare do NAS ($APPS_ROOT/git; mídia e instância, e o antigo do redemoinho
# até ele ser arquivado) para o HD de backup:
#   /mnt/Backup/Git/<repo>.git/
# Caminho: NAS -> HD (aqui) -> B2 (bin/backup-b2.sh, que sobe o HD inteiro). Roda pela unit nas-backup.service,
# depois do backup-syncthing.sh e antes do backup-b2.sh.
#
# Antes de copiar, `git fsck` em cada repo: repo corrompido não sobrescreve a cópia boa do dia anterior.
# rsync -a --delete: o HD fica igual ao NAS; no B2 o que some fica escondido por 90 dias (backup-b2.sh).
#
# Uso:  backup-git.sh [--dry-run]
set -euo pipefail

SRC="${APPS_ROOT:?defina APPS_ROOT em /etc/redemoinho/backup.env}/git"
DST=/mnt/Backup/Git

DRYRUN=()
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRYRUN=(--dry-run) ;;
    *) echo "ERRO: argumento desconhecido: $arg" >&2; exit 2 ;;
  esac
done

# Sem o HD montado, o --delete apagaria a cópia do dia anterior: sai antes.
[[ -d /mnt/Backup/Media ]] || { echo "ERRO: HD de backup não montado em /mnt/Backup; nada foi copiado." >&2; exit 1; }

shopt -s nullglob
repos=("$SRC"/*.git)
[[ ${#repos[@]} -gt 0 ]] || { echo "ERRO: nenhum repo em $SRC." >&2; exit 1; }
for repo in "${repos[@]}"; do
  echo "==> fsck $repo"
  git -c safe.directory="$repo" -C "$repo" fsck --no-progress --no-dangling
done

mkdir -p "$DST"
echo "==> $SRC/ -> $DST/"
rsync -a --delete --stats "${DRYRUN[@]}" "$SRC/" "$DST/"
echo "PRONTO."
