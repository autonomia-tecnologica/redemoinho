#!/usr/bin/env bash
# Sobe a VM vitrine do desktop Redemoinho. Não eleva privilégio e não abre
# janela sozinho: o padrão é VNC em 127.0.0.1:5901, que o host Windows/macOS
# acessa com qualquer cliente VNC.
#
# Uso:
#   ./run.sh [--artifact DIR] [--dry-run] [--display VNC|none|gtk|cocoa|sdl]
#            [--accel kvm|hvf|whpx|tcg] [--memory MB] [--cpus N]
#            [--vnc ENDERECO] [--spice]
#
# Sem --artifact, usa a pasta deste script (o artefato é autocontido). O
# --dry-run só imprime o comando do QEMU; nada é executado.
#
# Variáveis: QEMU (binário), DESKTOP_VM_DISPLAY, DESKTOP_VM_ACCEL,
# DESKTOP_VM_MEMORY, DESKTOP_VM_CPUS, DESKTOP_VM_VNC.
set -euo pipefail

# Resolve o próprio caminho sem `readlink -f` (o bash 3.2 do macOS não tem).
script=${BASH_SOURCE[0]}
while [ -L "$script" ]; do
  dir=$(cd -- "$(dirname -- "$script")" && pwd -P)
  script=$(readlink "$script")
  case "$script" in
    /*) ;;
    *) script="$dir/$script" ;;
  esac
done
artifact=$(cd -- "$(dirname -- "$script")" && pwd -P)
dry_run=0
display=${DESKTOP_VM_DISPLAY:-vnc}
accel=${DESKTOP_VM_ACCEL:-}
memory=${DESKTOP_VM_MEMORY:-4096}
cpus=${DESKTOP_VM_CPUS:-2}
vnc=${DESKTOP_VM_VNC:-127.0.0.1:1}
spice=0
qemu=${QEMU:-qemu-system-x86_64}

usage() {
  sed -n '2,/^set -euo pipefail/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'
}

die() {
  printf 'redemoinho emulation: erro: %s\n' "$*" >&2
  exit 1
}

while (($#)); do
  case "$1" in
    --artifact)
      shift
      (($#)) || die "--artifact precisa de um diretório"
      artifact=$1
      ;;
    --dry-run) dry_run=1 ;;
    --display)
      shift
      (($#)) || die "--display precisa de um valor"
      display=$1
      ;;
    --accel)
      shift
      (($#)) || die "--accel precisa de um valor"
      accel=$1
      ;;
    --memory)
      shift
      (($#)) || die "--memory precisa de MB"
      memory=$1
      ;;
    --cpus)
      shift
      (($#)) || die "--cpus precisa de um número"
      cpus=$1
      ;;
    --vnc)
      shift
      (($#)) || die "--vnc precisa de um endereço"
      vnc=$1
      ;;
    --spice) spice=1 ;;
    -h|--help|help)
      usage
      exit 0
      ;;
    *)
      die "opção desconhecida: $1 (use --help)"
      ;;
  esac
  shift
done

[[ $memory =~ ^[0-9]{3,5}$ ]] || die "memória inválida: $memory (MB)"
[[ $cpus =~ ^[0-9]{1,2}$ ]] || die "CPUs inválidas: $cpus"
artifact=$(cd -- "$artifact" 2>/dev/null && pwd -P) \
  || die "artefato não encontrado: $artifact"
[ -f "$artifact/disk.qcow2" ] || die "artefato incompleto: falta disk.qcow2"
[ -f "$artifact/seed.iso" ] || die "artefato incompleto: falta seed.iso"

if [ -z "$accel" ]; then
  case "$(uname -s)" in
    Darwin) accel=hvf ;;
    Linux)
      if [ -r /dev/kvm ] && [ -w /dev/kvm ]; then
        accel=kvm
      else
        accel=tcg
        printf 'redemoinho emulation: aviso: /dev/kvm indisponível; usando TCG (lento)\n' >&2
      fi
      ;;
    MINGW*|MSYS*|CYGWIN*) accel=whpx ;;
    *) accel=tcg ;;
  esac
fi

cmd=("$qemu"
  -name redemoinho-desktop-vm
  -machine q35
  -accel "$accel"
  -m "$memory"
  -smp "$cpus"
  -boot order=c
  -drive "file=$artifact/disk.qcow2,if=virtio,format=qcow2"
  -drive "file=$artifact/seed.iso,media=cdrom,readonly=on"
  -nic "user,model=virtio-net-pci"
  -device virtio-vga)

case "$display" in
  vnc)
    cmd+=(-display "vnc=$vnc")
    ;;
  none)
    cmd+=(-display none)
    ;;
  *)
    cmd+=(-display "$display")
    ;;
esac

if ((spice)); then
  cmd+=(-spice "port=5930,disable-ticketing=on"
    -device virtio-serial-pci
    -chardev spicevmc,id=vdagent,name=vdagent
    -device virtserialport,chardev=vdagent,name=com.redhat.spice.0)
fi

if ((dry_run)); then
  printf '%q ' "${cmd[@]}"
  printf '\n'
  exit 0
fi

command -v "$qemu" >/dev/null 2>&1 \
  || die "QEMU não encontrado: $qemu (instale QEMU ou aponte QEMU=...)"

if [ "$display" = vnc ]; then
  printf 'redemoinho emulation: VNC em %s (display %s)\n' "$vnc" "${vnc##*:}" >&2
elif [ "$display" = none ]; then
  printf 'redemoinho emulation: sem janela (--display none)\n' >&2
fi
exec "${cmd[@]}"
