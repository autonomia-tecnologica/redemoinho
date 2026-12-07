#!/usr/bin/env bash
# Instala o Arch Linux base no disco /dev/vda do guest do redemoinho vm, rodando DENTRO do ISO live.
#
# O host prepara a pasta shared da VM (redemoinho vm shared <nome>) com este script e repo.tar.gz; no
# console live, o guia monta o 9p e chama:
#
#   mkdir -p /mnt/shared
#   mount -t 9p -o trans=virtio,version=9p2000.L hostshare /mnt/shared
#   sh /mnt/shared/install-arch.sh
#
# Faz: GPT (1 MiB BIOS boot + raiz ext4), pacstrap (inclui spice-vdagent e qemu-guest-agent),
# genfstab, arch-chroot; grub i386-pc; hostname redemoinho-test; pt_BR.UTF-8/en_US.UTF-8;
# America/Sao_Paulo; usuário redemoinho no wheel com sudo por senha; autologin no tty1;
# NetworkManager habilitado; spice-vdagent e qemu-guest-agent instalados (units estáticos, sobem
# por udev/device); shared em /mnt/shared no fstab;
# extrai o repo do shared no home; poweroff (o QEMU usa -no-reboot).
#
# Sem segredo no script e no tarball. A senha do guest NÃO entra aqui: a conta nasce sem senha
# (campo vazio), e a fase 2 define a senha do cofre com `passwd` — um `passwd` de usuário não
# troca conta bloqueada (`!`), e o autologin do tty1 já dá o console.
set -euo pipefail

readonly DISK=/dev/vda
readonly ROOT_MNT=/target
readonly SHARED_MNT=/mnt/shared
readonly SHARE_TAG=hostshare
readonly USER_NAME=redemoinho

