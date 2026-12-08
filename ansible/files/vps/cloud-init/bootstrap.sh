#!/usr/bin/env bash
# Bootstrap da VPS (VPS, <IP-publico-VPS>).
# Roda NA VPS, como root. O deploy sincroniza a árvore para /srv/infra/ e
# chama este arquivo com um comando por vez. Idempotente: pode rodar de novo.
#
# Comandos:
#   create-admin CHAVE_PUB  usuário admin com a chave e sudo sem senha (primeira vez)
#   prepare                 pacotes, docker, tailscale, sshd (sem senha), fail2ban, timer de 1 min,
#                           pastas e placeholders de gate; por último carrega o nftables SEM
#                           persistir no boot e arma o reversor (NFT_REVERT_SECS)
#   confirm-firewall        cancela o reversor e grava o nftables no boot (só depois de um
#                           ssh novo de fora ter funcionado; o deploy faz isso)
#   gen                     gera os segredos que não vêm do repo (só os que faltam), inclusive
#                           os clientes OIDC do núcleo, os digests deles e a senha
#                           do Redis da sessão (com o snippet `requirepass`)
#   up                      sobe o Redis da sessão, Authelia, Caddy, Headscale, apps e o agente do Beszel,
#                           nessa ordem; depois reinicia
#                           Authelia/Headscale só se a config deles mudou (config-restart.sh)
#   join-tailnet            registra a VPS na tailnet como tag:proxy (chave de uso único)
#   lock-ssh                sshd e nftables só pela tailnet; 22 pública fechada
#   status                  checagens locais (containers, nft, fail2ban, /health)
#
# Segredos NUNCA vêm por argv: o role `secrets` os envia por stdin ao `cat` remoto, e
# este script só lê arquivos já gravados em /etc/infra/secrets.
set -euo pipefail

INFRA=/srv/infra
# The edge stack (compose + Authelia config) is staged in $INFRA/edge; the machine config it
# mounts lives in $INFRA/host (MACHINE_CONFIG).
EDGE="${EDGE:-$INFRA/edge}"
export MACHINE_CONFIG="${MACHINE_CONFIG:-$INFRA/host}"
VPN_ROOT=/srv/vpn
SECRETS=/etc/infra/secrets
NFT_DIR=/etc/infra/nftables
NFT_REVERT_UNIT=infra-nft-revert
NFT_REVERT_SECS="${NFT_REVERT_SECS:-120}"
DOMAIN="${VPN_DOMAIN:-example.test}"
TS_HOSTNAME="${TS_HOSTNAME:-vps}"

die() { echo "bootstrap: $*" >&2; exit 1; }
need_root() { [[ $EUID -eq 0 ]] || die "rode como root (sudo)"; }
hs() { docker exec headscale headscale "$@"; }

# Reversor do firewall: se confirm-firewall não rodar em NFT_REVERT_SECS, a tabela inet
# infra some e a VPS volta ao estado sem firewall (SSH e 80/443 abertos). Só remove a
# nossa tabela: não mexe no ruleset do Docker nem no do fail2ban.
nft_stop_revert() {
  # Separado: um service que nunca carregou (timer ainda não disparou) faz o stop falhar.
  systemctl stop "$NFT_REVERT_UNIT.timer" >/dev/null 2>&1 || true
  systemctl stop "$NFT_REVERT_UNIT.service" >/dev/null 2>&1 || true
  systemctl reset-failed "$NFT_REVERT_UNIT.service" >/dev/null 2>&1 || true
}
nft_arm_revert() {
  nft_stop_revert
  systemd-run --quiet --unit="$NFT_REVERT_UNIT" --on-active="$NFT_REVERT_SECS" \
    --description="reverte o firewall do infra sem confirm-firewall" \
    /bin/sh -c 'nft delete table inet infra 2>/dev/null; true'
}

