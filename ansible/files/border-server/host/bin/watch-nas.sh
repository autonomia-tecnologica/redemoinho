#!/usr/bin/env bash
# Vigia do NAS, na VPS: a cada 2 min, checa o heartbeat do NAS e avisa por fora no ntfy.sh.
#
# Critério único: o heartbeat do nó tag:homenas no Headscale (`lastSeen`). Sem heartbeat por mais
# de SIGNAL_MAX segundos (15 min), um único aviso "NAS fora do ar" (prioridade alta); na volta, "NAS voltou".
# O nó offline no Headscale e o `tailscale ping` são diagnóstico do fallback: não geram aviso separado, então
# um blink de rede menor que 15 min (queda de energia) não avisa. Se o Headscale não devolver `lastSeen`, o
# fallback usa nó online + ping com o mesmo limiar de 15 min. Aviso só na troca de estado; X-Sequence-ID fixo
# por evento (nas-down-<epoch da queda>, nas-up-<epoch da volta>) para o app deduplicar. Se o envio falhar, o
# evento fica pendente em STATE_DIR e é reenviado na rodada seguinte.
#
# O tópico ntfy.sh vem do systemd (LoadCredential, arquivo root 0600 em /etc/infra/secrets/alerts/public-topic):
# nunca em argv nem impresso (vai para o curl por config em stdin). Estado: $STATE_DIR/state, sem segredo.
#
# Roda pela unit watch-nas.service (usuário watch-nas, sem privilégio), que chama `/usr/bin/bash <este arquivo>`.
# Os dois comandos com privilégio (headscale e tailscale) passam por sudo, e o sudoers só libera as linhas
# exatas de host/sudoers.d/watch-nas.
#
# Uso: watch-nas.sh            (ou --dry-run: mostra o que faria; não publica nem grava estado)
#
# Variáveis (opcionais; os testes apontam para stubs):
#   LOCAL_SERVER_IP (obrigatório, fornecido pelo ambiente da unit), HEADSCALE_CMD, TS_CMD, CURL, JQ,
#   TOPIC_FILE ($CREDENTIALS_DIRECTORY/public-topic), NTFY_URL (https://ntfy.sh),
#   STATE_DIR (/var/lib/watch-nas), SIGNAL_MAX (900), NOW (epoch; testes)
set -uo pipefail

: "${LOCAL_SERVER_IP:?LOCAL_SERVER_IP precisa vir do ambiente privado da unit}"
: "${HEADSCALE_CMD:=sudo -n /usr/bin/docker exec headscale headscale}"
: "${TS_CMD:=sudo -n /usr/bin/tailscale}"
: "${CURL:=curl}"
: "${JQ:=jq}"
: "${TOPIC_FILE:=${CREDENTIALS_DIRECTORY:-/nonexistent}/public-topic}"
: "${NTFY_URL:=https://ntfy.sh}"
: "${STATE_DIR:=/var/lib/watch-nas}"
: "${SIGNAL_MAX:=900}"
: "${NOW:=$(date +%s)}"

[[ "$NOW" =~ ^[0-9]+$ ]] || NOW="$(date +%s)"
[[ "$SIGNAL_MAX" =~ ^[0-9]+$ ]] || SIGNAL_MAX=900

dry=0
case "${1:-}" in
  --dry-run) dry=1 ;;
  "") ;;
  -h|--help) awk 'NR==1{next} /^#/{sub(/^# ?/,""); print; next} {exit}' "${BASH_SOURCE[0]}"; exit 0 ;;
  *) echo "watch-nas: opção desconhecida: $1" >&2; exit 2 ;;
esac

# Fonte do sinal: heartbeat (lastSeen do nó), fallback (nó online + ping) ou unknown (VPS sem leitura).
# live: 0 = no ar, 1 = fora, 2 = sem informação (não mexe no estado).
signal=unknown
live=2
why=""

