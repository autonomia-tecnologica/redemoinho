#!/usr/bin/env bash
# setup-gamer.sh - prepara o usuário gamer isolado para o Moonlight.
#
# Mede o estado da máquina e imprime, em ordem, os comandos que a pessoa roda com
# a elevação dela. O script NUNCA chama sudo, nunca cria usuário e nunca escreve
# em disco: criar usuário, mudar a home e instalar unit são decisões da pessoa
# (HARNESS.md, comando administrativo). O que depende de teste na máquina (criar
# o usuário, testar o Moonlight) não é tentado aqui.
#
# Idempotente: o que já está feito não volta no plano. Rodar de novo é seguro.
#
# Uso:
#   setup-gamer.sh            imprime o plano (só o que falta)
#   setup-gamer.sh --check    confere o estado; sai 1 se falta algo
#   setup-gamer.sh --help
#
# Variáveis opcionais, para uma máquina diferente da desktop:
#   GAMER_USER (gamer), ADMIN_USER (desktop), GAMER_HOME, ADMIN_HOME,
#   GAMER_LIBRARY_DIR (/srv/games/steam-library),
#   GAMER_LIBRARY_GROUP (games), GAMER_SESSION_BIN
#   (/usr/local/bin/gamer-session), SYSTEMD_DIR (/etc/systemd/system) e
#   GAMER_SYSTEMD_DIR (<home do gamer>/.config/systemd/user).
#
# O isolamento é de filesystem e de sessão: a home do admin precisa ficar sem
# permissão para outros (0700 ou 0750) e o gamer não pode estar em grupo de
# poder (wheel, docker, libvirt, disk). A biblioteca Steam fica numa pasta
# própria, fora das duas homes, no grupo compartilhado.
set -euo pipefail

gamer_user="${GAMER_USER:-gamer}"
admin_user="${ADMIN_USER:-desktop}"
library_dir="${GAMER_LIBRARY_DIR:-/srv/games/steam-library}"
library_group="${GAMER_LIBRARY_GROUP:-games}"
session_bin="${GAMER_SESSION_BIN:-/usr/local/bin/gamer-session}"
systemd_dir="${SYSTEMD_DIR:-/etc/systemd/system}"

here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"          # ansible/files/trusted-device
trusted_device_files="$(cd "$here/../../files/trusted-device" && pwd)"          # ansible/files/trusted-device
repo="$(cd "$here/../../.." && pwd)"                              # raiz do checkout

usage() {
  cat <<'EOF'
setup-gamer.sh - prepara o usuário gamer isolado para o Moonlight.

Uso:
  setup-gamer.sh            imprime o plano (só o que falta)
  setup-gamer.sh --check    confere o estado; sai 1 se falta algo
  setup-gamer.sh --help

O script não eleva privilégio: imprime os comandos para a pessoa rodar.
EOF
}

case "${1:-}" in
  "") ;;
  --check) check=1 ;;
  --help|-h) usage; exit 0 ;;
  *) echo "setup-gamer: opção desconhecida: $1" >&2; usage >&2; exit 2 ;;
esac
check="${check:-0}"

passwd_field() {  # passwd_field <user> <campo 1..7>; vazio se o usuário não existe
  getent passwd "$1" 2>/dev/null | cut -d: -f"$2" || true
}

gamer_home="${GAMER_HOME:-$(passwd_field "$gamer_user" 6)}"
[[ -n "$gamer_home" ]] || gamer_home="/home/$gamer_user"
admin_home="${ADMIN_HOME:-$(passwd_field "$admin_user" 6)}"
gamer_systemd="${GAMER_SYSTEMD_DIR:-$gamer_home/.config/systemd/user}"

plan=()
warnings=()
ready=1

add_plan() { plan+=("$1"); ready=0; }
warn() { warnings+=("$1"); }

quote() { printf '%q' "$1"; }

# ---------------------------------------------------------------------------
# 1. Usuário e grupos
# ---------------------------------------------------------------------------

required_groups=(video render "$library_group")
privileged_groups=(wheel docker libvirt disk)

