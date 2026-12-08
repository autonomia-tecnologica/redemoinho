#!/usr/bin/env bash
# Provisiona o Sway do Redemoinho dentro do guest Arch Linux base do redemoinho vm.
# Manjaro, EndeavourOS e outros derivados Arch são compatibilidade, não requisito.
#
# Roda como usuário normal DENTRO do guest, nunca no host. O único passo com root é
# `sudo pacman` para instalar os pacotes; as configs são copiadas para $HOME.
#
# Uso:
#   bash tools/desktop/redemoinho-cli/vm/guest/provision-sway.sh             # usa o repo onde o script está
#   bash tools/desktop/redemoinho-cli/vm/guest/provision-sway.sh --repo ~/Repos/redemoinho
#   bash tools/desktop/redemoinho-cli/vm/guest/provision-sway.sh --clone-from nas:/CAMINHO/DO/DISCO-DE-MIDIA/Apps/git/redemoinho.git
#   bash tools/desktop/redemoinho-cli/vm/guest/provision-sway.sh --dry-run   # só mostra o que faria
#
# Opções:
#   --repo PATH        clone do redemoinho já presente no guest (padrão: o repo do script)
#   --clone-from REM   clona o redemoinho desse remote se não houver repo (padrão: NAS)
#   --clone-dir DIR    destino do clone (padrão: ~/Repos/redemoinho)
#   --skip-packages    não chama pacman (configs/tema apenas)
#   --skip-theme       não gera/aplica o tema Luna
#   --autostart        entra no Sway sozinho no tty1 (bloco no ~/.bash_profile do guest)
#   --dry-run          mostra os comandos sem executar
#   -h, --help         esta ajuda
#
# Sem --autostart o ~/.bash_profile não é tocado: o login continua caindo no TTY, para
# ninguém ficar preso fora do sistema se o Sway falhar.
#
# Variáveis: REDEMOINHO_REPO (repo), REDEMOINHO_CLONE_FROM (remote), REDEMOINHO_CLONE_DIR,
# REDEMOINHO_OS_RELEASE (arquivo de teste; padrão /etc/os-release).
#
# O tema é o mesmo do host: brand/tokens.json. Nenhum segredo é copiado; só as pastas
# de desktop listadas abaixo entram em ~/.config.
set -euo pipefail

readonly DEFAULT_CLONE_FROM="nas:/CAMINHO/DO/DISCO-DE-MIDIA/Apps/git/redemoinho.git"
readonly DEFAULT_CLONE_DIR="$HOME/Repos/redemoinho"

repo="${REDEMOINHO_REPO:-}"
clone_from="${REDEMOINHO_CLONE_FROM:-}"
clone_from_set=0
[[ -n "$clone_from" ]] && clone_from_set=1
clone_dir="${REDEMOINHO_CLONE_DIR:-$DEFAULT_CLONE_DIR}"
os_release="${REDEMOINHO_OS_RELEASE:-/etc/os-release}"
dry_run=0
skip_packages=0
skip_theme=0
autostart=0

# Pacotes mínimos do desktop. Os de apoio existem para o Sway e o tema funcionarem
# de verdade no guest: swaybg (papel de parede), swaylock (botão de bloqueio do
# nwg-menu), polkit-gnome (agente do sway conf), librsvg e imagemagick (PNG do
# tema/papel de parede), perl (módulos da Waybar), ttf-hack-nerd e
# ttf-jetbrains-mono (fontes que as configs pedem), papirus-icon-theme (tema de
# ícones Papirus-Dark do gtk settings, com os quatro botões do nwg-menu) e
# python e git.
# O alvo completo do desktop está em dotfiles/pkg/arch-base.txt (pacotes Arch); aqui
# vai o subconjunto necessário ao guest.
readonly base_packages=(
  sway
  waybar
  ghostty
  rofi
  nwg-menu
  yazi
  ttf-jetbrains-mono-nerd
  noto-fonts
  firefox
)
readonly support_packages=(
  swaybg
  swaylock
  polkit-gnome
  librsvg
  imagemagick
  perl
  ttf-hack-nerd
  ttf-jetbrains-mono
  papirus-icon-theme
  python
  git
  # Ferramentas padrão de toda VM (item 215): clipboard SPICE e o agente do QEMU (QGA).
  spice-vdagent
  qemu-guest-agent
  # O agente de usuário do SPICE é X11-only: o launcher espera o XWayland responder
  # com `xset q` antes de subi-lo. Pacote pequeno, garante a sonda no guest.
  xorg-xset
  # Casos do item 206 (popups/menus do toolkit): GTK3 e Qt no guest.
  pavucontrol
  qt5-wayland
  qt6-wayland
  qt6ct
  ark
  okular
  kdenlive
)

