#!/usr/bin/env bash
#
# Instala o CUPS do NAS e a fila <modelo-impressora> ().
#
# Como root, a partir da cópia do repo que o NAS roda:
#
#   sudo /srv/redemoinho/services/cups/bin/install.sh
#
# Idempotente: pacotes, grupo, os dois arquivos instalados, o serviço e a fila podem rodar de novo
# sem duplicar nada. A fila NÃO é espelhada (o PPD e o estado moram em /etc/cups): ela é criada aqui.
#
# O que fica de fora, de propósito: nada escuta fora do loopback e da LAN (ver etc/cups/cupsd.conf);
# a impressão pela tailnet não existe.
set -euo pipefail

FILA="<modelo-impressora>"
URI="usb://<marca-impressora>/<modelo-impressora>?serial=<serial-impressora>"
SRC="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"

die() { echo "erro: $*" >&2; exit 1; }

[[ ${EUID} -eq 0 ]] || die "rode como root (sudo $0)"
[[ -f $SRC/etc/cups/cupsd.conf ]] \
  || die "não achei $SRC/etc/cups/cupsd.conf (rode de /srv/redemoinho/services/cups)"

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
instalar "$SRC/etc/cups/cupsd.conf" /etc/cups/cupsd.conf
# O brlaser do Debian 6.2.7 não tem o <modelo-driver>; o .drv local supre. Quando o pacote passar a trazer o
# modelo, o arquivo sai e o modelo do pacote assume (o .drv não pode ficar duplicando o mesmo PPD).
# Sem backup `.debian-orig` aqui: o cups-driverd lê todo arquivo da pasta e listaria o modelo duas vezes.
rm -f /usr/share/cups/drv/<arquivo-driver>.drv.debian-orig
if grep -q 'ModelName "<modelo-driver>"' /usr/share/cups/drv/brlaser.drv; then
  rm -f /usr/share/cups/drv/<arquivo-driver>.drv
  MODELO="drv:///brlaser.drv/brl1232.ppd"
else
  install -m 0644 -o root -g root "$SRC/etc/cups/drv/<arquivo-driver>.drv" \
    /usr/share/cups/drv/<arquivo-driver>.drv
  MODELO="drv:///<arquivo-driver>.drv/brl1232.ppd"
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
  -D "<marca-impressora> <modelo-impressora> (USB no NAS)" -L "NAS" \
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
