#!/usr/bin/env bash
#
# Prepara a deploy key read-only do /srv/redemoinho no NAS. Roda como usuário `nas`,
# sem sudo: gera a chave em ~/.ssh se ela não existir e imprime só a chave pública. A privada
# nunca sai do NAS nem entra no repo; o GitHub recebe a pública como deploy key sem escrita.
#
# Uso (do desktop, por ssh):   ssh nas 'bash -s' < ansible/scripts/nas/bin/setup-deploy-key.sh
# Uso (no NAS):                 bash ansible/scripts/nas/bin/setup-deploy-key.sh
# Idempotente: com a chave já criada, não sobrescreve; só reconfere modo e imprime a pública.
#
# Variáveis (opcionais): KEY (~/.ssh/redemoinho_deploy), COMMENT (nas-redemoinho-deploy).
set -euo pipefail

KEY="${KEY:-$HOME/.ssh/redemoinho_deploy}"
COMMENT="${COMMENT:-nas-redemoinho-deploy}"

case "$KEY" in
  "$HOME"/.ssh/*) ;;
  *) echo "setup-deploy-key: KEY precisa ficar em ~/.ssh" >&2; exit 2 ;;
esac

install -d -m 0700 "$HOME/.ssh"
if [[ ! -f "$KEY" ]]; then
  ssh-keygen -q -t ed25519 -N "" -C "$COMMENT" -f "$KEY"
fi
if [[ ! -f "$KEY.pub" ]]; then
  ssh-keygen -y -f "$KEY" >"$KEY.pub"
fi
chmod 0600 "$KEY"
chmod 0644 "$KEY.pub"

echo "Deploy key pronta em $KEY (privada, 0600; fonte única no NAS)."
echo "Adicione a chave pública abaixo em GitHub > Settings > Deploy keys, só leitura (sem Allow write access):"
cat "$KEY.pub"
