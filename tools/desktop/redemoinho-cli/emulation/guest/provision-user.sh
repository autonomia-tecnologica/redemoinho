#!/usr/bin/env bash
# Roda como redemoinho DENTRO da VM, uma vez, pelo cloud-init.
#
# Liga o que veio de dotfiles/home no $HOME, aplica o tema gerado de brand/ e
# deixa o console entrar no Sway. Se o tema falhar, o Sway sobe com os
# redemoinho-colors.conf que já vieram no payload.
set -euo pipefail

repo="$HOME/Repos/redemoinho"

bash "$repo/dotfiles/bin/link-configs.sh" --force
if ! REDEMOINHO_ROOT="$repo" \
  python3 "$repo/tools/desktop/redemoinho-cli/redemoinho" theme --no-reload; then
  echo "provision-user: o tema não foi aplicado; o Sway usa as cores do payload" >&2
fi
# O make_theme não gera o papel de parede 3840x2160 que o sway-wallpaper lê.
if ! python3 "$repo/apps/brand-generator/desktop/make_wallpaper.py" >/dev/null 2>&1; then
  echo "provision-user: sem papel de parede (swaybg usa a cor de fundo)" >&2
fi

cat > "$HOME/.bash_profile" <<'PROFILE'
# Glue da VM vitrine: o console (tty1) entra direto no Sway.
if [ -z "${SWAYSOCK:-}" ] && [ "$(tty 2>/dev/null)" = /dev/tty1 ]; then
  exec sway
fi
PROFILE
