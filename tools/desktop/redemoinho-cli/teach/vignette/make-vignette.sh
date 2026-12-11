#!/usr/bin/env bash
# Build the dark "Autonomia Tecnologica" OBS vignette.
#
# Inputs:
#   brand/identity/autonomia/svg/logo-horizontal-dark.svg   official dark logo
#   $SOURCE_VIDEO (default ~/Videos/vinheta-autonomia.mp4)   audio only
# Outputs:
#   assets/vignette-at-dark.mp4
#   instance/tools/obs/vignette/morse.m4a
#   instance/tools/obs/vignette/preview.png
#
# The old production footage is read only: no file outside instance/obs is written.
# This is the dark OBS asset, not the old white pipeline.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "${SCRIPT_DIR}/../../../.." && pwd -P)"

SOURCE_VIDEO="${SOURCE_VIDEO:-$HOME/Videos/vinheta-autonomia.mp4}"
LOGO_SVG="${LOGO_SVG:-${REPO_ROOT}/brand/identity/autonomia/svg/logo-horizontal-dark.svg}"
OUTPUT_MP4="${OUTPUT_MP4:-${REPO_ROOT}/assets/vignette-at-dark.mp4}"
MORSE_AUDIO="${MORSE_AUDIO:-${SCRIPT_DIR}/morse.m4a}"
PREVIEW_PNG="${PREVIEW_PNG:-${SCRIPT_DIR}/preview.png}"
BUILD_DIR="${BUILD_DIR:-${SCRIPT_DIR}/build}"

# Encode into the build dir and move into place at the end, so a concurrent scene
# build never reads a half written MP4.
TMP_MP4="${BUILD_DIR}/vignette-at-dark.mp4"
TMP_PNG="${BUILD_DIR}/preview.png"
trap 'rm -f "$TMP_MP4" "$TMP_PNG"' EXIT

# Canvas and timing.
WIDTH=1920
HEIGHT=1080
FPS=30
DURATION=4
LOGO_WIDTH=1400

# Dark purple palette. Edge is near black, center is a soft purple glow.
BG_EDGE="0x0B0714"
BG_CENTER="0x150C24"

# Safety limits for validation: the whole frame must stay dark.
FIRST_FRAME_LUMA_MAX=48
ANY_FRAME_LUMA_MAX=90

msg() { printf '%s\n' "$*" >&2; }
die() { msg "erro: $*"; exit 1; }

usage() {
  cat <<'EOF'
Uso: make-vignette.sh [--help]

Gera a vinheta escura do Autonomia Tecnológica para OBS.

Variáveis de ambiente:
  SOURCE_VIDEO  vídeo de origem para extrair o áudio (somente leitura)
  LOGO_SVG      SVG do logo escuro oficial
  OUTPUT_MP4    caminho do MP4 final
  MORSE_AUDIO   caminho do áudio extraído
  PREVIEW_PNG   caminho da folha de contato
  BUILD_DIR     pasta de artefatos intermediários (PNG do logo)
EOF
}

case "${1:-}" in
  -h|--help) usage; exit 0 ;;
  "") ;;
  *) usage; die "argumento não reconhecido: $1" ;;
esac

for tool in rsvg-convert ffmpeg ffprobe; do
  command -v "$tool" >/dev/null 2>&1 || die "ferramenta ausente: $tool"
done

[ -f "$LOGO_SVG" ] || die "logo não encontrado: $LOGO_SVG"
mkdir -p "$BUILD_DIR" "$(dirname -- "$OUTPUT_MP4")" "$(dirname -- "$MORSE_AUDIO")"

rm -f "${BUILD_DIR:?}/logo-dark.png"

# 1. Dark logo, transparent background, at a size that leaves a calm margin.
msg "renderizando logo escuro em PNG transparente"
rsvg-convert --width="$LOGO_WIDTH" --output="${BUILD_DIR}/logo-dark.png" "$LOGO_SVG"
[ -s "${BUILD_DIR}/logo-dark.png" ] || die "falha ao renderizar o logo"