# Configs de desktop copiadas do repo. i3blocks entra porque a Waybar lê os scripts
# de memória/CPU/temperatura de ~/.config/i3blocks/scripts.
readonly config_dirs=(
  sway
  waybar
  ghostty
  rofi
  yazi
  gtk-3.0
  gtk-4.0
  i3blocks
  environment.d
)

# Helpers do desktop chamados pelo sway/waybar. Ficam em ~/.local/bin.
readonly local_bins=(
  sway-menu
  redemoinho-theme
  sway-session
  sway-wallpaper
  waybar-disks
  waybar-pwd
  waybar-top
  redemoinho-vm-icon
  ai-agent
)

say() { printf 'guest: %s\n' "$*" >&2; }
die() { printf 'guest: erro: %s\n' "$*" >&2; exit 1; }

usage() {
  sed -n '2,/^set -euo pipefail/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'
}

while (( $# )); do
  case "$1" in
    --repo)
      (( $# >= 2 )) || die "falta valor para --repo"
      repo="$2"
      shift 2
      ;;
    --clone-from)
      (( $# >= 2 )) || die "falta valor para --clone-from"
      clone_from="$2"
      clone_from_set=1
      shift 2
      ;;
    --clone-dir)
      (( $# >= 2 )) || die "falta valor para --clone-dir"
      clone_dir="$2"
      shift 2
      ;;
    --skip-packages) skip_packages=1; shift ;;
    --skip-theme) skip_theme=1; shift ;;
    --autostart) autostart=1; shift ;;
    --dry-run) dry_run=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "opção desconhecida: $1 (veja --help)" ;;
  esac
done

run() {
  if (( dry_run )); then
    printf 'guest: +' >&2
    printf ' %q' "$@" >&2
    printf '\n' >&2
  else
    "$@"
  fi
}

# --------------------------------------------------------------------------- #
# 1) Guest tem de ser Arch Linux base, ou um derivado Arch aceito por
#    compatibilidade. Sem isso, nada de pacman.
# --------------------------------------------------------------------------- #

read_os_field() {
  local key="$1" line value
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%$'\r'}"
    case "$line" in
      "$key="*)
        value="${line#*=}"
        value="${value%\"}"
        value="${value#\"}"
        printf '%s' "$value"
        return 0
        ;;
    esac
  done < "$os_release"
  return 1
}

check_guest_os() {
  [[ -r "$os_release" ]] || die "não li $os_release: rode este script dentro do guest Arch Linux base (derivados Arch são compatibilidade)"
  local id id_like
  id="$(read_os_field ID || true)"
  id_like="$(read_os_field ID_LIKE || true)"
  case "$id" in
    arch|archlinux)
      say "guest Arch Linux base: ID=${id:-?} ID_LIKE=${id_like:-?}"
      return 0
      ;;
  esac
  case " $id $id_like " in
    *" arch "*|*" archlinux "*|*" endeavouros "*|*" manjaro "*)
      say "guest Arch-like (derivado): ID=${id:-?} ID_LIKE=${id_like:-?}; compatibilidade, o alvo é Arch Linux base"
      ;;
    *)
      die "guest não é Arch (ID=${id:-?} ID_LIKE=${id_like:-?}); este provisionamento cobre Arch Linux base (derivados Arch são compatibilidade)"
      ;;
  esac
}

# --------------------------------------------------------------------------- #
# 2) Acha (ou clona) o repo do Redemoinho.
# --------------------------------------------------------------------------- #

valid_repo() {
  [[ -d "$1" && -f "$1/brand/tokens.json" && -d "$1/dotfiles/home/.config/sway" ]]
}

