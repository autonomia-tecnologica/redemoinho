#!/usr/bin/env bash
# Uso: snap.sh <stage> <t1,t2,...>   (stage: mao | mesa | mao-recipe | mesa-recipe | curtain | board)
# curtain e board: abre a página, imprime os erros do console e salva o PNG (t = segundos de espera).
# Sobe o servidor, tira um PNG por t em $TMPDIR/snap-<stage>-<t>.png e derruba o servidor,
# tudo no mesmo comando (sandbox de rede).
set -u
STAGE=${1:?stage (mao|mesa)}
TS=${2:?lista de t, ex: 0.2,0.5,0.9}
HERE=$(cd "$(dirname "$0")/.." && pwd)
OUT=${TMPDIR:-/tmp/claude-1000}   # fora do sandbox TMPDIR vem vazio; este caminho é o que a sessão enxerga
case "$STAGE" in mao) PRESET=cards-hand ;; mesa) PRESET=cards-table ;;
  mao-recipe) PRESET="recipe&recipe=mao" ;; mesa-recipe) PRESET="recipe&recipe=mesa" ;; curtain|board|probe) PRESET="" ;; *) echo "stage inválido" >&2; exit 2 ;; esac
export HOME=$OUT/snap-home   # th_config usa ~/.cache; o real pode ser read-only
mkdir -p "$HOME"
STATE=$HOME/.cache/teach-helper/server.json
rm -f "$STATE"
python3 "$HERE/teach_helper.py" serve >"$OUT/snap-server.log" 2>&1 &
SRV=$!
trap 'kill $SRV 2>/dev/null' EXIT
for _ in $(seq 50); do [ -s "$STATE" ] && break; sleep 0.2; done
PORT=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['port'])" "$STATE") || exit 1
for t in ${TS//,/ }; do
  F=$OUT/snap-$STAGE-$t.png
  case "$STAGE" in
    curtain) URL="http://127.0.0.1:$PORT/curtain" ;;
    board) URL="http://127.0.0.1:$PORT/" ;;
    probe) URL="file://$HERE/tools/curtain-probe.html" ;;
    *) URL="http://127.0.0.1:$PORT/anim/stage.html?preset=$PRESET&stage=$STAGE&t=$t" ;;
  esac
  timeout 25 chromium --headless=new --no-sandbox --user-data-dir="$OUT/snap-chrome" --use-angle=swiftshader --enable-unsafe-swiftshader \
    --window-size=1280,720 --virtual-time-budget=4000 --enable-logging=stderr --v=0 --screenshot="$F" \
    $([ "$STAGE" = probe ] && echo --dump-dom) "$URL" >"$OUT/snap-console.log" 2>&1
  [ "$STAGE" = probe ] && sed -n "/<pre id=\"log\">/,/<\/pre>/p" "$OUT/snap-console.log" | cut -c1-200
  grep -a -E "CONSOLE|Uncaught|ERROR:" "$OUT/snap-console.log" | head -20
  echo "$F"
done