# 2. Reuse the Morse audio of the old vignette. Extraction is a read of the source
#    file; if it is missing or unreadable, synthesize a quiet equivalent instead.
audio_duration() {
  ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 "$1" 2>/dev/null || echo 0
}

audio_is_usable() {
  [ -s "$1" ] || return 1
  local dur codec
  dur="$(audio_duration "$1")"
  codec="$(ffprobe -v error -select_streams a:0 -show_entries stream=codec_name -of default=nw=1:nk=1 "$1" 2>/dev/null || true)"
  [ "$codec" = "aac" ] || return 1
  awk -v d="$dur" -v want="$DURATION" 'BEGIN { exit !(d >= want - 0.05) }'
}

synthesize_audio() {
  # Quiet 620 Hz keying pattern, 4 s, faded at both ends. Keeps the asset usable
  # without the source video and stays far below a startling level.
  ffmpeg -v error -y \
    -f lavfi -i "sine=frequency=620:sample_rate=48000:duration=${DURATION}" \
    -af "volume='if(lt(mod(t,0.7),0.12),1.4,0)':eval=frame,afade=t=in:d=0.08,afade=t=out:st=3.7:d=0.3" \
    -ac 2 -c:a aac -b:a 192k "$MORSE_AUDIO"
}

msg "preparando áudio Morse"
if [ -f "$SOURCE_VIDEO" ] && ffmpeg -v error -y -i "$SOURCE_VIDEO" -vn -t "$DURATION" -c:a copy "$MORSE_AUDIO" 2>/dev/null && audio_is_usable "$MORSE_AUDIO"; then
  msg "áudio extraído de ${SOURCE_VIDEO}"
else
  msg "aviso: não foi possível extrair o áudio; gerando áudio sintético equivalente"
  synthesize_audio
  audio_is_usable "$MORSE_AUDIO" || die "falha ao preparar o áudio"
fi

# 3. Compose the video. The logo fades in over 1 s, holds, and fades out over the
#    last second onto the dark background. No white frame is ever generated.
#    The luma dither on the background keeps the very dark radial gradient from
#    showing 8-bit banding after H.264; it is static, so a loop does not shimmer.
msg "compondo ${WIDTH}x${HEIGHT} a ${FPS} fps por ${DURATION} s"
ffmpeg -v error -y \
  -f lavfi -t "$DURATION" -i "gradients=s=${WIDTH}x${HEIGHT}:r=${FPS}:d=${DURATION}:type=radial:c0=${BG_CENTER}:c1=${BG_EDGE}:x0=$((WIDTH / 2)):y0=$((HEIGHT / 2)):speed=0:seed=20261208" \
  -loop 1 -framerate "$FPS" -t "$DURATION" -i "${BUILD_DIR}/logo-dark.png" \
  -i "$MORSE_AUDIO" \
  -filter_complex "\
[1:v]format=rgba,\
fade=t=in:st=0:d=1:alpha=1,\
fade=t=out:st=$((DURATION - 1)):d=1:alpha=1[logo];\
[0:v]noise=c0s=2:c0f=u:c0_seed=20261208[bg];\
[bg][logo]overlay=x=(W-w)/2:y=(H-h)/2:format=auto,\
format=yuv420p[v]" \
  -map "[v]" -map 2:a \
  -r "$FPS" -t "$DURATION" \
  -c:v libx264 -preset slow -crf 16 -profile:v high -level:v 4.0 -pix_fmt yuv420p \
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv \
  -x264-params "colorprim=bt709:transfer=bt709:colormatrix=bt709" \
  -c:a copy \
  -movflags +faststart \
  "$TMP_MP4"

# 4. Contact sheet for review: 0.5 s, 1.5 s, 2.5 s, 3.5 s.
msg "gerando folha de contato"
ffmpeg -v error -y -i "$TMP_MP4" \
  -vf "select='eq(n,15)+eq(n,45)+eq(n,75)+eq(n,105)',scale=960:-1,tile=2x2:padding=6:color=0x1A1030" \
  -frames:v 1 -fps_mode passthrough "$TMP_PNG"