resolve_repo() {
  if [[ -n "$repo" ]]; then
    [[ -d "$repo" ]] || die "repo não existe: $repo"
    repo="$(readlink -f -- "$repo")"
    valid_repo "$repo" || die "não parece o repo do redemoinho (falta brand/tokens.json ou dotfiles/home/.config/sway): $repo"
    return 0
  fi

  local script_dir script_repo
  if (( clone_from_set == 0 )); then
    script_dir="$(cd "$(dirname "$(readlink -f -- "${BASH_SOURCE[0]}")")" && pwd)"
    script_repo="$(cd "$script_dir/../../../../.." && pwd)"
    if valid_repo "$script_repo"; then
      repo="$script_repo"
      say "repo: $repo (detectado pelo script)"
      return 0
    fi

    # Script copiado para fora do repo: usa o clone padrão, se já existir.
    if valid_repo "$DEFAULT_CLONE_DIR"; then
      repo="$(readlink -f -- "$DEFAULT_CLONE_DIR")"
      say "repo: $repo (clone padrão)"
      return 0
    fi
  fi

  [[ -n "$clone_from" ]] || clone_from="$DEFAULT_CLONE_FROM"
  case "$clone_dir" in
    "~") clone_dir="$HOME" ;;
    "~/"*) clone_dir="$HOME/${clone_dir#\~/}" ;;
    /*) ;;
    *) clone_dir="$PWD/$clone_dir" ;;
  esac
  if [[ -e "$clone_dir" ]]; then
    valid_repo "$clone_dir" || die "$clone_dir existe, mas não é o repo do redemoinho"
    repo="$(readlink -f -- "$clone_dir")"
    say "repo: $repo (clone já presente)"
    return 0
  fi

  command -v git >/dev/null 2>&1 || die "falta git para clonar; no guest: sudo pacman -S --needed git"
  run mkdir -p "$(dirname "$clone_dir")"
  say "clone: $clone_from -> $clone_dir"
  run git clone --depth 1 "$clone_from" "$clone_dir"
  if (( dry_run )); then
    say "dry-run: pararia aqui (o clone ainda não existe); use --repo para ver as cópias"
    exit 0
  fi
  repo="$(readlink -f -- "$clone_dir")"
  valid_repo "$repo" || die "o clone em $repo não tem o layout esperado"
}

# --------------------------------------------------------------------------- #
# 3) Pacotes (sudo explícito, só dentro do guest).
# --------------------------------------------------------------------------- #

install_packages() {
  (( skip_packages )) && { say "pacotes: pulados (--skip-packages)"; return 0; }
  if (( ! dry_run )); then
    command -v sudo >/dev/null 2>&1 || die "falta sudo no guest (o pacman precisa de root)"
  fi
  say "pacman: ${base_packages[*]} ${support_packages[*]}"
  run sudo pacman -S --needed --noconfirm "${base_packages[@]}" "${support_packages[@]}"
  # spice-vdagentd e qemu-guest-agent são units estáticos (sem [Install]): um
  # `systemctl enable` só imprimiria "The unit files have no installation config"
  # e não habilitaria nada. Eles sobem quando o device do QEMU aparece — o daemon
  # do SPICE pela regra udev da porta virtio e o QGA pelo canal
  # org.qemu.guest_agent.0 —, então não há serviço a habilitar aqui. O agente de
  # usuário spice-vdagent (clipboard) não tem unit: o launcher
  # redemoinho-sway-guest o inicia sob o XWayland.
  say "serviços: spice-vdagentd e qemu-guest-agent sobem por udev/device (nada a habilitar)"
}

# --------------------------------------------------------------------------- #
# 4) Copia só as configs de desktop do repo; nada de segredo.
# --------------------------------------------------------------------------- #

copy_configs() {
  local name src dst
  for name in "${config_dirs[@]}"; do
    src="$repo/dotfiles/home/.config/$name"
    dst="$HOME/.config/$name"
    [[ -d "$src" ]] || die "falta $src no repo"
    say "config: $name"
    run mkdir -p "$dst"
    run cp -a "$src/." "$dst/"
  done

  run mkdir -p "$HOME/.local/bin"
  for name in "${local_bins[@]}"; do
    src="$repo/dotfiles/home/.local/bin/$name"
    # redemoinho-theme e redemoinho-vm-icon moram na instância; o núcleo é o primeiro caminho.
    if [[ ! -f "$src" && -f "$repo/instance/dotfiles/home/.local/bin/$name" ]]; then
      src="$repo/instance/dotfiles/home/.local/bin/$name"
    fi
    [[ -f "$src" ]] || die "falta $src no repo"
    run install -m 755 "$src" "$HOME/.local/bin/$name"
  done

  # O launcher do guest mora ao lado deste script, não em dotfiles/.
  local launcher
  launcher="$(cd "$(dirname "$(readlink -f -- "${BASH_SOURCE[0]}")")" && pwd)/redemoinho-sway-guest"
  [[ -f "$launcher" ]] || die "falta $launcher"
  run install -m 755 "$launcher" "$HOME/.local/bin/redemoinho-sway-guest"

  # Ghostty lê ~/.config/ghostty/config; o repo versiona config.ghostty.
  if [[ ! -e "$HOME/.config/ghostty/config" ]]; then
    run cp -f "$HOME/.config/ghostty/config.ghostty" "$HOME/.config/ghostty/config"
  fi
}

# --------------------------------------------------------------------------- #
# 5) Ajustes específicos do guest (o repo é do host, não da VM).
# --------------------------------------------------------------------------- #

patch_guest_configs() {
  local sway_conf="$HOME/.config/sway/redemoinho-sway.conf"
  local waybar_conf="$HOME/.config/waybar/config.jsonc"

  # O host tem DP-1/DP-2; o guest tem um output virtual do QEMU.
  if [[ -f "$sway_conf" ]]; then
    run sed -i '/^output DP-[12] /d' "$sway_conf"
    # waybar-top é chamado por execvp: caminho absoluto, sem ~.
    run sed -i "s#/home/[^/]*/\\.local/bin/waybar-top#$HOME/.local/bin/waybar-top#" "$sway_conf"
  fi

  # Sem placa de áudio no QEMU, o módulo pulseaudio da Waybar fica vazio/erro.
  # Sem sensores no guest, o custom/temp também só produz erro.
  if [[ -f "$waybar_conf" ]]; then
    run sed -i '/^[[:space:]]*"pulseaudio",[[:space:]]*$/d' "$waybar_conf"
    run sed -i '/^[[:space:]]*"custom\/temp",[[:space:]]*$/d' "$waybar_conf"
  fi
}

