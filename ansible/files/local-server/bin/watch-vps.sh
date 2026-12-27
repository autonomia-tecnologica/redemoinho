#!/usr/bin/env bash
# Vigia da VPS, no NAS: a cada 2 min, checa se a VPS responde e avisa por fora no ntfy.sh.
#
# Falha = `https://vpn.<dominio>/health` sem 2xx, OU `https://auth.<dominio>/api/health` sem 2xx (o que o app
# de fora vê: o Headscale e o portal de login). Aviso só na troca de estado, e só depois de NEED_FAILS falhas
# seguidas (~4 min):
#   queda:  "VPS fora do ar"  (prioridade alta)
#   volta:  "VPS voltou"      (prioridade padrão)
# Texto sem dado. X-Sequence-ID fixo por evento (vps-down-<epoch da queda>, vps-up-<epoch da volta>). Se o
# envio falhar, o evento fica pendente em STATE_DIR e é reenviado na próxima rodada.
#
# O tópico ntfy.sh fica em ~/.config/ntfy/public-topic (0600, dono admin; cópia do desktop, ansible/files/local-server/README.md).
# Nunca em argv nem impresso: vai para o curl por config em stdin. Estado: $STATE_DIR/state, sem segredo.
#
# Roda pela unit watch-vps.service (usuário nas), que chama `/usr/bin/bash <este arquivo>` (o Syncthing grava
# 0644, então não há exec direto). Não usa sudo.
#
# Uso: watch-vps.sh            (ou --dry-run: roda os checks e mostra o que faria; não publica nem grava estado)
#
# Variáveis (opcionais; os testes apontam para stubs):
#   DOMAIN (obrigatório; vem do EnvironmentFile da unit: instance/hosts/nas/watch-vps.env), CURL, TOPIC_FILE ($HOME/.config/ntfy/public-topic), NTFY_URL (https://ntfy.sh),
#   STATE_DIR (/var/lib/watch-vps), NEED_FAILS (2), NOW (epoch; testes)
set -uo pipefail

: "${DOMAIN:?defina DOMAIN (EnvironmentFile do watch-vps.service; ver docs/ansible/files/local-server.md)}"
: "${CURL:=curl}"
: "${TOPIC_FILE:=$HOME/.config/ntfy/public-topic}"
: "${NTFY_URL:=https://ntfy.sh}"
: "${STATE_DIR:=/var/lib/watch-vps}"
: "${NEED_FAILS:=2}"
: "${NOW:=$(date +%s)}"

dry=0
case "${1:-}" in
  --dry-run) dry=1 ;;
  "") ;;
  -h|--help) awk 'NR==1{next} /^#/{sub(/^# ?/,""); print; next} {exit}' "${BASH_SOURCE[0]}"; exit 0 ;;
  *) echo "watch-vps: opção desconhecida: $1" >&2; exit 2 ;;
esac

why=""

check_vpn() {
  if "$CURL" -fsS --max-time 10 -o /dev/null "https://vpn.$DOMAIN/health"; then
    why="vpn.$DOMAIN/health respondeu 2xx"; return 0
  fi
  why="vpn.$DOMAIN/health não respondeu 2xx"; return 1
}

check_auth() {
  if "$CURL" -fsS --max-time 10 -o /dev/null "https://auth.$DOMAIN/api/health"; then
    why="auth.$DOMAIN/api/health respondeu 2xx"; return 0
  fi
  why="auth.$DOMAIN/api/health não respondeu 2xx"; return 1
}

# Falha se qualquer um dos dois falhar.
raw=ok
why_all=""
for c in check_vpn check_auth; do
  why=""
  if ! "$c"; then raw=fail; fi
  why_all="${why_all:+$why_all; }$why"
done
echo "watch-vps: vps=$raw: $why_all"

estado=ok falhas=0 queda=0 pend="" pend_seq=""
if [[ -f "$STATE_DIR/state" ]]; then
  while IFS='=' read -r k v; do
    case "$k" in
      estado) estado="$v" ;;
      falhas) falhas="$v" ;;
      queda) queda="$v" ;;
      pend) pend="$v" ;;
      pend_seq) pend_seq="$v" ;;
    esac
  done < "$STATE_DIR/state"
fi
[[ "$falhas" =~ ^[0-9]+$ ]] || falhas=0
[[ "$queda" =~ ^[0-9]+$ ]] || queda=0

if [[ "$raw" == fail ]]; then falhas=$((falhas + 1)); else falhas=0; fi

if [[ "$estado" == ok && "$raw" == fail ]] && (( falhas >= NEED_FAILS )); then
  estado=fail; queda=$NOW; pend=down; pend_seq="vps-down-$queda"
elif [[ "$estado" == fail && "$raw" == ok ]]; then
  estado=ok; pend=up; pend_seq="vps-up-$NOW"
fi

publish() {
  local text prio
  case "$pend" in
    down) text="VPS fora do ar"; prio=high ;;
    up)   text="VPS voltou"; prio=default ;;
    *) return 0 ;;
  esac
  if (( dry )); then
    echo "watch-vps: publicaria \"$text\" (seq $pend_seq)"; return 0
  fi
  [[ -r "$TOPIC_FILE" ]] || { echo "watch-vps: sem tópico em $TOPIC_FILE; $text fica pendente" >&2; return 1; }
  local topic
  topic="$(tr -d '\n' < "$TOPIC_FILE")"
  printf 'url = "%s/%s"\n' "$NTFY_URL" "$topic" \
    | "$CURL" -fsS --max-time 10 -K - -H "Priority: $prio" -H "X-Sequence-ID: $pend_seq" \
        -d "$text" -o /dev/null
}

if [[ -n "$pend" ]]; then
  if publish; then
    echo "watch-vps: aviso enviado ($pend_seq)"; pend=""; pend_seq=""
  else
    echo "watch-vps: envio falhou, reenvia na próxima rodada ($pend_seq)" >&2
  fi
fi

if (( ! dry )); then
  install -d -m0700 "$STATE_DIR"
  tmp="$STATE_DIR/state.tmp"
  {
    printf 'estado=%s\n' "$estado"
    printf 'falhas=%s\n' "$falhas"
    printf 'queda=%s\n' "$queda"
    printf 'pend=%s\n' "$pend"
    printf 'pend_seq=%s\n' "$pend_seq"
  } > "$tmp"
  mv -f "$tmp" "$STATE_DIR/state"
fi
exit 0
