#!/usr/bin/env bash
#
# Espelha o HD de backup inteiro (/mnt/Backup) no Backblaze B2, cifrado pelo remote crypt `b2crypt`
# (mesma senha e salt do antigo `glacier`). Roda no NAS pela unit nas-backup.service, depois do
# backup-radicale.sh..
#
# Política:
#   - `rclone sync`: o remoto fica igual ao HD; o que some do HD some do B2.
#   - A chave do NAS só tem listBuckets, listFiles e writeFiles (sem readFiles nem deleteFiles): o sync
#     não apaga de vez, só esconde (`hide`). A regra do bucket apaga o escondido depois de 90 dias, então
#     um arquivo apagado ou sobrescrito no HD fica recuperável por 90 dias, e um NAS invadido não destrói
#     o backup dentro desse prazo.
#
# Exclusões: .Trash-1000/**, lost+found/**, Media/takeout-*.tgz e Produtividade/.git/**. Exclusão
#   específica de mídia (banco e regeneráveis de um serviço de fotos) mora em
#   extras/media/docs/backup.md e entra pelo deploy do extras.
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
[[ -s "$CONF" ]] || { echo "ERRO: $CONF ausente (ver services/local-server/backup/README.md)." >&2; exit 1; }

RC=(docker compose -f "$DIR/compose.yaml" run -T --rm --no-deps rclone)
EXCL=(--exclude ".Trash-1000/**" --exclude "lost+found/**" --exclude "Media/takeout-*.tgz"
      --exclude "Produtividade/.git/**")
# Exclusões de serviço (ex.: mídia) vêm de um arquivo fora do núcleo, instalado pelo deploy do extras.
EXTRA_EXCLUDES="${EXTRA_EXCLUDES:-/etc/nas-backup/extra-excludes}"
if [[ -f "$EXTRA_EXCLUDES" ]]; then
  while IFS= read -r line; do
    [[ -z "$line" || "$line" == \#* ]] && continue
    EXCL+=(--exclude "$line")
  done < "$EXTRA_EXCLUDES"
fi

echo "==> HD inteiro -> $REMOTE (sync; o apagado fica escondido 90 dias)"
# Memória: o container tem 2 GB (com 1 GB oscilou entre 600 e 800 MB). Com crypt, o B2 bufferiza cada arquivo até o cutoff e cada parte de
# arquivo grande; 4 envios x 2 partes x 32M ficam em ~256 MB (o padrão, 200M/96M, estourou 512 MB).
"${RC[@]}" sync /hd "$REMOTE" "${EXCL[@]}" --fast-list --transfers 4 --checkers 8 \
  --b2-upload-cutoff 32M --b2-chunk-size 32M --b2-upload-concurrency 2 \
  --stats 10m --log-level INFO "${DRY[@]}"

echo "PRONTO."
