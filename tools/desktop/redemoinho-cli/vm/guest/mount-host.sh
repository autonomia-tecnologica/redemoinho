#!/usr/bin/env bash
# Instala no guest o unit que monta as pastas extras do redemoinho vm (tags 9p) em /mnt/<tag>.
# Roda uma vez, como root, dentro do guest: sudo bash /mnt/shared/mount-host.sh
# A pasta shared padrão (tag hostshare) continua no /mnt/shared pelo /etc/fstab.
# --no-start: só grava o unit e habilita (usado pelo install-arch.sh no chroot, sem systemd).
set -euo pipefail

readonly MOUNTER=/usr/local/sbin/redemoinho-vm-mounts
readonly UNIT=/etc/systemd/system/redemoinho-vm-mounts.service

[[ $EUID -eq 0 ]] || { echo "mount-host: rode como root (sudo)" >&2; exit 1; }

install -d -m 0755 /usr/local/sbin /etc/systemd/system
cat > "$MOUNTER" <<'SH'
#!/usr/bin/env bash
# Monta cada tag 9p extra do redemoinho vm em /mnt/<tag>; hostshare fica em /mnt/shared (fstab).
set -euo pipefail
shopt -s nullglob
# Os atributos mount_tag são links de device; `find -type f` não os enxerga. O glob em
# devices/ segue o link. O valor do atributo pode ter NUL no fim: tr -d '\000' limpa.
for f in /sys/bus/virtio/devices/*/mount_tag; do
  [[ -f "$f" ]] || continue
  tag="$(tr -d '\000' < "$f" 2>/dev/null || true)"
  [[ -n "$tag" && "$tag" != hostshare ]] || continue
  [[ "$tag" =~ ^[a-z0-9][a-z0-9._-]{0,31}$ ]] || continue
  mnt="/mnt/$tag"
  mkdir -p -- "$mnt"
  mountpoint -q -- "$mnt" && continue
  mount -t 9p -o trans=virtio,version=9p2000.L "$tag" "$mnt" \
    || echo "redemoinho-vm-mounts: falhou montar $tag em $mnt" >&2
done
exit 0
SH
chmod 0755 "$MOUNTER"

cat > "$UNIT" <<'UNIT'
[Unit]
Description=Monta as pastas extras do redemoinho vm (9p) em /mnt/<tag>
After=systemd-udev-settle.service local-fs.target
Wants=systemd-udev-settle.service
ConditionPathExists=/sys/bus/virtio

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/redemoinho-vm-mounts

[Install]
WantedBy=multi-user.target
UNIT

systemctl enable redemoinho-vm-mounts.service
if [[ "${1:-}" != --no-start ]]; then
  systemctl daemon-reload
  # restart, não start: o unit é oneshot com RemainAfterExit e, se o script for rodado de
  # novo depois de uma correção, o mounter novo precisa executar.
  systemctl restart redemoinho-vm-mounts.service
  echo "mount-host: tags 9p montadas em /mnt/<tag>; hostshare continua em /mnt/shared" >&2
else
  echo "mount-host: unit habilitado (o boot monta as tags em /mnt/<tag>)" >&2
fi
