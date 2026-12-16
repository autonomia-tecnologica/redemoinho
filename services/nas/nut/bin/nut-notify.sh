#!/usr/bin/env bash
#
# Aviso do nobreak na central de alertas: o upsmon chama este script (NOTIFYCMD) a cada evento, com
# NOTIFYTYPE e UPSNAME no ambiente e o texto do NUT em $1. Ele publica em `alerts` pelo loopback do
# ntfy do NAS; o alerts-daemon do desktop lê esse tópico e mostra o notify-send, e a aba Alertas do Redemoinho
# lê o mesmo histórico. Roda só onde há ntfy local (o NAS, standalone).
#
# Instalado como /usr/local/sbin/redemoinho-nut-notify pelo install.sh (--ntfy-token-stdin). O upsmon
# o executa como o usuário `nut`: o token mora em /etc/nut/ntfy.token (0640 root:nut), só de escrita em
# `alerts*`, e vai ao curl por config em stdin (-K -), nunca por argv, ambiente ou saída.
#
# Nunca falha o upsmon: erro de rede ou de token sai com 0 e fica no syslog (logger).
set -u

TOKEN_FILE="${NUT_NTFY_TOKEN_FILE:-/etc/nut/ntfy.token}"
URL="${NUT_NTFY_URL:-http://127.0.0.1:8093}"
TOPIC="${NUT_NTFY_TOPIC:-alerts}"
UPS="${UPSNAME:-nobreak}"
TYPE="${NOTIFYTYPE:-}"

say() { logger -t redemoinho-nut-notify -- "$*" 2>/dev/null || true; }

# Bateria e autonomia do nobreak, para a mensagem; vazio se o upsd não responder.
battery() {
  local charge runtime out=""
  charge=$(timeout 5 upsc "$UPS@localhost" battery.charge 2>/dev/null || true)
  runtime=$(timeout 5 upsc "$UPS@localhost" battery.runtime 2>/dev/null || true)
  if [[ $charge =~ ^[0-9]+$ ]]; then out=" Carga ${charge}%"; fi
  if [[ $runtime =~ ^[0-9]+$ ]]; then
    out+="${out:+,} autonomia de cerca de $((runtime / 60)) min"
  fi
  [[ -z $out ]] || out+="."
  printf '%s' "$out"
}

prio=3 tags="electric_plug"
case $TYPE in
  ONBATT)
    title="Energia caiu"; prio=4; tags="zap"
    body="O nobreak $UPS passou para a bateria.$(battery)" ;;
  ONLINE)
    title="Energia voltou"; prio=3; tags="electric_plug"
    body="O nobreak $UPS voltou para a rede elétrica.$(battery)" ;;
  LOWBATT)
    title="Bateria do nobreak quase no fim"; prio=5; tags="rotating_light"
    body="O nobreak $UPS está com a bateria baixa; as máquinas vão desligar.$(battery)" ;;
  FSD | SHUTDOWN)
    title="Nobreak desligando as máquinas"; prio=5; tags="rotating_light"
    body="O nobreak $UPS mandou desligar as máquinas protegidas." ;;
  COMMBAD | NOCOMM)
    title="Sem contato com o nobreak"; prio=4; tags="warning"
    body="O NUT perdeu a comunicação com o nobreak $UPS (cabo USB ou driver)." ;;
  COMMOK)
    title="Contato com o nobreak voltou"; prio=3; tags="white_check_mark"
    body="O NUT voltou a falar com o nobreak $UPS." ;;
  REPLBATT)
    title="Trocar a bateria do nobreak"; prio=3; tags="battery"
    body="O nobreak $UPS pede a troca da bateria." ;;
  *) exit 0 ;;
esac

if [[ ! -r $TOKEN_FILE ]]; then
  say "sem token em $TOKEN_FILE; aviso '$title' não enviado"
  exit 0
fi
TOKEN=$(tr -d '\n' <"$TOKEN_FILE")

# JSON em vez de cabeçalho: o título tem acento e o cabeçalho HTTP não carrega UTF-8 com segurança.
# O texto vem deste script (nome do nobreak validado pelo install.sh), então não tem aspas nem barra.
json=$(printf '{"topic":"%s","title":"%s","message":"%s","priority":%s,"tags":["%s"]}' \
  "$TOPIC" "$title" "$body" "$prio" "$tags")

if ! printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" \
  | curl -fsS -m 10 -K - -d "$json" "$URL" -o /dev/null 2>/dev/null; then
  say "ntfy não aceitou o aviso '$title' ($URL)"
fi
exit 0
