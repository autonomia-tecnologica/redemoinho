#!/usr/bin/env bash
#
# Confere se a raiz de download e a raiz de mídia estão no mesmo filesystem e aceitam
# hardlink. Cria um arquivo de prova na raiz de download, faz o hardlink na
# raiz de mídia, compara `stat` e apaga os dois. Não lê nem altera a biblioteca.
#
# Uso (do desktop, por ssh, sem depender do clone do NAS):
#   ssh nas 'bash -s -- <download_root> <media_root>' < ansible/scripts/nas/bin/hardlink-check.sh
# Uso (no NAS):
#   bash ansible/scripts/nas/bin/hardlink-check.sh <download_root> <media_root>
#
# Sai 0 quando as duas raízes estão no mesmo device e o hardlink tem o mesmo inode com
# `nlink` 2; 1 quando são filesystems distintos ou o `ln` falha; 2 em erro de uso.
set -u

usage() {
  echo "uso: $0 <download_root> <media_root>" >&2
}

if [[ $# -ne 2 ]]; then
  usage
  exit 2
fi

download_root=$1
media_root=$2
for dir in "$download_root" "$media_root"; do
  if [[ ! -d "$dir" ]]; then
    echo "ERRO: diretório não existe: $dir" >&2
    exit 2
  fi
done

download_dev=$(stat -c '%d' -- "$download_root") || exit 2
media_dev=$(stat -c '%d' -- "$media_root") || exit 2
printf 'device: download=%s mídia=%s\n' "$download_dev" "$media_dev"

if [[ "$download_dev" != "$media_dev" ]]; then
  echo "DIFERENTE: raízes em filesystems distintos, hardlink não é possível" >&2
  exit 1
fi

probe="$download_root/.hardlink-probe.$$"
linked="$media_root/.hardlink-probe.$$"
cleanup() { rm -f -- "$probe" "$linked"; }
trap cleanup EXIT INT TERM

if ! printf 'probe\n' > "$probe"; then
  echo "ERRO: não escreveu em $download_root (permissão?)" >&2
  exit 2
fi
if ! ln -- "$probe" "$linked"; then
  echo "FALHOU: ln recusou o hardlink entre $download_root e $media_root" >&2
  exit 1
fi

stat -c '%d %i %h %n' -- "$probe" "$linked"
probe_inode=$(stat -c '%i' -- "$probe")
linked_inode=$(stat -c '%i' -- "$linked")
probe_nlink=$(stat -c '%h' -- "$probe")

if [[ "$probe_inode" != "$linked_inode" ]]; then
  echo "FALHOU: inodes diferentes, o segundo nome é cópia" >&2
  exit 1
fi
if [[ "$probe_nlink" -lt 2 ]]; then
  echo "FALHOU: nlink $probe_nlink, esperado 2" >&2
  exit 1
fi

echo "OK: hardlink no mesmo filesystem (inode $probe_inode, nlink $probe_nlink)"
