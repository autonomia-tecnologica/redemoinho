#!/bin/sh
# Testa a placa direto (sem OBS). Rode fora do sandbox: ! sh <este arquivo>
D=${1:-/dev/video0}
t() { # formato tamanho fps
  n=$(timeout 10 ffmpeg -hide_banner -loglevel error -f v4l2 -input_format "$1" -video_size "$2" -framerate "$3" -i "$D" -t 3 -f null - 2>&1 | head -3)
  f=$(timeout 10 ffmpeg -hide_banner -loglevel info -f v4l2 -input_format "$1" -video_size "$2" -framerate "$3" -i "$D" -t 3 -f null - 2>&1 | grep -o 'frame= *[0-9]*' | tail -1)
  echo "$1 $2 @$3 -> ${f:-sem quadros} ${n:+| erro: $n}"
}
t mjpeg 1920x1080 30
t yuyv422 1920x1080 30
t mjpeg 1280x720 30
t yuyv422 1280x720 30
t yuyv422 640x480 30
echo "--- abrindo o feed (YUYV 720p); feche a janela com q ---"
ffplay -loglevel error -f v4l2 -input_format yuyv422 -video_size 1280x720 -framerate 30 "$D"
