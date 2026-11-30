#!/usr/bin/env bash
# Monta o HD de backup (LUKS) no NAS em /mnt/Backup e sobe o Immich, que lê tudo de lá.
#
# O HD segue cifrado e a senha é digitada à mão a cada boot (Fulano Exemplo, 27/11/2026): sem ela nada que
# dependa do HD roda. Um comando só, do desktop:   ssh -t nas sudo backup-mount
# Desmontar (para o Immich, desmonta e fecha o LUKS):  ssh -t nas sudo backup-mount --lock
#
# Instalado no NAS como /usr/local/sbin/backup-mount (link para /srv/redemoinho/services/immich/bin/).
# Idempotente: o que já estiver aberto ou montado fica como está.
set -euo pipefail

UUID=<uuid>
NAME=backup
MNT=/mnt/Backup
OWNER=nas
COMPOSE=(docker compose --env-file "/home/$OWNER/.config/immich/.env"
         -f /srv/redemoinho/services/immich/docker-compose.yml)

[[ $EUID -eq 0 ]] || { echo "backup-mount: rode com sudo" >&2; exit 1; }
as_owner() { sudo -u "$OWNER" -H "$@"; }

if [[ "${1:-}" == "--lock" ]]; then
  as_owner "${COMPOSE[@]}" down
  if mountpoint -q "$MNT"; then umount "$MNT"; fi
  if [[ -e /dev/mapper/$NAME ]]; then cryptsetup close "$NAME"; fi
  echo "HD de backup desmontado e fechado."
  exit 0
fi

dev=/dev/disk/by-uuid/$LUKS_UUID
[[ -e $dev ]] || { echo "backup-mount: HD de backup não conectado ($dev)" >&2; exit 1; }
[[ -e /dev/mapper/$NAME ]] || cryptsetup open "$dev" "$NAME"
mkdir -p "$MNT"
mountpoint -q "$MNT" || mount -o noatime "/dev/mapper/$NAME" "$MNT"
echo "HD de backup em $MNT."

as_owner "${COMPOSE[@]}" up -d
