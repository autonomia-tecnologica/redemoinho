#!/usr/bin/env bash
# Monta a VM vitrine do desktop Redemoinho para abrir em Windows/macOS.
#
# A imagem base é a cloud image oficial do Arch Linux (x86_64), baixada por
# `curl` e conferida pelo SHA-256 do manifesto. O disco é um overlay qcow2: a
# imagem base nunca é alterada. O cloud-init do seed ISO aplica o que vem de
# `dotfiles/` e de `brand/`, então a identidade é a mesma do desktop.
#
# Nada aqui eleva privilégio: sem sudo, sem mount no host, sem serviço. A VM é
# vitrine, não suporte; não recebe segredo nem dado do host.
#
# Uso:
#   build.sh [--dry-run] [--force] [--out DIR] [--name NOME]
#            [--image-url URL] [--checksum-url URL | --checksum-file ARQUIVO]
#            [--disk-size 20G]
#
# Saída padrão: ${XDG_DATA_HOME:-$HOME/Apps}/redemoinho-desktop-vm. A pasta do
# artefato é autocontida (base.qcow2, disk.qcow2, seed.iso, run.sh, README.md)
# e pode ser copiada para o host Windows/macOS.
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
script_dir=$(cd -- "$(dirname -- "$script")" && pwd -P)
repo_root=$(cd -- "$script_dir/../../../.." && pwd -P)
lib="$script_dir/lib.py"
guest_dir="$script_dir/guest"