nodes=""
if nodes="$($HEADSCALE_CMD nodes list -o json 2>/dev/null)" && [[ -n "$nodes" ]]; then
  last_seen="$(printf '%s' "$nodes" | "$JQ" -r '
      [ .[]
        | select( ((.tags // []) + (.forcedTags // .forced_tags // []) + (.validTags // .valid_tags // []))
                  | index("tag:homenas") ) ]
      | map(.lastSeen // .last_seen // "")
      | map(select(length > 0))
      | if length == 0 then "" else max end' 2>/dev/null)" || last_seen=""

  if [[ -n "$last_seen" ]] && secs="$(date -u -d "$last_seen" +%s 2>/dev/null)" \
      && (( secs > 1000000000 )); then
    signal=heartbeat
    age=$((NOW - secs))
    (( age < 0 )) && age=0
    if (( age > SIGNAL_MAX )); then
      live=1
      why="sem heartbeat há $((age / 60)) min"
    else
      live=0
      why="heartbeat há $((age / 60)) min"
    fi
  else
    # Sem lastSeen (Headscale antigo ou nó sem timestamp): nó online + ping, com o mesmo limiar.
    signal=fallback
    why_all=""

    online="$(printf '%s' "$nodes" | "$JQ" -r '
        [ .[]
          | select( ((.tags // []) + (.forcedTags // .forced_tags // []) + (.validTags // .valid_tags // []))
                    | index("tag:homenas") )
          | .online ] | if length == 0 then "none" elif any then "yes" else "no" end' 2>/dev/null)" \
      || online="erro"
    case "$online" in
      yes) why="nó tag:homenas online no Headscale" ;;
      no) why="nó tag:homenas OFFLINE no Headscale" ;;
      none) why="nenhum nó tag:homenas no Headscale" ;;
      *) why="não consegui ler a lista de nós (JSON inesperado)" ;;
    esac
    why_all="$why"

    ping_ok=0
    if $TS_CMD ping -c 2 --timeout 5s "$LOCAL_SERVER_IP" >/dev/null 2>&1; then
      ping_ok=1
      why="tailscale ping ao NAS respondeu"
    else
      why="tailscale ping ao NAS ($LOCAL_SERVER_IP) sem resposta"
    fi
    why_all="$why_all; $why"

    if [[ "$online" == yes ]] && (( ping_ok )); then
      live=0
    else
      live=1
    fi
    why="$why_all"
  fi
else
  why="não consegui listar os nós na VPS (Headscale indisponível)"
fi

# Estado anterior (chaves fixas; qualquer outra linha é ignorada).
estado=ok fail_since=0 queda=0 pend="" pend_seq=""
if [[ -f "$STATE_DIR/state" ]]; then
  while IFS='=' read -r k v; do
    case "$k" in
      estado) estado="$v" ;;
      fail_since) fail_since="$v" ;;
      queda) queda="$v" ;;
      pend) pend="$v" ;;
      pend_seq) pend_seq="$v" ;;
    esac
  done < "$STATE_DIR/state"
fi
[[ "$fail_since" =~ ^[0-9]+$ ]] || fail_since=0
[[ "$queda" =~ ^[0-9]+$ ]] || queda=0

case "$live" in
  1)
    if [[ "$signal" == heartbeat ]]; then
      # A idade do lastSeen já é o limiar: sem heartbeat há mais de SIGNAL_MAX, avisa na hora.
      fail_since=0
      if [[ "$estado" == ok ]]; then
        estado=fail; queda=$NOW; pend=down; pend_seq="nas-down-$queda"
      fi
    else
      # Fallback: só avisa depois de SIGNAL_MAX segundos de falha seguida.
      (( fail_since > 0 )) || fail_since=$NOW
      if [[ "$estado" == ok ]] && (( NOW - fail_since >= SIGNAL_MAX )); then
        estado=fail; queda=$NOW; pend=down; pend_seq="nas-down-$queda"
      fi
    fi
    ;;
  0)
    fail_since=0
    if [[ "$estado" == fail ]]; then
      estado=ok; pend=up; pend_seq="nas-up-$NOW"
    fi
    ;;
  *)
    # Sem leitura: não inventa queda nem volta.
    ;;
esac

case "$live" in
  0) word=ok ;;
  1) word=fail ;;
  *) word=unknown ;;
esac
echo "watch-nas: nas=$word (fonte $signal): $why"

# Envio: título e prioridade pelo evento pendente. Tópico só dentro do curl (stdin).
publish() {
  local text prio
  case "$pend" in
    down) text="NAS fora do ar (sem heartbeat há $((SIGNAL_MAX / 60)) min)"; prio=high ;;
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
    (( dry )) || echo "watch-nas: aviso enviado ($pend_seq)"
    pend=""; pend_seq=""
  else
    echo "watch-nas: envio falhou, reenvia na próxima rodada ($pend_seq)" >&2
  fi
fi

if (( ! dry )); then
  install -d -m0700 "$STATE_DIR"
  tmp="$STATE_DIR/state.tmp"
  {
    printf 'estado=%s\n' "$estado"
    printf 'fail_since=%s\n' "$fail_since"
    printf 'queda=%s\n' "$queda"
    printf 'pend=%s\n' "$pend"
    printf 'pend_seq=%s\n' "$pend_seq"
  } > "$tmp"
  mv -f "$tmp" "$STATE_DIR/state"
fi
exit 0
