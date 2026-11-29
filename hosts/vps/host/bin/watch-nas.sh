#!/usr/bin/env bash
# Vigia do NAS, na VPS (): a cada 2 min, checa se o NAS está no ar e avisa por fora no ntfy.sh.
#
# Falha = o nó tag:homenas offline (ou ausente) no `headscale nodes list -o json`, OU sem resposta a
# `tailscale ping -c 2`. Aviso só na troca de estado, e só depois de NEED_FAILS falhas seguidas (~4 min):
#   queda:  "NAS fora do ar"  (prioridade alta)
#   volta:  "NAS voltou"      (prioridade padrão)
# O texto não tem dado nenhum: é só o aviso. X-Sequence-ID fixo por evento (nas-down-<epoch da queda>,
# nas-up-<epoch da volta>) para o app deduplicar. Se o envio falhar, o evento fica pendente em STATE_DIR e
# é reenviado na próxima rodada.
#
# O tópico ntfy.sh vem do systemd (LoadCredential, arquivo root 0600 em /etc/infra/secrets/alerts/public-topic):
# nunca em argv nem impresso (vai para o curl por config em stdin). Estado: $STATE_DIR/state, sem segredo.
#
# Roda pela unit watch-nas.service (usuário watch-nas, sem privilégio), que chama `/usr/bin/bash <este arquivo>`.
# Os dois comandos com privilégio (headscale e tailscale) passam por sudo, e o sudoers só libera as linhas exatas
# de host/sudoers.d/watch-nas.
#
# Uso: watch-nas.sh            (ou --dry-run: roda os checks e mostra o que faria; não publica nem grava estado)
#
# Variáveis (opcionais; os testes apontam para stubs):
#   DOMAIN (example.org), NAS_IP (192.0.2.10), HEADSCALE_CMD, TS_CMD, CURL, JQ,
#   TOPIC_FILE ($CREDENTIALS_DIRECTORY/public-topic), NTFY_URL (https://ntfy.sh),
#   STATE_DIR (/var/lib/watch-nas), NEED_FAILS (2), NOW (epoch; testes)
set -uo pipefail

: "${DOMAIN:=example.org}"
: "${NAS_IP:=192.0.2.10}"
: "${HEADSCALE_CMD:=sudo -n /usr/bin/docker exec headscale headscale}"
: "${TS_CMD:=sudo -n /usr/bin/tailscale}"
: "${CURL:=curl}"
: "${JQ:=jq}"
: "${TOPIC_FILE:=${CREDENTIALS_DIRECTORY:-/nonexistent}/public-topic}"
: "${NTFY_URL:=https://ntfy.sh}"
: "${STATE_DIR:=/var/lib/watch-nas}"
: "${NEED_FAILS:=2}"
: "${NOW:=$(date +%s)}"

dry=0
case "${1:-}" in
  --dry-run) dry=1 ;;
  "") ;;
  -h|--help) awk 'NR==1{next} /^#/{sub(/^# ?/,""); print; next} {exit}' "${BASH_SOURCE[0]}"; exit 0 ;;
  *) echo "watch-nas: opção desconhecida: $1" >&2; exit 2 ;;
esac

# Checks: o motivo vai para $why; retorno 0 = NAS no ar, 1 = falha.
why=""

check_node() {
  local nodes online
  nodes="$($HEADSCALE_CMD nodes list -o json 2>/dev/null)" \
    || { why="não consegui listar os nós na VPS"; return 1; }
  online="$(printf '%s' "$nodes" | "$JQ" -r '
      [ .[]
        | select( ((.tags // []) + (.forcedTags // .forced_tags // []) + (.validTags // .valid_tags // []))
                  | index("tag:homenas") )
        | .online ] | if length == 0 then "none" elif any then "yes" else "no" end' 2>/dev/null)" \
    || online="erro"
  case "$online" in
    yes) why="nó tag:homenas online no Headscale"; return 0 ;;
    no) why="nó tag:homenas OFFLINE no Headscale"; return 1 ;;
    none) why="nenhum nó tag:homenas no Headscale"; return 1 ;;
    *) why="não consegui ler a lista de nós (JSON inesperado)"; return 1 ;;
  esac
}

check_ping() {
  if $TS_CMD ping -c 2 --timeout 5s "$NAS_IP" >/dev/null 2>&1; then
    why="tailscale ping ao NAS respondeu"; return 0
  fi
  why="tailscale ping ao NAS ($NAS_IP) sem resposta"; return 1
}

# Falha se qualquer um dos dois falhar (offline no Headscale OU sem ping).
raw=ok
why_all=""
for c in check_node check_ping; do
  why=""
  if ! "$c"; then raw=fail; fi
  why_all="${why_all:+$why_all; }$why"
done
echo "watch-nas: nas=$raw: $why_all"

# Estado anterior (chaves fixas; qualquer outra linha é ignorada).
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
  estado=fail; queda=$NOW; pend=down; pend_seq="nas-down-$queda"
elif [[ "$estado" == fail && "$raw" == ok ]]; then
  estado=ok; pend=up; pend_seq="nas-up-$NOW"
fi

# Envio: título e prioridade pelo evento pendente. Tópico só dentro do curl (stdin).
publish() {
  local text prio
  case "$pend" in
    down) text="NAS fora do ar"; prio=high ;;
    up)   text="NAS voltou"; prio=default ;;
    *) return 0 ;;
  esac
  if (( dry )); then
    echo "watch-nas: publicaria \"$text\" (seq $pend_seq)"; return 0
  fi
  [[ -r "$TOPIC_FILE" ]] || { echo "watch-nas: sem tópico em $TOPIC_FILE; $text fica pendente" >&2; return 1; }
  local topic
  topic="$(tr -d '\n' < "$TOPIC_FILE")"
  printf 'url = "%s/%s"\n' "$NTFY_URL" "$topic" \
    | "$CURL" -fsS --max-time 10 -K - -H "Priority: $prio" -H "X-Sequence-ID: $pend_seq" \
        -d "$text" -o /dev/null
}

if [[ -n "$pend" ]]; then
  if publish; then
    echo "watch-nas: aviso enviado ($pend_seq)"; pend=""; pend_seq=""
  else
    echo "watch-nas: envio falhou, reenvia na próxima rodada ($pend_seq)" >&2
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