# sudoers do admin (SECURITY.md, S1: segurança ganha). Tudo pede a senha do admin; a única
# exceção sem senha é o status de leitura, que o deploy roda sem terminal. Ordem importa: o
# sudo usa a última regra que casa, então a NOPASSWD fica depois da regra geral.
ADMIN_SUDOERS="${ADMIN_SUDOERS:-/etc/sudoers.d/90-infra-admin}"
admin_sudoers_content() {
  cat <<'EOF'
# admin: sudo pede a senha do admin. Sem NOPASSWD amplo (SECURITY.md, S1).
admin ALL=(ALL) ALL
admin ALL=(root) NOPASSWD: /srv/infra/cloud-init/bootstrap.sh status
EOF
}

# Grava o sudoers do admin de forma atômica: escreve ao lado, confere com visudo e só então troca.
write_admin_sudoers() {
  local dst="${1:-$ADMIN_SUDOERS}" tmp
  tmp="$dst.tmp"
  admin_sudoers_content > "$tmp"
  chmod 0440 "$tmp"
  if ! visudo -cf "$tmp" >/dev/null; then
    rm -f "$tmp"
    die "sudoers do admin inválido: nada gravado"
  fi
  mv -f "$tmp" "$dst"
}

create_admin() {
  need_root
  local key="${1:-}"
  [[ "$key" =~ ^(ssh-|ecdsa-|sk-) ]] || die "chave pública inválida"
  if ! id admin >/dev/null 2>&1; then
    # O Ubuntu já traz um grupo `admin`; sem --gid o useradd tenta criá-lo e falha.
    if getent group admin >/dev/null; then
      useradd --create-home --shell /bin/bash --gid admin --groups sudo admin
    else
      useradd --create-home --shell /bin/bash --groups sudo admin
    fi
  fi
  install -d -m0700 -o admin -g admin /home/admin/.ssh
  printf '%s\n' "$key" > /home/admin/.ssh/authorized_keys
  chown admin:admin /home/admin/.ssh/authorized_keys
  chmod 0600 /home/admin/.ssh/authorized_keys
  write_admin_sudoers
  echo "admin criado com chave e sudo com senha. Antes do deploy, defina a senha do admin na VPS (passwd admin): sem ela o sudo não funciona."
  echo "Teste 'ssh admin@<vps> true' antes de rodar o deploy."
}

# Reaplica o sudoers do admin sem mexer em usuário ou chave (usado para trocar o sudo sem senha
# amplo de uma VPS que já foi criada com a versão antiga).
sudoers_admin() {
  need_root
  id admin >/dev/null 2>&1 || die "usuário admin não existe: rode create-admin"
  write_admin_sudoers
  echo "sudoers do admin atualizado: sudo pede senha; só 'bootstrap.sh status' sem senha."
}

