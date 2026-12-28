#!/usr/bin/env bash
# Backup diário da VPS, puxado pelo NAS (antes, pelo desktop, /63).
#
# Pelo ssh, a VPS roda o lado remoto (/srv/infra/backup/backup-vps-remote.py, instalado pelo
# deploy.sh) por um comando FORÇADO na chave do NAS (authorized_keys do admin: `command=`, `from=`,
# `restrict`). Esta chave não abre shell: qualquer comando que o NAS peça é trocado pelo backup.
# O stream (tar.gz) vem pela saída do ssh e é cifrado com age para a chave pública em
# vps-age-recipient.txt (a mesma de dotfiles/.sops.yaml). O arquivo intermediário é só o stream cifrado.
#
# Bancos do Headscale e do Authelia, chaves Noise e DERP, JWK do Authelia, users.yml e a
# authelia_storage_key (sem ela o TOTP guardado no banco não abre).
#
# Chamado pela unit nas-backup.service, depois do backup-syncthing.sh e antes do backup-b2.sh, para
# o arquivo subir ao B2 junto com o resto do HD. Se a VPS estiver fora, a unit falha antes do B2.
#
# Uso: backup-vps.sh            (como root, no NAS)
#
# Saída: /mnt/Backup/VPS/vps-AAAAMMDDTHHMMSSZ.tar.gz.age (0600). Mantém BACKUP_KEEP (padrão 14).
# Restauração e ensaio: services/local-server/backup/README.md, seção "Backup da VPS".
#
# Variáveis (opcionais; os padrões são os do NAS):
#   BORDER_SERVER_SSH        destino ssh (sem padrão: o .env traz o valor)
#   SSH_KEY        chave do NAS (padrão /etc/nas-backup/vps_backup_ed25519, só root)
#   KNOWN_HOSTS    known_hosts fixo da VPS (padrão /etc/nas-backup/known_hosts_vps)
#   SSH_CMD        cliente ssh (teste: stub)
#   HD_MOUNT       ponto de montagem do HD (padrão /mnt/Backup); sem ele montado, não grava
#   BACKUP_DIR     padrão /mnt/Backup/VPS
#   BACKUP_KEEP    quantos backups manter (padrão 14)
#   BACKUP_RECIPIENT_FILE  arquivo com a chave age de destino (padrão vps-age-recipient.txt ao lado)
#   AGE_BIN        padrão age
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"   # .../services/local-server/backup/bin

: "${BORDER_SERVER_SSH:?defina BORDER_SERVER_SSH em /etc/redemoinho/backup.env (usuario@IP-tailnet-da-VPS)}"
: "${SSH_KEY:=/etc/nas-backup/vps_backup_ed25519}"
: "${KNOWN_HOSTS:=/etc/nas-backup/known_hosts_vps}"
: "${SSH_CMD:=ssh}"
: "${HD_MOUNT:=/mnt/Backup}"
: "${BACKUP_DIR:=/mnt/Backup/VPS}"
: "${BACKUP_KEEP:=14}"
: "${BACKUP_RECIPIENT_FILE:=$here/../vps-age-recipient.txt}"
: "${AGE_BIN:=age}"

die() { echo "backup-vps: $*" >&2; exit 1; }

# Sem o HD montado, o backup cairia no disco do sistema: sai antes de gravar.
mountpoint -q "$HD_MOUNT" || die "HD de backup não montado em $HD_MOUNT; nada gravado"

[[ -f "$BACKUP_RECIPIENT_FILE" ]] || die "sem $BACKUP_RECIPIENT_FILE (chave age de destino)"
recipient="$(sed -n 's/^\(age1[0-9a-z]\{20,\}\)$/\1/p' "$BACKUP_RECIPIENT_FILE" | head -n1)"
[[ "$recipient" == age1* ]] || die "chave age de destino não encontrada"
[[ -s "$SSH_KEY" ]] || die "chave do NAS ausente: $SSH_KEY (ver services/local-server/backup/README.md, seção Backup da VPS)"
[[ -s "$KNOWN_HOSTS" ]] || die "known_hosts ausente: $KNOWN_HOSTS"
command -v "$AGE_BIN" >/dev/null || die "precisa de age (apt install age)"
[[ "$BACKUP_KEEP" =~ ^[1-9][0-9]*$ ]] || die "BACKUP_KEEP precisa ser inteiro >= 1"

install -d -m0700 "$BACKUP_DIR"
ts="$(date -u +%Y%m%dT%H%M%SZ)"
out="$BACKUP_DIR/vps-$ts.tar.gz.age"
tmp="$(mktemp "$BACKUP_DIR/.vps-$ts.XXXXXX")"
trap 'rm -f "$tmp"' EXIT

# Sem comando remoto: o authorized_keys da VPS força o backup. -n: stdin de /dev/null; -T: sem pty.
"$SSH_CMD" -n -T -i "$SSH_KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=15 \
  -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$KNOWN_HOSTS" "$BORDER_SERVER_SSH" \
  | "$AGE_BIN" -r "$recipient" -o "$tmp"

[[ -s "$tmp" ]] || die "backup vazio; nada gravado"
chmod 600 "$tmp"
mv -f "$tmp" "$out"
trap - EXIT
echo "backup-vps: $out ($(stat -c %s "$out") bytes)"

# Retenção: mantém os BACKUP_KEEP mais recentes.
ls -1t "$BACKUP_DIR"/vps-*.tar.gz.age 2>/dev/null | tail -n +"$((BACKUP_KEEP + 1))" | while IFS= read -r old; do
  rm -f -- "$old"
  echo "backup-vps: removido o antigo $old"
done || true
exit 0