# 5. Validation. Any failure here fails the script.
msg "validando saída"

probe() { ffprobe -v error -select_streams "$1" -show_entries "$2" -of default=nw=1:nk=1 "$TMP_MP4"; }

v_codec="$(probe v:0 stream=codec_name)"
v_width="$(probe v:0 stream=width)"
v_height="$(probe v:0 stream=height)"
v_fps="$(probe v:0 stream=r_frame_rate)"
v_pix="$(probe v:0 stream=pix_fmt)"
a_codec="$(probe a:0 stream=codec_name)"
a_rate="$(probe a:0 stream=sample_rate)"
fmt_dur="$(ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 "$TMP_MP4")"

[ "$v_codec" = "h264" ] || die "codec de vídeo inesperado: $v_codec"
[ "$v_width" = "$WIDTH" ] || die "largura inesperada: $v_width"
[ "$v_height" = "$HEIGHT" ] || die "altura inesperada: $v_height"
[ "$v_fps" = "${FPS}/1" ] || die "taxa de quadros inesperada: $v_fps"
[ "$v_pix" = "yuv420p" ] || die "formato de pixel inesperado: $v_pix"
[ "$a_codec" = "aac" ] || die "codec de áudio inesperado: $a_codec"
[ "$a_rate" = "48000" ] || die "taxa de amostragem inesperada: $a_rate"
awk -v d="$fmt_dur" -v want="$DURATION" 'BEGIN { exit !(d >= want - 0.02 && d <= want + 0.02) }' \
  || die "duração inesperada: $fmt_dur"

# First frame must be dark: this is the flashbang check.
first_luma="$(ffmpeg -v error -ss 0.05 -i "$TMP_MP4" -frames:v 1 \
  -vf "signalstats,metadata=print:file=-" -f null - 2>&1 \
  | awk -F= '/signalstats.YAVG/ { print $2; exit }')"
[ -n "$first_luma" ] || die "não foi possível medir a luminância do primeiro quadro"
awk -v y="$first_luma" -v lim="$FIRST_FRAME_LUMA_MAX" 'BEGIN { exit !(y <= lim) }' \
  || die "primeiro quadro claro demais (YAVG=$first_luma, limite=$FIRST_FRAME_LUMA_MAX)"

# No frame may become bright, even during the logo fade.
max_luma="$(ffmpeg -v error -i "$TMP_MP4" \
  -vf "signalstats,metadata=print:file=-" -f null - 2>&1 \
  | awk -F= '/signalstats.YAVG/ { if ($2 > max) max = $2 } END { print max + 0 }')"
awk -v y="$max_luma" -v lim="$ANY_FRAME_LUMA_MAX" 'BEGIN { exit !(y <= lim) }' \
  || die "quadro claro demais (YAVG máximo=$max_luma, limite=$ANY_FRAME_LUMA_MAX)"

# Full decode must be clean.
decode_log="$(ffmpeg -v error -i "$TMP_MP4" -f null - 2>&1 || true)"
[ -z "$decode_log" ] || die "decodificação com erro: $decode_log"

# faststart: moov must come before mdat.
python3 - "$TMP_MP4" <<'PY' || die "moov não está antes de mdat (faststart ausente)"
import sys

data = open(sys.argv[1], "rb").read(1 << 20)
moov, mdat = data.find(b"moov"), data.find(b"mdat")
if moov < 0 or mdat < 0 or moov > mdat:
    raise SystemExit(1)
PY

mv -f "$TMP_MP4" "$OUTPUT_MP4"
mv -f "$TMP_PNG" "$PREVIEW_PNG"

msg ""
msg "ok: $OUTPUT_MP4"
msg "   ${v_codec} ${v_width}x${v_height} ${v_fps%/*} fps ${v_pix}, ${a_codec} ${a_rate} Hz, ${fmt_dur} s"
msg "   luminância média no primeiro quadro: ${first_luma}"
msg "   luminância média máxima no vídeo: ${max_luma}"
msg "   folha de contato: $PREVIEW_PNG"