prepare() {
  need_root
  [[ -s /home/admin/.ssh/authorized_keys ]] || die "sem chave do admin: rode create-admin antes (sem isso o sshd ficaria sem login)"
  export DEBIAN_FRONTEND=noninteractive
  # shellcheck disable=SC1091
  . /etc/os-release
  local id="$ID" codename="${VERSION_CODENAME:-}"

  apt-get update -qq
  apt-get install -y -qq ca-certificates curl gnupg jq nftables fail2ban \
    unattended-upgrades openssl

  if ! docker compose version >/dev/null 2>&1; then
    install -m0755 -d /etc/apt/keyrings
    curl -fsSL "https://download.docker.com/linux/${id}/gpg" -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc
    printf 'deb [arch=%s signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/%s %s stable\n' \
      "$(dpkg --print-architecture)" "$id" "$codename" > /etc/apt/sources.list.d/docker.list
    apt-get update -qq
    apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-compose-plugin
  fi
  systemctl enable --now docker

  if ! command -v tailscale >/dev/null 2>&1; then
    curl -fsSL "https://pkgs.tailscale.com/stable/${id}/${codename}.noarmor.gpg" \
      -o /usr/share/keyrings/tailscale-archive-keyring.gpg
    curl -fsSL "https://pkgs.tailscale.com/stable/${id}/${codename}.tailscale-keyring.list" \
      -o /etc/apt/sources.list.d/tailscale.list
    apt-get update -qq
    apt-get install -y -qq tailscale
  fi
  systemctl enable --now tailscaled

  # Atualizações de segurança sem reinício automático.
  cat > /etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
EOF
  systemctl enable --now unattended-upgrades

  # sshd: só chave, root sem senha. Drop-in 10- vem antes do 50-cloud-init (primeiro valor vence).
  cat > /etc/ssh/sshd_config.d/10-infra.conf <<'EOF'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin prohibit-password
PubkeyAuthentication yes
EOF
  sshd -t
  systemctl reload ssh

  # Pastas. VPN_ROOT é 0711 (atravessar, não listar): o app lê node-map.json e
  # os segredos ficam em SECRETS, 0700.
  install -d -m0711 "$VPN_ROOT"
  install -d -m0755 "$VPN_ROOT"/{caddy,caddy-data,authelia,headscale,apps,redis,run/headscale}
  install -d -m0700 "$SECRETS" "$SECRETS/caddy" "$SECRETS/authelia" "$SECRETS/headscale" "$SECRETS/beszel" "$SECRETS/redis"
  install -d -m0755 /var/log/infra/caddy

  # fail2ban: jails e filtros do repo (lêem o access.log do Caddy).
  install -m0644 "$INFRA/host/fail2ban/jail.local" /etc/fail2ban/jail.d/infra.local
  install -m0644 "$INFRA"/host/fail2ban/filter.d/*.conf /etc/fail2ban/filter.d/
  systemctl enable --now fail2ban
  fail2ban-client reload >/dev/null

  # Timer de 1 min: node-map.json a partir do Headscale.
  install -m0644 "$INFRA"/cloud-init/units/infra-sync.service /etc/systemd/system/
  install -m0644 "$INFRA"/cloud-init/units/infra-sync.timer /etc/systemd/system/
  systemctl daemon-reload
  systemctl enable --now infra-sync.timer

  # Vigia do NAS: usuário sem privilégio, sudo só com as duas linhas de sudoers.d/watch-nas,
  # tópico do ntfy.sh em $SECRETS/alerts/public-topic (root 0600, copiado à mão; entra na unit por
  # LoadCredential). Sem o tópico, o timer não liga (a unit falharia a cada rodada).
  id watch-nas >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin watch-nas
  install -d -m0700 "$SECRETS/alerts"
  install -m0440 -o root -g root "$INFRA/host/sudoers.d/watch-nas" /etc/sudoers.d/90-watch-nas
  visudo -cf /etc/sudoers.d/90-watch-nas >/dev/null
  install -m0644 "$INFRA"/cloud-init/units/watch-nas.service /etc/systemd/system/
  install -m0644 "$INFRA"/cloud-init/units/watch-nas.timer /etc/systemd/system/
  systemctl daemon-reload
  if [[ -s "$SECRETS/alerts/public-topic" ]]; then
    systemctl enable --now watch-nas.timer
  else
    echo "bootstrap: sem $SECRETS/alerts/public-topic; watch-nas.timer não ligado (copie o tópico e rode prepare de novo)" >&2
  fi

  # nftables, por último (a janela do reversor é curta). ssh.nft: antes do lock-ssh,
  # a 22 aberta a qualquer interface. Um ssh.nft antigo (com `define`) é trocado pela
  # regra; um ssh.nft já com a regra da tailnet é mantido (não reabre a 22 pública).
  install -d -m0755 "$NFT_DIR"
  if [[ ! -f "$NFT_DIR/ssh.nft" ]] || grep -q '^define ' "$NFT_DIR/ssh.nft"; then
    printf 'tcp dport 22 accept\n' > "$NFT_DIR/ssh.nft"
  fi
  install -m0644 "$INFRA/host/nftables/infra.nft" "$NFT_DIR/infra.nft"
  printf '#!/usr/sbin/nft -f\ninclude "%s/infra.nft"\n' "$NFT_DIR" > /etc/nftables.conf
  nft -c -f /etc/nftables.conf || die "nft -c falhou: firewall não aplicado"
  # Arma o reversor ANTES de carregar. Não há systemctl enable do nftables aqui: a regra
  # só vai para o boot em confirm-firewall.
  nft_arm_revert || die "não consegui armar o reversor do firewall (firewall não aplicado)"
  nft -f /etc/nftables.conf || die "nft -f falhou (reversor armado; ele desfaz em ${NFT_REVERT_SECS} s)"
  nft list table inet infra >/dev/null || die "tabela inet infra não apareceu após o carregamento"
  echo "prepare ok. Firewall ATIVO e NÃO persistido: abra um ssh novo e rode confirm-firewall em até ${NFT_REVERT_SECS} s, senão o reversor desfaz."
}

confirm_firewall() {
  need_root
  nft list table inet infra >/dev/null 2>&1 \
    || die "tabela inet infra ausente: o firewall não está ativo (o reversor já desfez?). Nada confirmado."
  nft_stop_revert
  systemctl enable nftables >/dev/null
  echo "confirm-firewall ok: reversor cancelado; nftables habilitado para o boot."
}

# Par de segredo OIDC: src (em claro, 0400 gerado aqui, sem newline final, só se faltar)
# e dst (digest pbkdf2-sha512 no formato do Authelia, lido pelo Authelia). O valor nunca
# passa por argv: o digest é calculado a partir do arquivo. Refeito só quando o segredo muda.
oidc_secret_pair() {
  local src="$1" dst="$2"
  if [[ ! -s "$src" ]]; then openssl rand -hex 32 | tr -d '\n' > "$src"; fi
  [[ -s "$src" ]] || die "não consegui gerar $src"
  if [[ ! -s "$dst" || "$src" -nt "$dst" ]]; then
    python3 -I - "$src" "$dst" <<'PY'
import base64, hashlib, os, sys
src, dst = sys.argv[1], sys.argv[2]
pw = open(src, "rb").read().rstrip(b"\n")
salt = os.urandom(16)
iters = 310000
h = hashlib.pbkdf2_hmac("sha512", pw, salt, iters)
b64 = lambda b: base64.b64encode(b).decode().rstrip("=").replace("+", ".")  # ab64 do Authelia
tmp = dst + ".tmp"
with open(tmp, "w") as f:
    f.write(f"$pbkdf2-sha512${iters}${b64(salt)}${b64(h)}\n")
os.chmod(tmp, 0o400)
os.replace(tmp, dst)
PY
  fi
}

gen() {
  need_root
  umask 077
  local f
  for f in authelia/authelia_session_secret authelia/authelia_storage_key \
           authelia/authelia_reset_jwt_secret authelia/authelia_oidc_hmac_secret; do
    if [[ ! -s "$SECRETS/$f" ]]; then openssl rand -hex 32 > "$SECRETS/$f"; fi
  done
  if [[ ! -s "$SECRETS/authelia/authelia_oidc_jwk.pem" ]]; then
    openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:4096 -out "$SECRETS/authelia/authelia_oidc_jwk.pem"
  fi

  # Senha do Redis da sessão. O valor em claro fica em authelia/ (o template do
  # Authelia lê com `secret`, que remove as quebras finais). O snippet `requirepass` é derivado
  # dele para o include do redis.conf; o valor nunca entra em argv nem na saída.
  local redis_raw="$SECRETS/authelia/authelia_redis_password"
  local redis_snippet="$SECRETS/redis/requirepass.conf"
  if [[ ! -s "$redis_raw" ]]; then openssl rand -hex 32 > "$redis_raw"; fi
  [[ -s "$redis_raw" ]] || die "não consegui gerar $redis_raw"
  if [[ ! -s "$redis_snippet" || "$redis_raw" -nt "$redis_snippet" ]]; then
    (umask 077; { printf 'requirepass '; tr -d '\n' < "$redis_raw"; printf '\n'; } > "$redis_snippet.tmp")
    mv -f "$redis_snippet.tmp" "$redis_snippet"
  fi

  # Cliente OIDC do Headscale: segredo em claro na VPS, digest para o Authelia.
  oidc_secret_pair "$SECRETS/headscale/headscale_oidc_client_secret" \
    "$SECRETS/authelia/headscale_oidc_client_secret_digest"
  # Clientes OIDC de mídia (fragmento de extras): o deploy copia o gerador como gen-extras.sh.
  if [[ -f "$EDGE/authelia/gen-extras.sh" ]]; then
    # shellcheck source=/dev/null
    . "$EDGE/authelia/gen-extras.sh"
  fi
  chmod 0400 "$SECRETS"/*/* 2>/dev/null || true
  # O snippet do Redis volta a 0444: ele é montado direto no container e o redis-server roda como
  # usuário `redis` (não-root). A pasta $SECRETS/redis continua 0700 root: só o arquivo precisa ser
  # legível, e ele só contém a senha que o próprio Redis exige.
  chmod 0444 "$SECRETS/redis/requirepass.conf" 2>/dev/null || true
  echo "gen ok (valores não exibidos)"
}

