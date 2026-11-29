#!/usr/bin/env bash
#
# Espelha o HD de backup inteiro (/mnt/Backup) no Backblaze B2, cifrado pelo remote crypt `b2crypt`
# (mesma senha e salt do antigo `glacier`). Roda no NAS pela unit nas-backup.service, depois do
# backup-radicale.sh. .
#
# Política:
#   - `rclone sync`: o remoto fica igual ao HD; o que some do HD some do B2.
#   - A chave do NAS só tem listBuckets, listFiles e writeFiles (sem readFiles nem deleteFiles): o sync
#     não apaga de vez, só esconde (`hide`). A regra do bucket apaga o escondido depois de 90 dias, então
#     um arquivo apagado ou sobrescrito no HD fica recuperável por 90 dias, e um NAS invadido não destrói
#     o backup dentro desse prazo.
#
# Exclusões: .Trash-1000/**, lost+found/**, Media/takeout-*.tgz, Produtividade/.git/**, mais o que o Photos
#   regenera ou o banco vivo: Media/Photos/postgres/** (banco vivo: nunca cópia crua), library/thumbs/**,
#   library/encoded-video/** e library/upload/** (passagem: o Photos move cada foto do celular para
#   Media/Fotos/Celular, que sobe com Fotos). Sobe library/backups (dumps do próprio Photos).
#
# Uso:  backup-b2.sh [--dry-run]
set -euo pipefail

DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
HD=/mnt/Backup
CONF=/etc/nas-backup/rclone.conf
REMOTE=b2crypt:

DRY=()
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY=(--dry-run) ;;
    *) echo "ERRO: argumento desconhecido: $arg" >&2; exit 2 ;;
  esac
done

# Sem o HD montado, o sync esconderia tudo no B2: sai antes.
mountpoint -q "$HD" && [[ -d "$HD/Media" ]] || { echo "ERRO: HD de backup não montado em $HD; nada foi enviado." >&2; exit 1; }
[[ -s "$CONF" ]] || { echo "ERRO: $CONF ausente (ver services/backup/README.md)." >&2; exit 1; }

RC=(docker compose -f "$DIR/compose.yaml" run -T --rm --no-deps rclone)
EXCL=(--exclude ".Trash-1000/**" --exclude "lost+found/**" --exclude "Media/takeout-*.tgz"
      --exclude "Produtividade/.git/**"
      --exclude "Media/Photos/postgres/**" --exclude "Media/Photos/library/thumbs/**"
      --exclude "Media/Photos/library/encoded-video/**" --exclude "Media/Photos/library/upload/**")

echo "==> HD inteiro -> $REMOTE (sync; o apagado fica escondido 90 dias)"
# Memória: o container tem 2 GB (com 1 GB oscilou entre 600 e 800 MB). Com crypt, o B2 bufferiza cada arquivo até o cutoff e cada parte de
# arquivo grande; 4 envios x 2 partes x 32M ficam em ~256 MB (o padrão, 200M/96M, estourou 512 MB em 28/11).
"${RC[@]}" sync /hd "$REMOTE" "${EXCL[@]}" --fast-list --transfers 4 --checkers 8 \
  --b2-upload-cutoff 32M --b2-chunk-size 32M --b2-upload-concurrency 2 \
  --stats 10m --log-level INFO "${DRY[@]}"

echo "PRONTO."
