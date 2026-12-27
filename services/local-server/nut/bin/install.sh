#!/usr/bin/env bash
#
# Instala o NUT (nobreak por USB) numa máquina: pacote, configs, serviços e verificação.
#
# Dois papéis, para um nobreak que protege mais de uma máquina:
#
#   standalone  a máquina com o cabo USB: driver (usbhid-ups), upsd e upsmon (primary). Com
#               --listen IP o upsd também atende esse IP e cria o usuário `secondary` para os clientes.
#   netclient   a outra máquina, sem cabo: só o upsmon (secondary), que lê o nobreak pela rede.
#
# Como root, a partir do clone do repo que a máquina tem:
#
#   sudo bin/install.sh --name nobreak --desc "APC BX1500BI-BR" --vendorid 051d --listen <ip-nas-lan>
#   ssh nas 'sudo cat /etc/nut/secondary.pass' \
#     | sudo bin/install.sh --mode netclient --name nobreak --server <ip-nas-lan> --pass-stdin
#
# Com aviso no ntfy (token pelo pipe, no NAS):
#   bin/ntfy-token.sh | sudo bin/install.sh --name nobreak ... --listen <ip-nas-lan> --ntfy-token-stdin
#
# Aviso de energia (só standalone, onde há ntfy local): com --ntfy-token-stdin o upsmon passa a chamar
# bin/nut-notify.sh a cada evento (caiu, voltou, bateria baixa...), que publica em `alerts` no ntfy do
# NAS; o alerts-daemon do desktop e a aba Alertas do Redemoinho leem esse tópico. O token (só escrita em
# alerts*) vem de bin/ntfy-token.sh pelo pipe e fica em /etc/nut/ntfy.token (0640 root:nut).
#
# Segredo: as senhas nascem aqui, na máquina, e ficam só em /etc/nut. A do cliente viaja pela entrada
# padrão (`--pass-stdin`), nunca por argv, ambiente, repo ou saída.
#
# Idempotente: reexecutar reaproveita as senhas e reaplica pacote, arquivos e serviços. Os originais
# do pacote ficam em /etc/nut/<arquivo>.orig, uma vez.
#
# Sem root e sem tocar o sistema: `--render-to DIR` só gera os arquivos em DIR (é o que o teste usa).
set -euo pipefail

SRC="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
ETC_DEST="/etc/nut"
MARK="# redemoinho-nut"
NOTIFY_DEST="/usr/local/sbin/redemoinho-nut-notify"

# `&` na troca de ${var//x/y} é o trecho casado no bash 5.2+; aqui a troca é literal.
shopt -u patsub_replacement 2>/dev/null || true

die() { echo "erro: $*" >&2; exit 1; }

usage() {
  cat <<'EOF'
uso: install.sh --name NOME [--mode standalone|netclient] [opções]

  --name NOME       nome do nobreak no NUT (letras, números, _ . -); ex.: nobreak
  --mode MODO       standalone (padrão): a máquina com o cabo USB
                    netclient: a máquina sem cabo, que lê o nobreak de outra pela rede
  --render-to DIR   só gera as configs em DIR, sem root e sem instalar nada

standalone:
  --desc TEXTO      descrição (sem aspas); padrão: o nome
  --vendorid HEX4   fixa o fabricante USB (APC = 051d); sem isso o driver pega o primeiro HID
  --listen IP       atende também este IPv4 (a LAN) e cria o usuário secondary; grava a senha dele
                    em /etc/nut/secondary.pass (0600 root)
  --ntfy-token-stdin  lê da entrada padrão o token do ntfy (de bin/ntfy-token.sh) e liga o aviso de
                    energia na central de alertas; sem a flag, uma instalação anterior mantém o aviso

netclient:
  --server HOST     IP ou nome da máquina standalone (o --listen dela)
  --pass-stdin      lê da entrada padrão a senha do secondary (uma linha)
EOF
}

