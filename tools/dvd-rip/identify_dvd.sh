#!/usr/bin/env bash
# Atalho para identify_dvd.py: cria/usa um venv local com shazamio.
# Uso: ./identify_dvd.sh /dev/sr0 [opções do identify_dvd.py]
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="${DVD_ID_VENV:-$DIR/.venv}"
if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV"
  "$VENV/bin/pip" install -q --upgrade pip
  "$VENV/bin/pip" install -q -r "$DIR/requirements.txt"
fi
exec "$VENV/bin/python" "$DIR/identify_dvd.py" "$@"
