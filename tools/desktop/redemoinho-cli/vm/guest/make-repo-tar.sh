#!/usr/bin/env bash
# Gera o repo.tar.gz curado que vai para a pasta shared da VM (roda no host, sem root).
#
# Uso:
#   bash tools/desktop/redemoinho-cli/vm/guest/make-repo-tar.sh --out "$(redemoinho vm shared arch)/repo.tar.gz"
#   bash tools/desktop/redemoinho-cli/vm/guest/make-repo-tar.sh --check    # só confere, não grava
#   bash tools/desktop/redemoinho-cli/vm/guest/make-repo-tar.sh --list     # lista o que entraria
#
# Opções:
#   --repo DIR   repo do Redemoinho (padrão: detectado pelo próprio script)
#   --out FILE   tarball de saída (obrigatório, salvo --check/--list; aceita ~/...)
#   --check      valida o conteúdo e sai sem gravar
#   --list       imprime os arquivos do tarball e sai sem gravar
#   -h, --help   esta ajuda
#
# O tarball leva só o necessário ao provision-sway.sh no guest: brand/, dotfiles/home/.config/,
# dotfiles/home/.local/bin/, dotfiles/pkg/, Makefile, README.md (se houver) e
# tools/desktop/redemoinho-cli/vm/guest/. Fora sempre: .git, segredos (secrets.enc.yaml, .sops.yaml), .venv,
# __pycache__, node_modules, caches, brand/dist (regenerado no guest) e mídia grande.
# O script falha se um segredo estiver dentro dos caminhos curados ou se algum arquivo passar
# de 20 MiB; nada de rede.
set -euo pipefail
umask 077

here="$(cd "$(dirname "$(readlink -f -- "${BASH_SOURCE[0]}")")" && pwd)"
repo="$(cd "$here/../../../../.." && pwd)"
out=""
check_only=0
list_only=0

readonly MAX_FILE_BYTES=$((20 * 1024 * 1024))
readonly MAX_TAR_KB=$((50 * 1024))

die() { printf 'make-repo-tar: erro: %s\n' "$*" >&2; exit 1; }
say() { printf 'make-repo-tar: %s\n' "$*" >&2; }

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
    --out)
      (( $# >= 2 )) || die "falta valor para --out"
      out="$2"
      shift 2
      ;;
    --check) check_only=1; shift ;;
    --list) list_only=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "opção desconhecida: $1 (veja --help)" ;;
  esac
done

[[ -d "$repo" ]] || die "repo não existe: $repo"
repo="$(readlink -f -- "$repo")"

# Caminhos curados: o que o provision-sway.sh precisa para rodar no guest.
paths=(brand apps/brand-generator dotfiles/home/.config dotfiles/home/.local/bin dotfiles/pkg Makefile
       tools/desktop/redemoinho-cli/vm/guest)
# Helpers que moram na instância (redemoinho-theme, redemoinho-vm-icon): o guest os usa no
# provisionamento, e a instância é privada mas não é segredo. Sem ela, o tarball segue.
if [[ -d "$repo/instance/dotfiles/home/.local/bin" ]]; then
  paths+=(instance/dotfiles/home/.local/bin)
fi
if [[ -f "$repo/README.md" ]]; then
  paths+=(README.md)
fi
for rel in "${paths[@]}"; do
  [[ -e "$repo/$rel" ]] || die "falta $rel no repo: $repo"
done
for rel in brand/tokens.json apps/brand-generator/theme/make_theme.py \
           dotfiles/home/.config/sway \
           tools/desktop/redemoinho-cli/vm/guest/provision-sway.sh tools/desktop/redemoinho-cli/vm/guest/install-arch.sh; do
  [[ -e "$repo/$rel" ]] || die "repo sem $rel; não é o Redemoinho?"
done

# Segredo no caminho curado é erro (mesmo que o tar fosse excluir): o repo não deve ter
# segredo dentro das pastas de desktop. Caches, ao contrário, são só excluídos em silêncio.
scan=()
for rel in "${paths[@]}"; do
  scan+=("$repo/$rel")