write_guest_sway_conf() {
  local path="$HOME/.config/sway/guest.conf"
  if (( dry_run )); then
    say "escreveria $path (output Virtual-1)"
    return 0
  fi
  mkdir -p "$(dirname "$path")"
  if [[ -f "$path" ]]; then
    say "mantido $path (override do guest já existe)"
  else
    cat > "$path" <<'EOF'
# Overlay do guest QEMU do redemoinho vm. O host usa DP-1/DP-2; a VM expõe um único
# output virtual do virtio-vga, normalmente Virtual-1. Se o nome mudar, veja
# `swaymsg -t get_outputs` e ajuste aqui (este arquivo é do guest, não do repo).
output Virtual-1 resolution 1920x1080 position 0 0
EOF
  fi

  # Inclui o overlay depois do redemoinho-sway.conf para valer como override.
  local entry='include ~/.config/sway/guest.conf'
  if ! grep -qxF "$entry" "$HOME/.config/sway/config" 2>/dev/null; then
    printf '\n# Overlay do guest (output virtual e integração SPICE).\n%s\n' "$entry" \
      >> "$HOME/.config/sway/config"
  fi
}

write_gtk_settings() {
  local version="$1" path
  path="$HOME/.config/gtk-$version.0/settings.ini"
  if (( dry_run )); then
    say "escreveria $path (Adwaita dark, ícones Redemoinho)"
    return 0
  fi
  mkdir -p "$(dirname "$path")"
  cat > "$path" <<'EOF'
[Settings]
gtk-theme-name=Adwaita
gtk-icon-theme-name=Redemoinho
gtk-application-prefer-dark-theme=1
gtk-font-name=Noto Sans 10
EOF
}

# --------------------------------------------------------------------------- #
# 6) Tema Luna: mesmos brand/tokens.json do host.
# --------------------------------------------------------------------------- #

