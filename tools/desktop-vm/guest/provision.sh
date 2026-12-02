#!/usr/bin/env bash
# Roda como root DENTRO da VM, uma vez, pelo cloud-init, depois que o
# user-data extraiu o payload em /home/redemoinho. Não roda no host.
#
# Instala o autologin do console e deixa a conta sem senha para o
# `agetty --autologin` entrar. Sem sudo para a pessoa: a VM é vitrine.
set -euo pipefail

readonly user=redemoinho
readonly home=/home/$user

[ -f "$home/.desktop-vm/autologin.conf" ] || {
  echo "provision: payload não extraído em $home" >&2
  exit 1
}

install -Dm0644 -- "$home/.desktop-vm/autologin.conf" \
  /etc/systemd/system/fulano@example.org.d/autologin.conf
systemctl daemon-reload
systemctl enable fulano@example.org >/dev/null

# Conta sem senha (campo vazio), como no guest do vm-vpn: o autologin entra
# sem pedir credencial; o usuário não fica no wheel e não tem sudo.
passwd -d "$user"