# O firewall (nftables) pode rodar depois do Docker e deixar o daemon sem as cadeias
# iptables dele (DOCKER-FORWARD). Sem elas, o compose falha ao criar a rede com
# "No chain/target/match by that name". Um restart do Docker recria; só faz quando falta.
ensure_docker_chains() {
  local ipt
  if command -v iptables-nft >/dev/null 2>&1; then
    ipt=iptables-nft
  elif command -v iptables >/dev/null 2>&1; then
    ipt=iptables
  else
    return 0
  fi
  "$ipt" -S DOCKER-FORWARD >/dev/null 2>&1 && return 0
  echo "docker: cadeia DOCKER-FORWARD ausente; reiniciando o docker"
  systemctl restart docker
  local i
  for i in $(seq 1 30); do
    docker info >/dev/null 2>&1 && break
    sleep 1
  done
  "$ipt" -S DOCKER-FORWARD >/dev/null 2>&1 \
    || die "docker não recriou DOCKER-FORWARD após restart"
}

up() {
  need_root
  ensure_docker_chains
  cd "$EDGE"
  # Redis da sessão antes do Authelia. O force-recreate aplica o redis.conf e a senha
  # sem depender de o Compose detectar mudança no bind mount; o AOF guarda as sessões, então o
  # login sobrevive ao restart (por isso recriar o Redis não desloga ninguém).
  docker compose -f compose.yaml up -d --force-recreate redis
  # Authelia antes do Headscale (o configtest do Headscale exige o issuer no ar).
  # O issuer é https://auth.<dominio>, então o Caddy também precisa estar de pé
  # antes do Headscale. Certificado é ACME por DNS-01: pode demorar na primeira vez.
  docker compose -f compose.yaml up -d --build authelia
  docker compose -f compose.yaml up -d --build caddy
  docker compose -f compose.yaml up -d --build headscale apps
  # Agente do Beszel: precisa de $SECRETS/beszel/agent.env (o role `vps_host` grava antes do up).
  docker compose -f compose.yaml up -d beszel-agent
  # Authelia e Headscale leem a config só na subida: o compose não recria por mudança de
  # bind mount. Reinicia só o que mudou (Authelia primeiro), espera /health e grava o registro.
  # shellcheck source=config-restart.sh
  . "$INFRA/cloud-init/config-restart.sh"
  restart_changed || die "reinício por mudança de config falhou (registro não gravado para o serviço que falhou; rode up de novo)"
  echo "up ok"
}

