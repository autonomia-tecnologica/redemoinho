#!/usr/bin/env bash
#
# Migra o clone /srv/redemoinho do bare antigo para o repo público, uma vez, no NAS.
# Roda como usuário `nas`, sem sudo. O histórico público foi reescrito, então o clone antigo não
# faz fast-forward para o `main` público: este script confere que está tudo limpo, busca o público
# e faz um `reset --hard` único para o commit dele. Não é o deploy do dia a dia: depois desta
# migração, o caminho normal é `python3 ansible/scripts/nas/deploy.py --apply` no desktop.
#
# Uso (do desktop): ssh nas 'bash -s' < ansible/scripts/nas/bin/migrate-public-remote.sh
# Uso (no NAS):      bash ansible/scripts/nas/bin/migrate-public-remote.sh
#
# Variáveis: CLONE (/srv/redemoinho), REMOTE (repo público), KEY (~/.ssh/redemoinho_deploy),
# BRANCH (main). A chave privada não é lida nem impressa; só o caminho entra no core.sshCommand.
set -euo pipefail

CLONE="${CLONE:-/srv/redemoinho}"
REMOTE="${REMOTE:-git@github.com:org-exemplo/redemoinho.git}"
KEY="${KEY:-$HOME/.ssh/redemoinho_deploy}"
BRANCH="${BRANCH:-main}"

die() { echo "migrate-public-remote: $*" >&2; exit 1; }

[[ -d "$CLONE/.git" ]] || die "sem clone git em $CLONE"
[[ -f "$KEY" ]] || die "deploy key ausente em $KEY (rode setup-deploy-key.sh)"
[[ -z "$(git -C "$CLONE" status --porcelain)" ]] || die "clone sujo em $CLONE; resolva antes"
current="$(git -C "$CLONE" rev-parse --abbrev-ref HEAD)"
[[ "$current" == "$BRANCH" ]] || die "clone em $current, esperado $BRANCH"

SSH_COMMAND="ssh -i $KEY -o IdentitiesOnly=yes"
GIT_SSH_COMMAND="$SSH_COMMAND" git ls-remote --exit-code "$REMOTE" "refs/heads/$BRANCH" >/dev/null \
  || die "sem acesso a $REMOTE ($BRANCH); confira a deploy key e o known_hosts"

old="$(git -C "$CLONE" rev-parse --short HEAD)"
GIT_SSH_COMMAND="$SSH_COMMAND" git -C "$CLONE" fetch --quiet --no-tags "$REMOTE" "$BRANCH" \
  || die "fetch de $REMOTE falhou"
git -C "$CLONE" remote set-url origin "$REMOTE"
git -C "$CLONE" config core.sshCommand "$SSH_COMMAND"
git -C "$CLONE" reset --hard --quiet FETCH_HEAD
new="$(git -C "$CLONE" rev-parse --short HEAD)"
echo "migrate-public-remote: $CLONE $old -> $new (origin: $REMOTE)"
