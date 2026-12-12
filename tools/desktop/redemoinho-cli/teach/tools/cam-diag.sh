#!/bin/sh
# Diagnóstico cru da placa de captura (sem OBS). Rode fora do sandbox, com o OBS fechado.
D=${1:-/dev/video0}
echo "== quem usa a placa"; fuser -v "$D" 2>&1 | head -5
echo "== sinal HDMI detectado pela placa (dv-timings)"; timeout 5 v4l2-ctl -d "$D" --query-dv-timings 2>&1 | head -8
echo "== formato atual"; timeout 5 v4l2-ctl -d "$D" --get-fmt-video 2>&1 | head -10
for fmt in "MJPG 1920 1080" "YUYV 1280 720" "YUYV 640 480"; do
  set -- $fmt
  echo "== captura $1 ${2}x${3}: 30 quadros"
  timeout 10 v4l2-ctl -d "$D" --set-fmt-video=width=$2,height=$3,pixelformat=$1 --stream-mmap --stream-count=30 --stream-to=/dev/null 2>&1 | tail -4
  echo "   (código de saída: $?; 124 = travou sem quadros)"
done
