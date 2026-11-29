#!/usr/bin/env bash
# Cria o venv da ferramenta. Uso: ./setup.sh [pasta-do-venv]  (padrão: /mnt/Data/venvs/face-swap)
set -euo pipefail
VENV="${1:-/mnt/Data/venvs/face-swap}"
uv venv --python 3.12 "$VENV"
uv pip install --python "$VENV/bin/python" insightface onnxruntime opencv-python-headless numpy
echo "Pronto. Rode: $VENV/bin/python $(dirname "$0")/face_swap.py --help"
echo "GPU AMD: troque onnxruntime por um build ROCm/MIGraphX; sem ele roda em CPU (lento)."