apply_theme() {
  (( skip_theme )) && { say "tema: pulado (--skip-theme)"; return 0; }
  [[ -f "$repo/apps/brand-generator/desktop/install.sh" ]] \
    || die "falta $repo/apps/brand-generator/desktop/install.sh"
  if (( ! dry_run )); then
    [[ -x "$HOME/.local/bin/redemoinho-theme" ]] || die "falta ~/.local/bin/redemoinho-theme"
  fi

  say "tema: ícones Redemoinho"
  if (( dry_run )); then
    printf 'guest: + (cd %q && bash apps/brand-generator/desktop/install.sh)\n' "$repo" >&2
  else
    ( cd "$repo" && bash apps/brand-generator/desktop/install.sh )
  fi

  say "tema: Luna (brand/tokens.json)"
  run env REDEMOINHO_ROOT="$repo" "$HOME/.local/bin/redemoinho-theme" --no-reload

  # O make_theme.py atual gera o papel de parede retrato do tokens.json; o
  # make_wallpaper.py gera o 3840x2160 de desktop que o sway-wallpaper procura.
  say "tema: papel de parede"
  if (( dry_run )); then
    printf 'guest: + (cd %q && python3 apps/brand-generator/desktop/make_wallpaper.py)\n' "$repo" >&2
  elif command -v magick >/dev/null 2>&1 || command -v convert >/dev/null 2>&1; then
    ( cd "$repo" && python3 apps/brand-generator/desktop/make_wallpaper.py >/dev/null ) \
      || say "aviso: não gerei o papel de parede; sigo com o fundo sólido"
  else
    say "aviso: ImageMagick ausente; papel de parede fica no fundo sólido"
  fi

  # sway-wallpaper procura o PNG no clone ou neste fallback; copia para o fallback
  # para o papel de parede funcionar mesmo se o repo estiver em outro caminho.
  local wall="$repo/brand/dist/wallpapers/redemoinho-3840x2160.png"
  if [[ -f "$wall" ]]; then
    run mkdir -p "$HOME/.local/share/wallpapers"
    run cp -f "$wall" "$HOME/.local/share/wallpapers/redemoinho-3840x2160.png"
  else
    # Sem a variante de desktop, usa o que o tema gerou (pode ser o retrato).
    local alt
    alt="$(find "$repo/brand/dist/wallpapers" -maxdepth 1 -type f -name '*.png' -print -quit 2>/dev/null || true)"
    if [[ -n "$alt" ]]; then
      say "aviso: usando $alt como papel de parede"
      run mkdir -p "$HOME/.local/share/wallpapers"
      run cp -f "$alt" "$HOME/.local/share/wallpapers/redemoinho-3840x2160.png"
    else
      say "aviso: nenhum PNG de papel de parede; fica o fundo sólido"
    fi
  fi
}

# --------------------------------------------------------------------------- #
# 7) Entrada automática no tty1, só quando pedida (--autostart).
# --------------------------------------------------------------------------- #

write_autostart() {
  (( autostart )) || { say "autostart: não mexido (use --autostart)"; return 0; }
  local profile="$HOME/.bash_profile" marker="# redemoinho-guest-autostart"
  if (( dry_run )); then
    say "escreveria $profile (entrada automática no tty1)"
    return 0
  fi
  mkdir -p "$(dirname "$profile")"
  if [[ -f "$profile" ]] && grep -qF "$marker" "$profile"; then
    say "autostart: $profile já tem o bloco; mantido"
    return 0
  fi
  {
    printf '\n%s\n' "$marker"
    cat <<'EOF'
# Entra no Sway do guest no tty1. Para tirar, apague o bloco e a marca acima.
if [[ -z ${WAYLAND_DISPLAY:-} && -z ${DISPLAY:-} && "$(tty)" == /dev/tty1 ]]; then
  exec "$HOME/.local/bin/redemoinho-sway-guest"
fi
EOF
  } >> "$profile"
  say "autostart: $profile entra no Sway pelo tty1"
}

# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #

check_guest_os
resolve_repo
install_packages
copy_configs
patch_guest_configs
write_guest_sway_conf
write_gtk_settings 3
write_gtk_settings 4
apply_theme
write_autostart

say "pronto. Do TTY (sem graphical.target), rode: ~/.local/bin/redemoinho-sway-guest"
say "Para reaplicar o tema depois: REDEMOINHO_ROOT=$repo redemoinho-theme --no-reload"
