#!/usr/bin/env bash
# Atalho para create_playlist.py: cria/usa um venv local com ytmusicapi.
# Uso: ./create_playlist.sh spec.json [opções do create_playlist.py]
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="${YT_PLAYLIST_VENV:-$DIR/.venv}"
if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV"
  "$VENV/bin/pip" install -q --upgrade pip
  "$VENV/bin/pip" install -q -r "$DIR/requirements.txt"
fi
exec "$VENV/bin/python" "$DIR/create_playlist.py" "$@"