join_tailnet() {
  need_root
  systemctl is-active --quiet tailscaled || systemctl start tailscaled
  if tailscale status --json 2>/dev/null | jq -e '(.Self.Tags // []) | index("tag:proxy")' >/dev/null; then
    echo "VPS já está na tailnet como tag:proxy"
    return 0
  fi
  local uid key keyfile
  uid="$(hs users list -o json | jq -r '.[] | select(.name=="Fulano") | .id')"
  [[ -n "$uid" ]] || die "user Fulano não existe no Headscale: faça o login OIDC em vpn.${DOMAIN} antes"
  key="$(hs preauthkeys create --user "$uid" --tags tag:proxy --expiration 1h -o json | jq -r '.key')"
  [[ -n "$key" && "$key" != null ]] || die "Headscale não devolveu chave"
  keyfile="$(umask 077; mktemp /run/vpn-authkey.XXXXXX)"
  trap 'rm -f "${keyfile:-}"' EXIT
  printf '%s' "$key" > "$keyfile"
  unset key
  tailscale up --login-server "https://vpn.${DOMAIN}" --auth-key "file:${keyfile}" \
    --accept-dns=true --hostname "$TS_HOSTNAME"
  rm -f "$keyfile"; trap - EXIT
  local i
  for i in $(seq 1 30); do
    if tailscale status --json | jq -e '(.Self.Tags // []) | index("tag:proxy")' >/dev/null; then
      echo "VPS entrou na tailnet como tag:proxy ($(tailscale ip -4 | head -n1))"
      return 0
    fi
    sleep 2
  done
  die "a VPS não apareceu como tag:proxy; confira 'headscale nodes list' e a policy"
}