name=redemoinho-desktop-vm
out_base=${XDG_DATA_HOME:-$HOME/Apps}
image_url=${DESKTOP_VM_IMAGE_URL:-https://geo.mirror.pkgbuild.com/images/latest/Arch-Linux-x86_64-cloudimg.qcow2}
checksum_url=""
checksum_file=""
disk_size=20G
force=0
dry_run=0
work=""
artifact=""

usage() {
  sed -n '2,/^set -euo pipefail/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'
}

die() {
  printf 'redemoinho emulation: erro: %s\n' "$*" >&2
  exit 1
}

say() {
  printf 'redemoinho emulation: %s\n' "$*" >&2
}

need() {
  command -v "$1" >/dev/null 2>&1 || die "falta '$1' no PATH ($2)"
}

cleanup() {
  if [ -n "$work" ] && [ -d "$work" ]; then
    rm -rf -- "$work"
  fi
}

while (($#)); do
  case "$1" in
    --dry-run) dry_run=1 ;;
    --force) force=1 ;;
    --out)
      shift
      (($#)) || die "--out precisa de um diretório"
      out_base=$1
      ;;
    --name)
      shift
      (($#)) || die "--name precisa de um nome"
      name=$1
      ;;
    --image-url)
      shift
      (($#)) || die "--image-url precisa de uma URL"
      image_url=$1
      ;;
    --checksum-url)
      shift
      (($#)) || die "--checksum-url precisa de uma URL"
      checksum_url=$1
      ;;
    --checksum-file)
      shift
      (($#)) || die "--checksum-file precisa de um arquivo"
      checksum_file=$1
      ;;
    --disk-size)
      shift
      (($#)) || die "--disk-size precisa de um tamanho (ex.: 20G)"
      disk_size=$1
      ;;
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

[[ $name =~ ^[a-z0-9][a-z0-9._-]{0,62}$ ]] \
  || die "nome inválido (a-z, 0-9, ponto, hífen; até 63): $name"
[[ $disk_size =~ ^[0-9]{1,3}[GgMm]$ ]] \
  || die "tamanho de disco inválido: $disk_size (ex.: 20G)"
[ -n "$out_base" ] || die "--out vazio"

need python3 "instale Python 3"
[ -f "$repo_root/dotfiles/pkg/arch-base.txt" ] \
  || die "lista de pacotes ausente: $repo_root/dotfiles/pkg/arch-base.txt"
[ -d "$repo_root/dotfiles/home" ] || die "configs ausentes: $repo_root/dotfiles/home"
[ -f "$repo_root/dotfiles/bin/link-configs.sh" ] \
  || die "link-configs.sh ausente em $repo_root/dotfiles/bin"
[ -f "$repo_root/brand/tokens.json" ] || die "identidade ausente: $repo_root/brand/tokens.json"
[ -f "$repo_root/apps/brand-generator/theme/make_theme.py" ] \
  || die "gerador do tema ausente em $repo_root/apps/brand-generator"
[ -f "$guest_dir/user-data.yaml" ] || die "modelo do cloud-init ausente: $guest_dir/user-data.yaml"

out_abs=$(python3 -I "$lib" abspath --path "$out_base")
artifact="$out_abs/$name"
python3 -I "$lib" check-dest --path "$artifact" \
  --root "$repo_root" --home "$HOME" >/dev/null \
  || exit 1

if [ -n "$checksum_file" ]; then
  [ -f "$checksum_file" ] || die "checksum não encontrado: $checksum_file"
  checksum_source=$(cd -- "$(dirname -- "$checksum_file")" && pwd -P)/$(basename -- "$checksum_file")
else
  checksum_source=${checksum_url:-"$image_url.SHA256"}
fi

package_count=$(grep -cvE '^[[:space:]]*(#|$)' "$repo_root/dotfiles/pkg/arch-base.txt" || true)

if ((dry_run)); then
  cat <<EOF
plano da VM Redemoinho (nada será escrito):
  repo:       $repo_root
  destino:    $artifact
  imagem:     $image_url
  checksum:   $checksum_source
  disco:      $disk_size (overlay qcow2; a imagem base não é alterada)
  pacotes:    $package_count de dotfiles/pkg/arch-base.txt
  payload:    brand/, apps/brand-generator/, dotfiles/home/,
              dotfiles/bin/link-configs.sh, dotfiles/pkg/arch-base.txt e guest/ do emulation
  passos:     curl -> sha256 -> qemu-img create -> cloud-init -> tar -> xorriso
  qemu-img:   create -f qcow2 -F qcow2 -b base.qcow2 disk.qcow2 $disk_size
  run:        cd "$artifact" && ./run.sh
  tela:       VNC em 127.0.0.1:5901 (display :1)
nada foi escrito.
EOF
  exit 0
fi

need curl "instale curl"
need qemu-img "instale QEMU"
need xorriso "instale xorriso (pacote libisoburn)"
need tar "instale tar"

if [ -L "$artifact" ]; then
  die "destino é symlink, recusei apagar: $artifact"
fi
if [ -e "$artifact" ] && (( ! force )); then
  die "destino já existe: $artifact (use --force para refazer)"
fi
if [ -e "$artifact" ] \
  && [ ! -f "$artifact/.desktop-vm-artifact" ] \
  && [ -n "$(ls -A "$artifact" 2>/dev/null)" ]; then
  die "destino não foi criado por esta ferramenta: $artifact (recusei apagar; use outro --name)"
fi

trap cleanup EXIT
mkdir -p -- "$out_abs"
work="$out_abs/.$name.build.$$"
mkdir -p -- "$work/seed"
say "montando em $work"

say "baixando a imagem base ($image_url)"
curl --fail --location --silent --show-error --output "$work/base.qcow2" "$image_url" \
  || die "download da imagem falhou"
if [ -n "$checksum_file" ]; then
  manifest=$checksum_source
else
  curl --fail --location --silent --show-error --output "$work/SHA256" "$checksum_source" \
    || die "download do manifesto de checksum falhou"
  manifest="$work/SHA256"
fi
python3 -I "$lib" verify --file "$work/base.qcow2" --manifest "$manifest" || exit 1

say "criando o overlay qcow2 ($disk_size)"
( cd "$work" && qemu-img create -f qcow2 -F qcow2 -b base.qcow2 disk.qcow2 "$disk_size" >/dev/null )

say "gerando o cloud-init ($package_count pacotes)"
python3 -I "$lib" render-user-data \
  --template "$guest_dir/user-data.yaml" \
  --packages "$repo_root/dotfiles/pkg/arch-base.txt" \
  --out "$work/seed/user-data" >/dev/null
cp -- "$guest_dir/meta-data" "$work/seed/meta-data"

say "montando o payload (brand/, apps/brand-generator/, dotfiles/ e glue da VM)"
stage="$work/payload"
mkdir -p -- "$stage/Repos/redemoinho/dotfiles/bin" \
  "$stage/Repos/redemoinho/dotfiles/pkg" \
  "$stage/Repos/redemoinho/apps" "$stage/.desktop-vm"
cp -R -- "$repo_root/brand" "$stage/Repos/redemoinho/brand"
cp -R -- "$repo_root/apps/brand-generator" "$stage/Repos/redemoinho/apps/brand-generator"
cp -R -- "$repo_root/dotfiles/home" "$stage/Repos/redemoinho/dotfiles/home"
cp -- "$repo_root/dotfiles/bin/link-configs.sh" "$stage/Repos/redemoinho/dotfiles/bin/"
cp -- "$repo_root/dotfiles/pkg/arch-base.txt" "$stage/Repos/redemoinho/dotfiles/pkg/"
cp -- "$guest_dir/provision.sh" "$guest_dir/provision-user.sh" "$guest_dir/autologin.conf" \
  "$stage/.desktop-vm/"

# O payload é o desktop, não o estado da máquina: fora cofre, snapshot de
# pacotes, cache do Python e a suíte dos helpers.
rm -rf -- "$stage/Repos/redemoinho/brand/dist"
find "$stage/Repos/redemoinho/apps/brand-generator" -type d -name tests -prune -exec rm -rf {} +
find "$stage" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true

tar -czf "$work/seed/payload.tar.gz" -C "$stage" .

say "gerando o seed ISO (NoCloud/CIDATA)"
( cd "$work/seed" && xorriso -as mkisofs -quiet -volid CIDATA \
  -output "$work/seed.iso" user-data meta-data payload.tar.gz >/dev/null )

cp -- "$script_dir/run.sh" "$work/run.sh"
chmod 0755 "$work/run.sh"
cp -- "$repo_root/docs/tools/redemoinho-emulation.md" "$work/README.md"
printf 'gerado por tools/desktop/redemoinho-cli/emulation/build.sh; pode apagar com --force\n' \
  > "$work/.desktop-vm-artifact"

if [ -e "$artifact" ]; then
  rm -rf -- "$artifact"
fi
mv -- "$work" "$artifact"
work=""

say "pronto: $artifact"
printf 'abra: cd %s && ./run.sh\n' "$artifact" >&2
printf 'tela: VNC em 127.0.0.1:5901 (display :1)\n' >&2
