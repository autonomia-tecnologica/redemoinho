#!/usr/bin/env bash
#
# Instala o CUPS do NAS e a fila da impressora.
#
# Como root, a partir da cópia do repo que o NAS roda:
#
#   sudo /srv/redemoinho/services/local-server/cups/bin/install.sh [arquivo-de-config]
#
# Os dados da casa e da impressora (IP, rede, fila, URI, modelo) não moram no repo: vêm de um arquivo
# `cups.env` da instância (padrão /etc/redemoinho/cups.env; modelo em `services/local-server/cups/cups.env.example`).

# Idempotente: pacotes, grupo, os dois arquivos instalados, o serviço e a fila podem rodar de novo
# sem duplicar nada. A fila NÃO é espelhada (o PPD e o estado moram em /etc/cups): ela é criada aqui.
#
# O que fica de fora, de propósito: nada escuta fora do loopback e da LAN (ver etc/cups/cupsd.conf.in);
# a impressão pela tailnet não existe.
set -euo pipefail

SRC="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
CONF="${1:-${CUPS_ENV:-/etc/redemoinho/cups.env}}"

die() { echo "erro: $*" >&2; exit 1; }

[[ -r $CONF ]] || die "não achei a config da instância $CONF (modelo: $SRC/cups.env.example)"
# shellcheck disable=SC1090
source "$CONF"
for v in FILA URI DESCRICAO IP_LAN REDE_LAN MODELO_PPD; do
  [[ -n ${!v:-} ]] || die "$v não definido em $CONF"
done
DRV_LOCAL="${DRV_LOCAL:-}"            # .drv do repo, se o pacote do Debian não tiver o modelo
DRV_MODELO="${DRV_MODELO:-}"          # ModelName que o pacote traria (o .drv local sai quando ele existir)

[[ ${EUID} -eq 0 ]] || die "rode como root (sudo $0)"
[[ -f $SRC/etc/cups/cupsd.conf.in ]] \
  || die "não achei $SRC/etc/cups/cupsd.conf.in (rode de /srv/redemoinho/services/local-server/cups)"

# 1. Pacotes do Debian 13 (versões fixas): cups 2.4.10 e printer-driver-brlaser 6.2.7. Sem Avahi: não
# há mDNS/descoberta. O cups traz lpstat/lpadmin/lpinfo; o `ipptool` do diagnóstico é do cups-ipp-utils.
faltando=()
for p in cups printer-driver-brlaser; do
  dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed" || faltando+=("$p")
done
if ((${#faltando[@]})); then
  echo "instalando: ${faltando[*]}"
  DEBIAN_FRONTEND=noninteractive apt-get install -y "${faltando[@]}"
fi

# 2. O `nas` administra o CUPS por SSH (lpadmin), sem usar o painel web. O grupo já vem do pacote.
getent group lpadmin >/dev/null || groupadd --system lpadmin
usermod -aG lpadmin nas
grep -Eq '^SystemGroup[[:space:]].*lpadmin' /etc/cups/cups-files.conf \
  || echo "aviso: SystemGroup do /etc/cups/cups-files.conf não inclui lpadmin; o painel /admin não aceitará o nas" >&2

# 3. Os confs (e o .drv do modelo): guarda o original do Debian uma vez e copia o do repo por cima.
instalar() {  # origem no repo, destino no NAS
  local orig=$1 dest=$2
  if [[ -e $dest && ! -e $dest.debian-orig ]]; then
    cp -p "$dest" "$dest.debian-orig"
  fi
  install -m 0644 -o root -g root "$orig" "$dest"
}
render="$(mktemp)"
trap 'rm -f "$render"' EXIT
sed -e "s#@IP_LAN@#${IP_LAN}#g" -e "s#@REDE_LAN@#${REDE_LAN}#g" "$SRC/etc/cups/cupsd.conf.in" >"$render"
instalar "$render" /etc/cups/cupsd.conf
# Modelo sem suporte no pacote do Debian: o repo traz um .drv (DRV_LOCAL). Quando o pacote passar a
# trazer o modelo (DRV_MODELO em brlaser.drv), o arquivo sai e o modelo do pacote assume (o .drv não
# pode ficar duplicando o mesmo PPD). Sem backup `.debian-orig`: o cups-driverd lê todo arquivo da pasta.
MODELO="$MODELO_PPD"
if [[ -n $DRV_LOCAL ]]; then
  drv_dest="/usr/share/cups/drv/$(basename -- "$DRV_LOCAL")"
  rm -f "$drv_dest.debian-orig"
  if [[ -n $DRV_MODELO ]] && grep -q "ModelName \"$DRV_MODELO\"" /usr/share/cups/drv/brlaser.drv; then
    rm -f "$drv_dest"
    MODELO="${MODELO_PPD_PACOTE:-$MODELO_PPD}"
  else
    install -m 0644 -o root -g root "$DRV_LOCAL" "$drv_dest"
  fi
fi

# 4. Serviço: cups (com o socket). Sem Avahi e sem anúncio; o cups-browsed (vem com o cups-filters)
# descobre impressoras e cria filas sozinho, e aqui a fila é fixa. Se algum dia um dos dois voltar como
# dependência, ele fica desligado.
systemctl enable --now cups
systemctl restart cups
systemctl disable --now cups-browsed 2>/dev/null || true
systemctl disable --now avahi-daemon 2>/dev/null || true
for _ in {1..40}; do
  lpstat -r >/dev/null 2>&1 && break
  sleep 0.25
done
lpstat -r >/dev/null 2>&1 || die "o cupsd não respondeu em 10 s (veja: journalctl -u cups)"

modelos=""
for _ in {1..20}; do
  modelos="$(lpinfo -m 2>/dev/null || true)"
  grep -qF "$MODELO" <<<"$modelos" && break
  sleep 0.5
done
grep -qF "$MODELO" <<<"$modelos" \
  || die "o modelo $MODELO não aparece no lpinfo -m (o .drv foi instalado? veja: lpinfo -m | grep -i brlaser)"

# 5. A fila: cria ou atualiza (lpadmin -p no que já existe é modificação, não duplica). Compartilhada
# para o desktop e o celular acharem pela LAN; A4; o resto (600 dpi, simplex) é o padrão do PPD.
if lpstat -p "$FILA" >/dev/null 2>&1; then
  echo "fila $FILA: atualizando"
else
  echo "fila $FILA: criando"
fi
lpadmin -p "$FILA" -E -v "$URI" -m "$MODELO" \
  -D "$DESCRICAO" -L "NAS" \
  -o printer-is-shared=true -o PageSize=A4
cupsenable "$FILA"
cupsaccept "$FILA"
lpadmin -d "$FILA"

# 6. Resumo do estado.
echo
lpstat -v
lpstat -a
echo
ss -ltnp | grep -E ':631\b' || echo "aviso: nada escutando na 631"