done
while IFS= read -r -d '' found; do
  case "$found" in
    */secrets.enc.yaml|*/.sops.yaml|*.sops.yaml|*/.git|*/.git/*)
      die "caminho proibido no repositório: ${found#"$repo"/}" ;;
  esac
done < <(find "${scan[@]}" \( -name '.git' -o -name 'secrets.enc.yaml' \
           -o -name '.sops.yaml' -o -name '*.sops.yaml' \) -print0 2>/dev/null)

big="$(find "${scan[@]}" -type f -size +"$((MAX_FILE_BYTES / 1024 / 1024))"M -print -quit 2>/dev/null || true)"
[[ -z "$big" ]] || die "arquivo grande demais (> 20 MiB): ${big#"$repo"/}"

tmpdir="$(mktemp -d "${TMPDIR:-/tmp}/redemoinho-repo.XXXXXX")"
trap 'rm -rf -- "$tmpdir"' EXIT
tarball="$tmpdir/repo.tar.gz"

# Exclusões de defesa em profundidade: o mesmo que a checagem acima, mais caches/venvs.
tar -C "$repo" \
  --exclude='.git' --exclude='.git/*' \
  --exclude='secrets.enc.yaml' --exclude='.sops.yaml' --exclude='*.sops.yaml' \
  --exclude='.venv' --exclude='venv' --exclude='__pycache__' --exclude='*.pyc' \
  --exclude='node_modules' --exclude='.cache' --exclude='*.cache' \
  --exclude='brand/dist' --exclude='brand/dist/*' \
  -czf "$tarball" "${paths[@]}"

members="$tmpdir/members"
tar -tzf "$tarball" > "$members"

# Confere o que realmente entrou no tarball.
if grep -Eq '(^|/)(\.git|secrets\.enc\.yaml|\.sops\.yaml)(/|$)|\.sops\.yaml$' "$members"; then
  bad="$(grep -Em1 '(^|/)(\.git|secrets\.enc\.yaml|\.sops\.yaml)(/|$)|\.sops\.yaml$' "$members")"
  die "segredo ou VCS entrou no tarball: $bad"
fi
if grep -Eq '(^|/)(__pycache__|\.venv|venv|node_modules|\.cache)(/|$)|\.pyc$|^brand/dist/' "$members"; then
  bad="$(grep -Em1 '(^|/)(__pycache__|\.venv|venv|node_modules|\.cache)(/|$)|\.pyc$|^brand/dist/' "$members")"
  die "cache/build entrou no tarball: $bad"
fi
big_member="$(tar -tvzf "$tarball" | awk -v max="$MAX_FILE_BYTES" '$3 > max {print $6; exit}')"
[[ -z "$big_member" ]] || die "arquivo grande demais no tarball (> 20 MiB): $big_member"
size_kb="$(du -k -- "$tarball" | awk '{print $1}')"
(( size_kb <= MAX_TAR_KB )) || die "tarball grande demais (${size_kb} KB, máximo ${MAX_TAR_KB} KB)"

# Material de segredo no conteúdo (chave privada PEM/SSH, bloco do sops). Nunca imprime o valor.
tree="$tmpdir/tree"
mkdir -p -- "$tree"
tar -xzf "$tarball" -C "$tree" --no-same-owner
if grep -rIlE 'BEGIN [A-Z0-9 ]*PRIVATE KEY|ENC\[AES256_GCM' -- "$tree" >/dev/null 2>&1; then
  hit="$(grep -rIlE 'BEGIN [A-Z0-9 ]*PRIVATE KEY|ENC\[AES256_GCM' -- "$tree" | head -n 1)"
  die "material de segredo no tarball: ${hit#"$tree"/}"
fi

count="$(grep -vc '/$' "$members" || true)"
say "ok: $count arquivos, ${size_kb} KB, sem segredo"

if (( list_only )); then
  cat "$members"
  exit 0
fi
if (( check_only )); then
  say "check: nada foi gravado"
  exit 0
fi

[[ -n "$out" ]] || die "--out obrigatório (ex.: --out \"\$(redemoinho vm shared arch)/repo.tar.gz\")"
case "$out" in
  "~") die "--out precisa de um nome de arquivo, não só ~" ;;
  "~/"*) out="$HOME/${out#\~/}" ;;
  /*) ;;
  *) out="$PWD/$out" ;;
esac
[[ "$out" != *,* ]] || die "vírgula no caminho de saída: recuso"
case "/$out/" in
  *"/../"*) die "'..' no caminho de saída: recuso" ;;
esac
outdir="$(dirname -- "$out")"
[[ -d "$outdir" ]] || die "pasta de saída não existe: $outdir"
[[ -w "$outdir" ]] || die "sem permissão de escrita em $outdir"
[[ ! -e "$out" || -f "$out" ]] || die "destino não é arquivo: $out"

cp -- "$tarball" "$out"
say "gravado: $out"
