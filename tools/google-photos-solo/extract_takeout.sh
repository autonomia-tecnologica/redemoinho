#!/usr/bin/env bash
# Extrai um ou mais arquivos .tgz do Google Takeout para uma pasta de destino.
# Uso: ./extract_takeout.sh <destino> <arquivo1.tgz> [arquivo2.tgz ...]
# Ex.: ./extract_takeout.sh /home/fulano/TEMP/takeout ~/Downloads/takeout-*.tgz
set -euo pipefail

if [ "$#" -lt 2 ]; then
    echo "uso: $0 <destino> <arquivo1.tgz> [arquivo2.tgz ...]" >&2
    exit 1
fi

DEST="$1"; shift
mkdir -p "$DEST"

for f in "$@"; do
    echo ">> extraindo $f"
    # tar detecta .tar.gz/.tgz sozinho pelo nome; -k evita sobrescrever
    # (Takeout às vezes traz arquivos repetidos entre partes)
    tar -xkf "$f" -C "$DEST"
done

echo ">> pronto. Conteúdo em: $DEST"
echo ">> Próximo passo:"
echo "   source /home/fulano/TEMP/google-photos-solo/venv/bin/activate"
echo "   python3 indexer.py --source $DEST"