lock_ssh() {
  need_root
  tailscale status --json | jq -e '(.Self.Tags // []) | index("tag:proxy")' >/dev/null \
    || die "VPS não está como tag:proxy: rode join-tailnet antes"
  local ip
  ip="$(tailscale ip -4 | head -n1)"
  [[ "$ip" == 100.* ]] || die "IP da tailnet inesperado: '$ip'"
  printf 'iifname "tailscale0" tcp dport 22 accept\n' > "$NFT_DIR/ssh.nft.new"
  mv -f "$NFT_DIR/ssh.nft.new" "$NFT_DIR/ssh.nft"
  nft -c -f /etc/nftables.conf
  nft -f /etc/nftables.conf
  printf 'ListenAddress %s\n' "$ip" > /etc/ssh/sshd_config.d/10-infra-listen.conf
  if ! sshd -t; then rm -f /etc/ssh/sshd_config.d/10-infra-listen.conf; die "sshd -t falhou; ListenAddress desfeito"; fi
  # Ubuntu usa ssh.socket, que ignora ListenAddress: desliga para o sshd ler a config.
  systemctl disable --now ssh.socket >/dev/null 2>&1 || true
  systemctl restart ssh
  echo "sshd em ${ip} e 22 pública fechada. Abra uma sessão nova pela tailnet antes de sair desta."
}

status() {
  docker compose -f "$EDGE/compose.yaml" ps || true
  nft list table inet infra | head -n 3 || true
  fail2ban-client status || true
  tailscale status --json 2>/dev/null | jq -r '"tailscale: " + (.BackendState // "?") + " tags=" + ((.Self.Tags // []) | join(","))' || true
  curl -fsS --max-time 10 -o /dev/null -w 'vpn health: %{http_code}\n' "https://vpn.${DOMAIN}/health" || echo "vpn health: falhou"
}

# BOOTSTRAP_SOURCE_ONLY=1 (usado pelo teste): só define as funções. Não usa BASH_SOURCE, que
# fica vazio quando o script vem por `bash -s` (é assim que o deploy o roda).
if [[ "${BOOTSTRAP_SOURCE_ONLY:-0}" != 1 ]]; then
  cmd="${1:-}"; shift || true
  case "$cmd" in
    create-admin) create_admin "$@" ;;
    sudoers-admin) sudoers_admin ;;
    prepare) prepare ;;
    confirm-firewall) confirm_firewall ;;
    gen) gen ;;
    up) up ;;
    join-tailnet) join_tailnet ;;
    lock-ssh) lock_ssh ;;
    status) status ;;
    *) die "uso: bootstrap.sh {create-admin CHAVE|sudoers-admin|prepare|confirm-firewall|gen|up|join-tailnet|lock-ssh|status}" ;;
  esac
fi