say() { printf 'install-arch: %s\n' "$*" >&2; }
die() { printf 'install-arch: erro: %s\n' "$*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || die "rode como root, dentro do ISO live do Arch"
[[ -b "$DISK" ]] || die "disco $DISK ausente (a VM precisa do disco virtio)"
[[ -d "$SHARED_MNT" ]] || mkdir -p -- "$SHARED_MNT"
if ! mountpoint -q -- "$SHARED_MNT"; then
  say "montando a pasta shared ($SHARE_TAG) em $SHARED_MNT"
  mount -t 9p -o trans=virtio,version=9p2000.L "$SHARE_TAG" "$SHARED_MNT" \
    || die "não montei o 9p '$SHARE_TAG'; a VM foi criada com --shared?"
fi

say "particionando $DISK: GPT com 1 MiB BIOS boot e raiz ext4"
wipefs -a -- "$DISK"
sgdisk --zap-all "$DISK"
sgdisk --new=1:0:+1M --typecode=1:ef02 --change-name=1:bios "$DISK"
sgdisk --new=2:0:0 --typecode=2:8300 --change-name=2:root "$DISK"
partprobe "$DISK" 2>/dev/null || true
udevadm settle
for _ in $(seq 1 10); do
  [[ -b "${DISK}2" ]] && break
  sleep 1
done
[[ -b "${DISK}2" ]] || die "partição ${DISK}2 não apareceu depois do particionamento"
mkfs.ext4 -F -L arch-root "${DISK}2"
mkdir -p -- "$ROOT_MNT"
mount -- "${DISK}2" "$ROOT_MNT"

say "pacstrap: base, linux, linux-firmware, sudo, networkmanager, git, grub, spice-vdagent, qemu-guest-agent"
pacstrap -K "$ROOT_MNT" base linux linux-firmware sudo networkmanager git grub \
  spice-vdagent qemu-guest-agent

say "gerando /etc/fstab e o mount da shared"
genfstab -U "$ROOT_MNT" > "$ROOT_MNT/etc/fstab"
install -d -m 0755 "$ROOT_MNT/mnt/shared"
printf '%s\n' "$SHARE_TAG $SHARED_MNT 9p trans=virtio,version=9p2000.L,_netdev,nofail 0 0" \
  >> "$ROOT_MNT/etc/fstab"

say "configurando o sistema instalado (arch-chroot)"
arch-chroot "$ROOT_MNT" bash -s <<'CHROOT'
set -euo pipefail

ln -sf /usr/share/zoneinfo/America/Sao_Paulo /etc/localtime
hwclock --systohc

printf '%s\n' 'pt_BR.UTF-8 UTF-8' 'en_US.UTF-8 UTF-8' > /etc/locale.gen
locale-gen
printf 'LANG=pt_BR.UTF-8\n' > /etc/locale.conf

printf 'redemoinho-test\n' > /etc/hostname
cat > /etc/hosts <<'EOF'
127.0.0.1 localhost
::1 localhost
127.0.1.1 redemoinho-test.localdomain redemoinho-test
EOF

mkinitcpio -P

grub-install --target=i386-pc --recheck /dev/vda
grub-mkconfig -o /boot/grub/grub.cfg

useradd --create-home --groups wheel --shell /bin/bash redemoinho
# Conta sem senha (campo vazio), não bloqueada: a fase 2 define a senha do cofre com `passwd`,
# e um `passwd` de usuário não troca conta bloqueada (`!`). O autologin do tty1 já entra.
passwd -d redemoinho
passwd -l root

cat > /etc/sudoers.d/10-wheel <<'EOF'
%wheel ALL=(ALL:ALL) ALL
EOF
chmod 0440 /etc/sudoers.d/10-wheel
visudo -c

install -d -m 0755 /etc/systemd/system/redemoinho@users.noreply.github.com.d
cat > /etc/systemd/system/redemoinho@users.noreply.github.com.d/autologin.conf <<'EOF'
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin redemoinho --noclear %I $TERM
EOF

systemctl enable NetworkManager
# Ferramentas padrão de toda VM: clipboard SPICE (canal spicevmc) e o agente do QEMU (QGA).
# Os dois units são estáticos (sem [Install]): `systemctl enable` só imprimiria "no installation
# config" e não habilitaria nada. Eles sobem sozinhos quando o device do QEMU aparece —
# spice-vdagentd pela regra udev da porta virtio e qemu-guest-agent pelo canal
# org.qemu.guest_agent.0 —, então não há nada a habilitar aqui no chroot.
CHROOT

# O repo vem no shared; deixa extraído no home para o provision rodar no primeiro boot.
# O usuário $USER_NAME só existe no sistema instalado (chroot), não no ISO live: por isso o
# diretório nasce como root e o dono é ajustado com chown DENTRO do chroot. Um `install -o/-g`
# ou `chown` no live falharia com "invalid user".
if [[ -f "$SHARED_MNT/repo.tar.gz" ]]; then
  say "extraindo repo.tar.gz para o home de $USER_NAME"
  install -d -m 0755 "$ROOT_MNT/home/$USER_NAME/Repos/redemoinho"
  tar -xzf "$SHARED_MNT/repo.tar.gz" -C "$ROOT_MNT/home/$USER_NAME/Repos/redemoinho"
  arch-chroot "$ROOT_MNT" chown -R "$USER_NAME:$USER_NAME" "/home/$USER_NAME/Repos"
else
  say "aviso: $SHARED_MNT/repo.tar.gz ausente; copie o tarball no shared e extraia no guest"
fi

# Pastas extras do redemoinho vm: o unit que monta as tags 9p em /mnt/<tag> sobe no boot. O script fica
# no shared porque o host o copia no install/start; sem ele, a VM só tem a shared padrão.
if [[ -f "$SHARED_MNT/mount-host.sh" ]]; then
  say "instalando o unit das pastas extras do redemoinho vm"
  install -D -m 0755 "$SHARED_MNT/mount-host.sh" "$ROOT_MNT/root/redemoinho-vm-mounts-setup"
  if ! arch-chroot "$ROOT_MNT" bash /root/redemoinho-vm-mounts-setup --no-start; then
    say "aviso: não instalei o unit das pastas extras; rode mount-host.sh no primeiro boot"
  fi
  rm -f "$ROOT_MNT/root/redemoinho-vm-mounts-setup"
else
  say "aviso: $SHARED_MNT/mount-host.sh ausente; as pastas extras não montam no boot"
fi

umount -R "$ROOT_MNT"
sync
say "instalação concluída; desligando (o QEMU usa -no-reboot)"
poweroff
