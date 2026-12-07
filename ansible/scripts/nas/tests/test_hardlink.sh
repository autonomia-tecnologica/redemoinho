#!/usr/bin/env bash
#
# Teste do hardlink do Movie-manager/Series-manager: ansible/scripts/nas/bin/hardlink-check.sh e o
# procedimento em docs/ansible/files/nas.md.
#
# Roda sem NAS, sem root e sem rede. Usa só $HOME/.cache (nada em /tmp), cria e apaga a
# pasta no fim. Confere inode e `nlink` de verdade no filesystem local, o caminho de
# filesystems distintos com um `stat` falso, e exige que o README traga o comando e o
# que olhar no log do import.
#
# Uso: bash ansible/scripts/nas/tests/test_hardlink.sh
set -u

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
script="$here/../bin/hardlink-check.sh"
readme="$here/../../../docs/ansible/files/nas.md"

cache="${XDG_CACHE_HOME:-$HOME/.cache}"
mkdir -p "$cache" || exit 1
base="$(mktemp -d "$cache/hardlink-test.XXXXXX")" || exit 1
trap 'rm -rf "$base"' EXIT

fail=0
say_fail() { echo "FALHOU: $*"; fail=1; }

mkdir -p "$base/download" "$base/media"

# 1. O script aceita duas raízes no mesmo filesystem.
out="$(bash "$script" "$base/download" "$base/media" 2>&1)"
rc=$?
if [[ $rc -ne 0 ]]; then
  say_fail "hardlink-check.sh saiu $rc no mesmo filesystem: $out"
elif ! grep -q '^OK: hardlink' <<<"$out"; then
  say_fail "hardlink-check.sh não confirmou o hardlink: $out"
fi
leftover="$(find "$base/download" "$base/media" -maxdepth 1 -name '.hardlink-probe.*' -print -quit)"
if [[ -n "$leftover" ]]; then
  say_fail "arquivo de prova não foi apagado: $leftover"
fi

# 2. Hardlink criado à mão: mesmo inode e nlink 2 (aceite do item).
printf 'original\n' > "$base/download/original.mkv"
ln -- "$base/download/original.mkv" "$base/media/imported.mkv"
read -r dev_a inode_a nlink_a _ < <(stat -c '%d %i %h %n' "$base/download/original.mkv")
read -r dev_b inode_b nlink_b _ < <(stat -c '%d %i %h %n' "$base/media/imported.mkv")
if [[ "$inode_a" != "$inode_b" ]]; then
  say_fail "inode diferente no hardlink: $inode_a != $inode_b"
fi
if [[ "$nlink_a" -ne 2 || "$nlink_b" -ne 2 ]]; then
  say_fail "nlink esperado 2: $nlink_a e $nlink_b"
fi
if [[ "$dev_a" != "$dev_b" ]]; then
  say_fail "device diferente no hardlink: $dev_a != $dev_b"
fi

# 3. Cópia é o negativo: inode diferente.
cp -- "$base/download/original.mkv" "$base/media/copied.mkv"
inode_c=$(stat -c '%i' "$base/media/copied.mkv")
if [[ "$inode_a" == "$inode_c" ]]; then
  say_fail "cópia ficou com o mesmo inode: $inode_c"
fi

# 4. Raiz inexistente é erro de uso, não passa calado.
out="$(bash "$script" "$base/download" "$base/nao-existe" 2>&1)"
rc=$?
if [[ $rc -ne 2 ]]; then
  say_fail "raiz inexistente devia sair 2, saiu $rc: $out"
elif ! grep -q 'não existe' <<<"$out"; then
  say_fail "raiz inexistente sem mensagem: $out"
fi

# 5. Filesystems distintos: `stat` falso reporta devices diferentes.
mkdir -p "$base/stub"
cat > "$base/stub/stat" <<'EOF'
#!/usr/bin/env bash
case "${@: -1}" in
  */download) echo 1 ;;
  */media) echo 2 ;;
  *) echo "stub stat: caso não previsto" >&2; exit 9 ;;
esac
EOF
chmod +x "$base/stub/stat"
out="$(PATH="$base/stub:$PATH" bash "$script" "$base/download" "$base/media" 2>&1)"
rc=$?
if [[ $rc -ne 1 ]]; then
  say_fail "devices diferentes deviam sair 1, saiu $rc: $out"
elif ! grep -q 'filesystems distintos' <<<"$out"; then
  say_fail "devices diferentes sem mensagem: $out"
fi

# 6. O README registra o procedimento e o comando de uma linha.
for marker in \
  "stat -c '%i %h %n'" \
  '<download_root>' \
  '<media_root>' \
  'hardlink-check.sh' \
  'Hardlinking' \
  'Copying' \
  'nlink'; do
  if ! grep -qF -- "$marker" "$readme"; then
    say_fail "README sem o marcador: $marker"
  fi
done
if ! grep -qF "ssh nas 'bash -s -- <download_root> <media_root>'" "$readme"; then
  say_fail "README sem o comando de uma linha para o NAS"
fi

# 7. O script é shell válido.
if ! bash -n "$script"; then
  say_fail "bash -n em hardlink-check.sh"
fi

if [[ $fail -ne 0 ]]; then
  echo "---"
  echo "hardlink: falhou"
  exit 1
fi
echo "hardlink: ok"
