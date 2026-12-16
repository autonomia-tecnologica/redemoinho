#!/usr/bin/env bash
# Compatibilidade: o preparador canônico é o do role `api` (API no NAS, arch-135).
# Este caminho antigo da VPS só repassa os argumentos; a VPS não é mais o alvo.
set -euo pipefail

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repo=$(cd -- "$here/../../../../.." && pwd)
exec "$repo/ansible/roles/api/files/prepare-deploy.sh" "$@"
