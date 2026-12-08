#!/usr/bin/env bash
#
# Migra o clone /srv/redemoinho do bare antigo para o repo público, uma vez, no NAS.
# Roda como usuário `admin`, sem sudo. O repo é público, então o clone usa HTTPS anônimo, sem
# deploy key e sem core.sshCommand. O histórico público foi reescrito, então o clone antigo não
# faz fast-forward para o `main` público: este script confere que está tudo limpo, busca o público
# e faz um `reset --hard` único para o commit dele. Não é o deploy do dia a dia: depois desta
# migração, o caminho normal é `redemoinho deploy nas` (ou o legado `deploy.py --apply`).
#
# Uso (do desktop): ssh nas 'bash -s' < ansible/scripts/nas/bin/migrate-public-remote.sh
# Uso (no NAS):      bash ansible/scripts/nas/bin/migrate-public-remote.sh
#
# Variáveis: CLONE (/srv/redemoinho), REMOTE (repo público HTTPS), BRANCH (main).
set -euo pipefail

CLONE="${CLONE:-/srv/redemoinho}"
REMOTE="${REMOTE:-https://github.com/org-exemplo/redemoinho.git}"
BRANCH="${BRANCH:-main}"

die() { echo "migrate-public-remote: $*" >&2; exit 1; }

[[ -d "$CLONE/.git" ]] || die "sem clone git em $CLONE"
[[ -z "$(git -C "$CLONE" status --porcelain)" ]] || die "clone sujo em $CLONE; resolva antes"
current="$(git -C "$CLONE" rev-parse --abbrev-ref HEAD)"
[[ "$current" == "$BRANCH" ]] || die "clone em $current, esperado $BRANCH"

git ls-remote --exit-code "$REMOTE" "refs/heads/$BRANCH" >/dev/null \
  || die "sem acesso a $REMOTE ($BRANCH); confira a URL e a rede"

old="$(git -C "$CLONE" rev-parse --short HEAD)"
git -C "$CLONE" fetch --quiet --no-tags "$REMOTE" "$BRANCH" \
  || die "fetch de $REMOTE falhou"
git -C "$CLONE" remote set-url origin "$REMOTE"
git -C "$CLONE" config --unset core.sshCommand 2>/dev/null || true
git -C "$CLONE" reset --hard --quiet FETCH_HEAD
new="$(git -C "$CLONE" rev-parse --short HEAD)"
echo "migrate-public-remote: $CLONE $old -> $new (origin: $REMOTE)"
