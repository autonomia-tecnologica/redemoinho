#!/usr/bin/env bash
#
# Copia o Syncthing do NAS ($APPS_ROOT/syncthing) para o HD de backup, uma pasta por vez ():
#   /mnt/Backup/Syncthing/Biblioteca/  a Biblioteca
#   /mnt/Backup/Syncthing/config/  para a config do Syncthing (chave de API, ids, senha da GUI: cifrada no B2)
# Caminho: Syncthing NAS -> HD (aqui) -> B2 (bin/backup-b2.sh, que sobe o HD inteiro, incluindo este subdiretório).
# Roda pela unit nas-backup.service, antes do backup-b2.sh.
#
# rsync -a --delete: o HD fica igual à pasta do Syncthing. Apagado num nó, some daqui; no B2 fica escondido
# por 90 dias (mesma política do backup-b2.sh). A lixeira do Syncthing (.stversions, 30 dias) também sobe.
#
# Uso:  backup-syncthing.sh [--dry-run]
set -euo pipefail

SRC="${APPS_ROOT:?defina APPS_ROOT em ~/.config/backup/.env}/syncthing"
DST=/mnt/Backup/Syncthing
# Códigos, Config e Infra saíram do Syncthing em 29/11/2026 (viraram o repo redemoinho, bin/backup-git.sh);
# a última cópia delas fica em /mnt/Backup/Syncthing/<Nome>/, sem --delete, como arquivo.
PASTAS=(Biblioteca config)

DRYRUN=()
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRYRUN=(--dry-run) ;;
    *) echo "ERRO: argumento desconhecido: $arg" >&2; exit 2 ;;
  esac
done

# Sem o HD montado, o --delete apagaria a cópia do dia anterior: sai antes.
[[ -d /mnt/Backup/Media ]] || { echo "ERRO: HD de backup não montado em /mnt/Backup; nada foi copiado." >&2; exit 1; }
mkdir -p "$DST"

for pasta in "${PASTAS[@]}"; do
  echo "==> $SRC/$pasta/ -> $DST/$pasta/"
  rsync -a --delete --stats "${DRYRUN[@]}" "$SRC/$pasta/" "$DST/$pasta/"
done

echo "PRONTO."