NAME="" DESC="" VENDORID="" RENDER_TO="" MODE="standalone" LISTEN="" SERVER="" PASS_STDIN=0 NTFY_STDIN=0
while (($#)); do
  case "$1" in
    --name | --desc | --vendorid | --render-to | --mode | --listen | --server)
      (($# >= 2)) || die "$1 pede um valor"
      case "$1" in
        --name) NAME=$2 ;;
        --desc) DESC=$2 ;;
        --vendorid) VENDORID=$2 ;;
        --render-to) RENDER_TO=$2 ;;
        --mode) MODE=$2 ;;
        --listen) LISTEN=$2 ;;
        --server) SERVER=$2 ;;
      esac
      shift 2
      ;;
    --pass-stdin) PASS_STDIN=1; shift ;;
    --ntfy-token-stdin) NTFY_STDIN=1; shift ;;
    -h | --help) usage; exit 0 ;;
    *) usage >&2; die "argumento desconhecido: $1" ;;
  esac
done

[[ -n $NAME ]] || { usage >&2; die "falta --name"; }
[[ $NAME =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]] || die "--name inválido: use letras, números, _ . -"
[[ $MODE == standalone || $MODE == netclient ]] || die "--mode deve ser standalone ou netclient"
[[ -n $DESC ]] || DESC=$NAME
[[ $DESC != *\"* && $DESC != *$'\n'* ]] || die "--desc não pode ter aspas nem quebra de linha"
[[ -z $VENDORID || $VENDORID =~ ^[0-9a-fA-F]{4}$ ]] || die "--vendorid deve ter 4 dígitos hex"
[[ -z $LISTEN || $LISTEN =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || die "--listen deve ser um IPv4"
[[ -z $SERVER || $SERVER =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ ]] || die "--server inválido"
if [[ $MODE == netclient ]]; then
  [[ -n $SERVER ]] || die "netclient pede --server"
  ((PASS_STDIN)) || die "netclient pede --pass-stdin (a senha do secondary, na entrada padrão)"
  [[ -z $LISTEN && -z $VENDORID ]] || die "--listen e --vendorid são do standalone"
  ((! NTFY_STDIN)) || die "--ntfy-token-stdin é do standalone (o ntfy é local do NAS)"
else
  [[ -z $SERVER ]] || die "--server é do netclient"
  ((! PASS_STDIN)) || die "--pass-stdin é do netclient"
fi

if [[ $MODE == netclient ]]; then
  FILES=(nut.conf upsmon.conf)
else
  FILES=(nut.conf ups.conf upsd.conf upsd.users upsmon.conf)
fi

# Senha do upsmon já instalada por este script (idempotência); vazio se não houver.
existing_pass() {  # $1: pasta com o upsmon.conf
  local f=$1/upsmon.conf
  [[ -f $f ]] && grep -q "^$MARK" "$f" || return 0
  awk '$1 == "MONITOR" { print $5; exit }' "$f"
}

# Senha do secondary já gravada; vazio se não houver.
existing_secondary() {  # $1: pasta com o secondary.pass
  local f=$1/secondary.pass
  [[ -f $f ]] || return 0
  head -n1 "$f"
}

new_pass() { head -c 24 /dev/urandom | base64 | tr -d '/+=\n'; }

# Gera os arquivos do papel em $1. Segredos: $2 (upsmon), $3 (secondary, só com --listen) e $4 (token
# do ntfy, só com aviso). Eles só passam por variável do próprio bash e pelo `printf` embutido: não vão
# a nenhum argv.
render() {  # $1: pasta de saída, $2: senha do upsmon, $3: senha do secondary, $4: token do ntfy
  local out=$1 pass=$2 spass=$3 token=$4 f tpl exec="" ncmd="# sem aviso no ntfy (--ntfy-token-stdin)"
  local vline="# vendorid: qualquer fabricante" lline="# sem LISTEN fora do loopback"
  local sblock="" host="localhost" user="upsmon" role="primary" mode=$MODE
  if [[ -n $VENDORID ]]; then vline="vendorid = $VENDORID"; fi
  if [[ -n $LISTEN ]]; then
    lline="LISTEN $LISTEN 3493"
    sblock=$'\n'"[secondary]"$'\n'"  password = $spass"$'\n'"  upsmon secondary"
  fi
  if [[ $MODE == netclient ]]; then host=$SERVER user="secondary" role="secondary"; fi
  if [[ -n $token ]]; then exec="+EXEC" ncmd="NOTIFYCMD $NOTIFY_DEST"; fi
  mkdir -p "$out"
  for f in "${FILES[@]}"; do
    tpl=$(<"$SRC/etc/nut/$f.in")
    tpl=${tpl//'{{MODE}}'/$mode}
    tpl=${tpl//'{{UPS_NAME}}'/$NAME}
    tpl=${tpl//'{{UPS_DESC}}'/$DESC}
    tpl=${tpl//'{{UPS_HOST}}'/$host}
    tpl=${tpl//'{{VENDORID_LINE}}'/$vline}
    tpl=${tpl//'{{LISTEN_LINE}}'/$lline}
    tpl=${tpl//'{{UPSMON_USER}}'/$user}
    tpl=${tpl//'{{UPSMON_ROLE}}'/$role}
    tpl=${tpl//'{{UPSMON_PASS}}'/$pass}
    tpl=${tpl//'{{SECONDARY_BLOCK}}'/$sblock}
    tpl=${tpl//'{{EXEC}}'/$exec}
    tpl=${tpl//'{{NOTIFYCMD_LINE}}'/$ncmd}
    (umask 077; printf '%s\n' "$tpl" >"$out/$f")
    chmod 0640 "$out/$f"
  done
  if [[ -n $LISTEN ]]; then
    (umask 077; printf '%s\n' "$spass" >"$out/secondary.pass")
    chmod 0600 "$out/secondary.pass"
  fi
  if [[ -n $token ]]; then
    (umask 077; printf '%s\n' "$token" >"$out/ntfy.token")
    chmod 0640 "$out/ntfy.token"
  fi
}

# Token do ntfy já gravado; vazio se não houver.
existing_ntfy() {  # $1: pasta com o ntfy.token
  local f=$1/ntfy.token
  [[ -f $f ]] || return 0
  head -n1 "$f"
}

# Define $pass, $spass e $ntoken conforme o papel: o netclient recebe a do secondary pela entrada padrão; o
# standalone reaproveita as da instalação anterior ou gera.
prepare_secrets() {  # $1: pasta onde procurar as senhas anteriores
  pass="" spass="" ntoken=""
  if [[ $MODE == netclient ]]; then
    IFS= read -r pass || true
    [[ $pass =~ ^[^[:space:]]{16,}$ ]] \
      || die "a entrada padrão não trouxe a senha do secondary (uma linha, sem espaço, 16+ caracteres)"
    return 0
  fi
  pass=$(existing_pass "$1")
  [[ -n $pass ]] || pass=$(new_pass)
  if [[ -n $LISTEN ]]; then
    spass=$(existing_secondary "$1")
    [[ -n $spass ]] || spass=$(new_pass)
  fi
  if ((NTFY_STDIN)); then
    IFS= read -r ntoken || true
    [[ $ntoken =~ ^tk_[A-Za-z0-9]+$ ]] \
      || die "a entrada padrão não trouxe um token do ntfy (tk_..., uma linha; veja bin/ntfy-token.sh)"
  else
    ntoken=$(existing_ntfy "$1")
  fi
}

if [[ -n $RENDER_TO ]]; then
  prepare_secrets "$RENDER_TO"
  render "$RENDER_TO" "$pass" "$spass" "$ntoken"
  echo "ok: configs em $RENDER_TO"
  exit 0
fi

[[ ${EUID} -eq 0 ]] || die "rode como root (sudo $0 ...)"

# 1. Pacote: `nut` no Arch (pacman) e no Debian (apt; o metapacote traz cliente e servidor).
if command -v pacman >/dev/null 2>&1; then
  pacman -Q nut >/dev/null 2>&1 || pacman -S --needed --noconfirm nut
elif command -v apt-get >/dev/null 2>&1; then
  dpkg-query -W -f='${Status}' nut 2>/dev/null | grep -q "install ok installed" \
    || DEBIAN_FRONTEND=noninteractive apt-get install -y nut
else
  die "nem pacman nem apt-get: instale o pacote nut à mão e rode de novo"
fi
getent group nut >/dev/null || die "o grupo nut não existe (o pacote não o criou?)"

if [[ $MODE == standalone ]]; then
  # O driver roda como `nut`; a regra udev do pacote dá a ele o acesso ao USB do nobreak.
  udevadm control --reload 2>/dev/null || true
  udevadm trigger --subsystem-match=usb --action=add 2>/dev/null || true
fi

# 2. Arquivos: guarda o original do pacote uma vez e instala os gerados (senhas reaproveitadas).
for f in "${FILES[@]}"; do
  if [[ -e $ETC_DEST/$f && ! -e $ETC_DEST/$f.orig ]] \
    && ! grep -q "redemoinho/services/local-server/nut" "$ETC_DEST/$f"; then
    cp -p "$ETC_DEST/$f" "$ETC_DEST/$f.orig"
  fi
done
prepare_secrets "$ETC_DEST"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
render "$stage" "$pass" "$spass" "$ntoken"
for f in "${FILES[@]}"; do
  install -m 0640 -o root -g nut "$stage/$f" "$ETC_DEST/$f"
done
if [[ -n $LISTEN ]]; then
  install -m 0600 -o root -g root "$stage/secondary.pass" "$ETC_DEST/secondary.pass"
fi
if [[ -n $ntoken ]]; then
  # o upsmon chama o notificador como `nut`: o token é legível pelo grupo, o script é de root.
  install -m 0640 -o root -g nut "$stage/ntfy.token" "$ETC_DEST/ntfy.token"
  install -m 0755 -o root -g root "$SRC/bin/nut-notify.sh" "$NOTIFY_DEST"
fi

# 3. Serviços.
unit_exists() { systemctl cat "$1" >/dev/null 2>&1; }
if [[ $MODE == standalone ]]; then
  # driver (instância por nobreak, ou a unit antiga), upsd e upsmon.
  if unit_exists "nut-driver@.service"; then
    if unit_exists nut-driver-enumerator.service; then
      systemctl enable nut-driver-enumerator.service 2>/dev/null || true
    fi
    systemctl enable "nut-driver@$NAME.service"
    systemctl restart "nut-driver@$NAME.service"
  elif unit_exists nut-driver.service; then
    systemctl enable nut-driver.service
    systemctl restart nut-driver.service
  else
    die "o pacote não trouxe unit de driver do nut (veja: systemctl list-unit-files 'nut*')"
  fi
  systemctl enable nut-server.service nut-monitor.service
  systemctl restart nut-server.service nut-monitor.service
  TARGET="$NAME@localhost"
else
  # cliente: sem driver e sem upsd; só o upsmon.
  systemctl disable --now nut-server.service 2>/dev/null || true
  systemctl enable nut-monitor.service
  systemctl restart nut-monitor.service
  TARGET="$NAME@$SERVER"
fi

# 4. Verificação: o upsd (local ou do servidor) tem que responder com o nobreak.
for _ in {1..30}; do
  upsc "$TARGET" ups.status >/dev/null 2>&1 && break
  sleep 0.5
done
if ! upsc "$TARGET" ups.status >/dev/null 2>&1; then
  if [[ $MODE == standalone ]]; then
    die "o upsd não respondeu para $TARGET (cabo USB-B na porta de dados? veja: lsusb;" \
      "journalctl -u nut-server -u 'nut-driver@$NAME'; nut-scanner -U)"
  fi
  die "sem resposta de $TARGET (o standalone foi instalado com --listen $SERVER? o firewall" \
    "do servidor libera a 3493 para esta máquina? veja: nc -zv $SERVER 3493)"
fi

echo
upsc "$TARGET" 2>/dev/null \
  | grep -E '^(ups\.(mfr|model|status|load)|battery\.(charge|runtime)):' || true
echo
systemctl is-active nut-monitor.service || true
if [[ $MODE == standalone ]]; then
  systemctl is-active nut-server.service || true
  echo "lembrete: BIOS em Restore AC Power Loss = Power On, para a máquina subir depois do corte."
fi