# O grupo da biblioteca precisa existir antes do useradd (que já cita o grupo).
if ! getent group "$library_group" >/dev/null 2>&1; then
  add_plan "sudo groupadd $library_group"
fi

gamer_exists=0
if getent passwd "$gamer_user" >/dev/null 2>&1; then
  gamer_exists=1
fi

if (( ! gamer_exists )); then
  groups_csv="$(IFS=,; echo "${required_groups[*]}")"
  add_plan "sudo useradd --create-home --home-dir $(quote "$gamer_home") --shell /usr/bin/bash --groups $groups_csv $(quote "$gamer_user")"
else
  gamer_groups=" $(id -nG "$gamer_user" 2>/dev/null || true) "
  missing_groups=()
  for group in "${required_groups[@]}"; do
    if [[ "$gamer_groups" != *" $group "* ]]; then
      missing_groups+=("$group")
    fi
  done
  if ((${#missing_groups[@]})); then
    add_plan "sudo usermod -aG $(IFS=,; echo "${missing_groups[*]}") $(quote "$gamer_user")"
  fi
  for group in "${privileged_groups[@]}"; do
    if [[ "$gamer_groups" == *" $group "* ]]; then
      add_plan "sudo gpasswd -d $(quote "$gamer_user") $group"
      warn "$gamer_user está no grupo $group: tira o isolamento (a correção está no plano)"
    fi
  done
  if [[ "$gamer_groups" == *" input "* ]]; then
    warn "$gamer_user está no grupo input: consegue ler o teclado físico do $admin_user; o /dev/uinput já vem por uaccess na sessão do VT2"
  fi
  if [[ -n "$(id -gn "$admin_user" 2>/dev/null || true)" ]]; then
    admin_group="$(id -gn "$admin_user")"
    if [[ "$gamer_groups" == *" $admin_group "* ]]; then
      warn "$gamer_user está no grupo primário do $admin_user ($admin_group); a home 0700/0750 já barra o acesso, mas o grupo é desnecessário"
    fi
  fi
fi

# O admin também precisa do grupo da biblioteca para ler o que o gamer gravar
# (dono é o admin, mas os arquivos novos herdam o grupo games do setgid).
admin_groups=" $(id -nG "$admin_user" 2>/dev/null || true) "
if [[ -n "$admin_groups" && "$admin_groups" != *" $library_group "* ]]; then
  add_plan "sudo usermod -aG $library_group $(quote "$admin_user")"
fi

# ---------------------------------------------------------------------------
# 2. Home do admin sem acesso para outros
# ---------------------------------------------------------------------------

if [[ -n "$admin_home" && -d "$admin_home" ]]; then
  mode="$(stat -c %a "$admin_home")"
  if (( (8#$mode & 7) != 0 )); then
    add_plan "sudo chmod o-rwx $(quote "$admin_home")"
    warn "a home do $admin_user tem permissão para outros (modo $mode); o plano tira"
  fi
fi

# ---------------------------------------------------------------------------
# 3. Biblioteca Steam compartilhada (fora das duas homes)
# ---------------------------------------------------------------------------

if [[ ! -d "$library_dir" ]]; then
  add_plan "sudo install -d -m 2775 -o $(quote "$admin_user") -g $library_group $(quote "$library_dir")"
else
  dir_group="$(stat -c %G "$library_dir")"
  dir_mode="$(stat -c %a "$library_dir")"
  if [[ "$dir_group" != "$library_group" ]]; then
    add_plan "sudo chgrp $library_group $(quote "$library_dir")"
  fi
  if (( (8#$dir_mode & 8#2000) == 0 )); then
    add_plan "sudo chmod g+s $(quote "$library_dir")"
  fi
  if (( (8#$dir_mode & 8#0020) == 0 )); then
    add_plan "sudo chmod g+w $(quote "$library_dir")"
  fi
fi

# ---------------------------------------------------------------------------
# 4. Config do Sunshine do gamer (sem credencial; o pareamento fica na home)
# ---------------------------------------------------------------------------

sunshine_dir="$gamer_home/.config/sunshine"
if [[ ! -d "$sunshine_dir" ]]; then
  add_plan "sudo -u $(quote "$gamer_user") install -d -m 0700 $(quote "$sunshine_dir")"
elif [[ "$(stat -c %U "$sunshine_dir")" != "$gamer_user" ]]; then
  add_plan "sudo chown -R $(quote "$gamer_user"):$(quote "$gamer_user") $(quote "$sunshine_dir")"
fi
for file in apps.json sunshine.conf; do
  if [[ ! -f "$sunshine_dir/$file" ]]; then
    add_plan "sudo install -m 0644 -o $(quote "$gamer_user") -g $(quote "$gamer_user") $(quote "$trusted_device_files/etc/sunshine/$file") $(quote "$sunshine_dir/$file")"
  fi
done

# ---------------------------------------------------------------------------
# 5. Units e wrapper
# ---------------------------------------------------------------------------

session_unit_src="$trusted_device_files/systemd/gamer-session.service"
session_unit_dst="$systemd_dir/gamer-session.service"
if [[ ! -f "$session_unit_dst" ]] || ! cmp -s "$session_unit_src" "$session_unit_dst"; then
  add_plan "sudo install -D -m 0644 $(quote "$session_unit_src") $(quote "$session_unit_dst")"
  add_plan "sudo systemctl daemon-reload"
fi

session_src="$repo/dotfiles/home/.local/bin/gamer-session"
if [[ ! -x "$session_bin" ]] || ! cmp -s "$session_src" "$session_bin"; then
  add_plan "sudo install -D -m 0755 $(quote "$session_src") $(quote "$session_bin")"
fi

if [[ ! -d "$gamer_systemd" ]]; then
  add_plan "sudo -u $(quote "$gamer_user") install -d -m 0755 $(quote "$gamer_systemd")"
fi
sunshine_unit_src="$trusted_device_files/systemd/sunshine.service"
sunshine_unit_dst="$gamer_systemd/sunshine.service"
if [[ ! -f "$sunshine_unit_dst" ]] || ! cmp -s "$sunshine_unit_src" "$sunshine_unit_dst"; then
  add_plan "sudo install -m 0644 -o $(quote "$gamer_user") -g $(quote "$gamer_user") $(quote "$sunshine_unit_src") $(quote "$sunshine_unit_dst")"
fi

# A unit do pacote sunshine (alias sunshine.service) não pode competir com a do
# gamer; o mask é um symlink para /dev/null na config do usuário.
if [[ ! -L "$gamer_systemd/app-dev.lizardbyte.app.Sunshine.service" ]]; then
  add_plan "sudo ln -sfn /dev/null $(quote "$gamer_systemd/app-dev.lizardbyte.app.Sunshine.service")"
fi

# Por último, quando wrapper, config e unit já estão no lugar, sobe a sessão.
if ! systemctl is-enabled --quiet gamer-session.service 2>/dev/null; then
  add_plan "sudo systemctl enable --now gamer-session.service"
fi

# ---------------------------------------------------------------------------
# Saída
# ---------------------------------------------------------------------------

for line in "${warnings[@]}"; do
  echo "aviso: $line" >&2
done

if (( ready )); then
  if (( check )); then
    echo "gamer: pronto (usuário, home, biblioteca, config e units)"
  else
    echo "gamer: pronto; nada a fazer"
  fi
  exit 0
fi

if (( check )); then
  for line in "${plan[@]}"; do
    echo "falta: $line" >&2
  done
  exit 1
fi

echo "plano (rode com sudo, na ordem; o gamer nasce sem senha, a sessão sobe pelo systemd):"
number=0
for line in "${plan[@]}"; do
  number=$((number + 1))
  printf '%2d. %s\n' "$number" "$line"
done
echo
echo "depois: entre no VT2 (Ctrl+Alt+F2) e, na primeira vez, defina a senha do Sunshine em https://127.0.0.1:47990"
echo "a biblioteca Steam e o pareamento do Moonlight estão no README do desktop, seção do item 103"
