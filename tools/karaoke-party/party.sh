#!/bin/bash
# Modo festa do karaokê: da música ao S24, uma por vez, com aviso no celular.
#
#   party.sh "Artista - Título" [url-do-youtube|busca] [idioma]
#
# Pré-requisito: a letra em
#   ~/Repos/ultrastar-chart-generator/input/<Artista - Título> - <idioma> lyrics.txt
# A letra vem da pessoa; este script não a escreve nem a baixa.
#
# Variáveis: ADB_ALVO (IP:porta do Wireless debugging do S24; padrão: o já
# conectado), AUDIO_BUSCA (texto extra da busca; padrão "official audio").
set -u

NOME="${1:?uso: party.sh \"Artista - Título\" [url|busca] [idioma]}"
FONTE="${2:-busca}"
IDIOMA="${3:-en}"

REPO="$HOME/Repos/ultrastar-chart-generator"
INPUT="$REPO/input"
SONGS_APP="/sdcard/Android/data/com.ultrastar.UltraStarPlay/files/Songs"

avisa() { adb shell cmd notification post -t Karaoke "t$RANDOM" "$1" >/dev/null 2>&1; }
falha() { echo "ERRO: $1"; avisa "ERRO em $NOME: $1"; exit 1; }

conecta() {
  adb devices | grep -q "device$" && return 0
  [ -n "${ADB_ALVO:-}" ] && adb connect "$ADB_ALVO" >/dev/null 2>&1
  adb devices | grep -q "device$"
}

LETRA="$INPUT/$NOME - $IDIOMA lyrics.txt"
[ -s "$LETRA" ] || falha "falta a letra em: $LETRA"
conecta || falha "S24 não conectado (ligue o Wireless debugging e passe ADB_ALVO=IP:porta)"

# 1. áudio e capa
if [ "$FONTE" = "busca" ]; then
  FONTE="ytsearch1:$NOME ${AUDIO_BUSCA:-official audio}"
elif [[ "$FONTE" != http* ]]; then
  FONTE="ytsearch1:$FONTE"
fi
rm -f "$INPUT/$NOME - full track."* "$INPUT/$NOME - cover."*
yt-dlp --no-playlist -x --audio-format mp3 --audio-quality 0 \
  --write-thumbnail --convert-thumbnails jpg \
  -o "$INPUT/$NOME - full track.%(ext)s" "$FONTE" >/dev/null 2>&1 \
  || falha "download do áudio"
mv "$INPUT/$NOME - full track.jpg" "$INPUT/$NOME - cover.jpg" 2>/dev/null
[ -s "$INPUT/$NOME - full track.mp3" ] || falha "áudio não baixou"

# 2. chart
rm -rf "$REPO/output/.mfa_work/"*"$(echo "$NOME" | tr ' ' '_')"* "$REPO/output/$NOME"*
source "$(conda info --base)/etc/profile.d/conda.sh" && conda activate audio-processor
export ALIGNER="${ALIGNER:-ctc}"   # CTC alinha canto melhor que o MFA (24/10/2026)
( cd "$REPO" && python app.py "$NOME" ) > "${TMPDIR:-/tmp}/festa-$$.log" 2>&1 \
  || falha "geração do chart (log em ${TMPDIR:-/tmp}/festa-$$.log)"
[ -s "$REPO/output/$NOME/$NOME.txt" ] || falha "chart sem .txt"

# 3. celular: troca só a pasta desta música; nunca mexe no resto da biblioteca
conecta || falha "S24 caiu antes de copiar"
adb shell rm -rf "$SONGS_APP/$NOME"
adb push "$REPO/output/$NOME" "$SONGS_APP/" >/dev/null || falha "adb push"
avisa "$NOME copiada. Reinicie o UltraStar Play."
echo "PRONTO: $NOME"
