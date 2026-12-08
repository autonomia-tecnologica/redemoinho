#!/usr/bin/env bash
# Deploy da VPS (IPs do conf único) por SSH; a 22 pública está fechada.
# Roda no desktop. O estado-alvo está em ../cloud-init/ e ../host/ (config da máquina) e em
# services/vps/edge/ (o compose da borda e a config do Authelia); o que roda na VPS é
# ../cloud-init/bootstrap.sh (copiado para /srv/infra/cloud-init/).
#
# Modos (um por execução):
#   --dry-run          lista arquivos e chaves de segredo (sem valores). Não toca a VPS.
#                      Com --json, delega o plano ao deploy_runner.py (JSON puro).
#   --bootstrap        1.ª vez: entra como root (pede senha) e cria o admin com a chave pública.
#   (sem flag)         sincroniza, prepara o host, grava segredos, gera o que falta e sobe o stack.
#   --join-tailnet     registra a VPS na tailnet como tag:proxy (exige o user Fulano no Headscale).
#   --lock-ssh         fecha o sshd e a 22 pública. Só roda se o acesso pela tailnet funcionar.
#
# Firewall: o prepare carrega o nftables com um reversor (120 s). O deploy abre um ssh novo
# e só então roda confirm-firewall (cancela o reversor e grava para o boot). Sem o ssh novo,
# o deploy para antes de gravar segredos.
#
# Sudo: o admin pede a senha do sudo (sudoers com senha; só `bootstrap.sh status` roda sem ela).
# O deploy pede a senha UMA vez, no terminal (sem eco), confere com `sudo -v` antes de qualquer
# passo e a guarda só em memória. Ela vai ao remoto pelo stdin do ssh, como primeira linha do
# `sudo -S -p ''`; nunca em argv, variável de ambiente ou arquivo. Nos passos com dados por pipe
# (tar da árvore, segredos), a senha vai antes dos dados no mesmo stdin.
#
# Opções:
#   --com-testes      (com o modo padrão) envia a policy com o bloco `tests`. Sem a flag,
#                      o primeiro deploy sobe sem `tests`: eles citam users e nós que ainda não existem.
#
# Valores da casa: DOMAIN, VPS, VPS_TAILNET_IP, VPS_PUBLIC_IP, TAILNET_IP_PC, TAILNET_IP_NAS,
# VPS_ADMIN_USERS, VPS_GUEST_USERS e VPS_SUITE_APPS vêm de instance/redemoinho.conf, nunca do
# ambiente nem de vps.yaml. O deploy falha claro quando uma chave falta.
#
# Variáveis (opcionais, caminho/conta): ADMIN_USER, ROOT_USER, PUBKEY_FILE, SECRETS_FILE, BESZEL_ENV_FILE.
#
# Segredos: as chaves de SECRET_MAP vêm de instance/dotfiles/secrets.enc.yaml (sops+age). Tudo chega à
# VPS por pipe (stdin do ssh). Nenhum valor passa por argv, nem aparece na saída. Chave nova
# entra pelo popup (~/Documents/Biblioteca/Tecnologia/README.md: request-secret.sh <chave>), não por este script.
# Agente do Beszel: BESZEL_KEY sai de ~/.config/beszel/.env do desktop (onde roda este
# script; 0600, fora do repo; a linha pública do hub) e vira /etc/infra/secrets/beszel/agent.env na VPS.
# Não está no cofre sops de propósito: a chave é pública e o cofre não muda para isso.
# O Caddy do desktop (desktop.caddy, token DNS e gate) não passa por aqui: é.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"        # .../ansible/scripts/vps
vps="$(cd "$here/../../files/vps" && pwd)"                # .../ansible/files/vps
repo="$(cd "$here/../../.." && pwd)"                         # raiz do checkout (tem dotfiles/)

ADMIN_USER="${ADMIN_USER:-admin}"
ROOT_USER="${ROOT_USER:-root}"
TS_HOSTNAME="${TS_HOSTNAME:-vps}"
PUBKEY_FILE="${PUBKEY_FILE:-$HOME/.ssh/id_ed25519.pub}"
# Todo ssh do script usa só a chave de PUBKEY_FILE (a privada é a pública sem .pub).
ssh() { command ssh -o ConnectTimeout=15 -o ServerAliveInterval=15 -i "${PUBKEY_FILE%.pub}" -o IdentitiesOnly=yes "$@"; }
SECRETS_FILE="${SECRETS_FILE:-$repo/instance/dotfiles/secrets.enc.yaml}"
BESZEL_ENV_FILE="${BESZEL_ENV_FILE:-$HOME/.config/beszel/.env}"
BESZEL_DEST=/etc/infra/secrets/beszel/agent.env
INFRA=/srv/infra

# Chave sops -> arquivo na VPS (modo 0400, root).
SECRET_MAP=(
  "cloudflare_dns01_token|/etc/infra/secrets/caddy/cloudflare_dns01_token"
  "vpn_authelia_users_yml|/srv/vpn/authelia/users.yml"
)
# Gerados na VPS pelo bootstrap.sh gen (nunca saem da VPS).
GENERATED=(authelia_session_secret authelia_storage_key authelia_reset_jwt_secret
  authelia_oidc_hmac_secret authelia_oidc_jwk.pem headscale_oidc_client_secret
  headscale_oidc_client_secret_digest authelia_redis_password redis/requirepass.conf)

die() { echo "deploy: $*" >&2; exit 1; }
usage() { awk 'NR==1{next} /^#/{sub(/^# ?/,""); print; next} {exit}' "${BASH_SOURCE[0]}"; }

# Leitura do conf único (instance/redemoinho.conf). O dono do formato é a CLI; o helper só
# reutiliza o leitor dela. Sem a chave, para antes de qualquer ssh e cita só o nome.
conf_value() {
  local key="$1" mode="$2" value
  if ! value="$(python3 -I "$here/conf_vars.py" ${mode:+"$mode"} "$key" 2>&1)"; then
    die "${value:-falta \`$key\` em instance/redemoinho.conf (nada foi aplicado)}"
  fi
  [[ -n "$value" ]] || die "falta \`$key\` em instance/redemoinho.conf (nada foi aplicado)"
  printf '%s' "$value"
}
conf_var() { conf_value "$1" ""; }
conf_json() { conf_value "$1" "--json"; }

# Senha do sudo do admin: pedida uma vez, só em memória (ver cabeçalho).
SUDO_PW=""
ask_sudo_password() {
  [[ -t 0 ]] || die "a senha do sudo é pedida no terminal: rode o deploy num terminal interativo"
  local pw
  read -rsp "senha do sudo de $ADMIN_USER na VPS (sem eco): " pw
  echo
  [[ -n "$pw" ]] || die "senha vazia"
  SUDO_PW="$pw"
  unset pw
}
# Diz por que o SSH falhou; o stderr do ssh é a fonte, não um palpite. Nunca imprime a senha.
ssh_failure() {
  local err="$1" key="${PUBKEY_FILE%.pub}" detail
  detail="$(printf '%s\n' "$err" | sed -n '$p')"
  if [[ ! -f "$key" ]]; then
    printf 'a chave privada %s não existe (PUBKEY_FILE=%s)' "$key" "$PUBKEY_FILE"
  elif grep -qi 'permission denied (publickey' <<<"$err"; then
    printf 'a chave %s não está autorizada para %s@%s (authorized_keys do admin)' \
      "$key" "$ADMIN_USER" "$VPS"
  elif grep -qi 'host key verification failed' <<<"$err"; then
    printf 'a host key de %s não confere com o known_hosts (confira ~/.ssh/known_hosts)' "$VPS"
  elif grep -qi 'connection timed out\|no route to host\|network is unreachable' <<<"$err"; then
    printf 'a VPS não respondeu em %s:22 pela tailnet (confira a tailnet e o IP)' "$VPS"
  elif grep -qi 'connection refused' <<<"$err"; then
    printf 'o sshd de %s recusou a conexão em :22 (serviço parado ou porta fechada)' "$VPS"
  elif grep -qi 'no such identity\|no such file' <<<"$err"; then
    printf 'o ssh não achou a identidade %s' "$key"
  elif [[ -n "$detail" ]]; then
    printf 'o ssh respondeu: %s' "$detail"
  else
    printf 'o ssh não deu detalhe; confira a chave %s e a rota até %s' "$key" "$VPS"
  fi
}
# Confere a senha antes de qualquer passo: senha errada para aqui, sem tocar na VPS.
# BatchMode=yes garante que a checagem é só por chave: sem chave válida ela falha na hora, em
# vez de pedir senha no terminal e confundir a causa.
check_sudo_password() {
  local err
  [[ -n "$SUDO_PW" ]] || die "senha do sudo não informada"
  if ! err="$(ssh -o BatchMode=yes "$ADMIN_USER@$VPS" true 2>&1 >/dev/null)"; then
    die "SSH para $ADMIN_USER@$VPS falhou: $(ssh_failure "$err") (nada gravado)"
  fi
  printf '%s\n' "$SUDO_PW" | ssh_admin "sudo -S -p '' -v" >/dev/null 2>&1 \
    || die "senha do sudo de $ADMIN_USER recusada pela VPS (nada gravado)"
}
# `-k` força o sudo a pedir de novo: o timestamp do `sudo -v` não pode fazer o sudo ignorar a
# primeira linha e mandar a senha para o tar/segredo. A senha é a primeira linha, sempre.
# O compose da VPS interpola VPN_DOMAIN/VPS_TAILNET_IP (valores do conf, não segredo); o
# `sudo -k` não leva o ambiente local, então eles vão no argv remoto do `env`.
sudo_cmd() {
  local envs="VPN_DOMAIN=$DOMAIN VPS_TAILNET_IP=$VPS_TAILNET_IP"
  printf '%s\n' "$SUDO_PW" | ssh_admin "sudo -k -S -p '' env $envs $1"
}
# Comando remoto com sudo que recebe dados no stdin (stdin de cat): a senha vem antes dos dados.
sudo_pipe() { { printf '%s\n' "$SUDO_PW"; cat; } | ssh_admin "sudo -k -S -p '' $1"; }

mode=deploy
com_testes=0
json=0
while (( $# )); do
  case "$1" in
    --dry-run) mode=dry ;;
    --bootstrap) mode=bootstrap ;;
    --join-tailnet) mode=join ;;
    --lock-ssh) mode=lock ;;
    --com-testes) com_testes=1 ;;
    --json) json=1 ;;
    -h|--help) usage; exit 0 ;;
    *) die "opção desconhecida: $1 (ver --help)" ;;
  esac
  shift
done
if (( json )) && [[ "$mode" != dry ]]; then
  die "--json só vale com --dry-run (plano JSON fora do shell: deploy_runner.py)"
fi
# O plano offline só lê o manifesto público: não depende das chaves da instância.
if [[ "${DEPLOY_SOURCE_ONLY:-0}" != 1 ]] && (( json )); then
  exec python3 -I "$here/deploy_runner.py" --plan --json --offline
fi

# Valores da casa, do conf único. `--help` já saiu acima; todo modo real precisa deles.
VPS="$(conf_var VPS)"
DOMAIN="$(conf_var DOMAIN)"
VPS_TAILNET_IP="$(conf_var VPS_TAILNET_IP)"
VPS_PUBLIC_IP="$(conf_var VPS_PUBLIC_IP)"
TAILNET_IP_PC="$(conf_var TAILNET_IP_PC)"
TAILNET_IP_NAS="$(conf_var TAILNET_IP_NAS)"
VPS_ADMIN_USERS_JSON="$(conf_json VPS_ADMIN_USERS)"
VPS_GUEST_USERS_JSON="$(conf_json VPS_GUEST_USERS)"
VPS_SUITE_APPS_JSON="$(conf_json VPS_SUITE_APPS)"

ssh_admin() { ssh "$ADMIN_USER@$VPS" "$@"; }
# IP da tailnet do conf; o nome vps.ts.<dominio> cai no wildcard do DNS e aponta para o desktop.
ts_host() { printf '%s' "$VPS_TAILNET_IP"; }

# Monta a árvore que vai para a VPS, em um diretório temporário (sem segredos).
stage_tree() {
  local out="$1" gen="$1/.gen"
  local extra_media="$repo/extras/media"
  [[ -d "$extra_media" ]] || extra_media="$repo/../redemoinho-extras/media"
  local extra_catalog="$extra_media/services.yaml"
  local extra_args=()
  [[ -f "$extra_catalog" ]] && extra_args=(--extra-catalog "$extra_catalog")
  mkdir -p "$out/srv/infra/host" "$out/srv/infra/edge" "$out/srv/infra/cloud-init" "$out/srv/vpn/caddy" \
           "$out/srv/vpn/apps" "$out/srv/vpn/headscale" "$gen"
  cp -a "$vps/host/." "$out/srv/infra/host/"
  # A API do painel roda no NAS (arch-135). O host/panel fica no repo só como
  # alternativa e não vai no artefato da VPS.
  rm -rf "$out/srv/infra/host/panel"
  # The edge stack (compose and Authelia config) lives in services/vps/edge/. Stage it beside the
  # machine files; the compose mounts them through MACHINE_CONFIG.
  cp -a "$repo/services/vps/edge/." "$out/srv/infra/edge/"
  cp -a "$vps/cloud-init/." "$out/srv/infra/cloud-init/"
  if [[ -f "$extra_media/authelia/access_control.yml" && -f "$extra_media/authelia/oidc-clients.yml" ]]; then
    python3 -I "$here/merge_extras.py" "$out/srv/infra/edge/authelia/configuration.yml" \
      "$extra_media/authelia/access_control.yml" "$extra_media/authelia/oidc-clients.yml"
  fi
  if [[ -f "$extra_media/authelia/gen.sh" ]]; then
    install -m0755 "$extra_media/authelia/gen.sh" "$out/srv/infra/edge/authelia/gen-extras.sh"
  fi
  if [[ -d "$extra_media/icons" ]]; then
    install -d -m0755 "$out/srv/infra/host/apps/static/icons"
    cp -a "$extra_media/icons/." "$out/srv/infra/host/apps/static/icons/"
  fi
  # O render lê os mesmos valores do conf (inclusive IP público e usuários); assim o vps.yaml
  # público fica só como catálogo/placeholder e nada da casa vaza para o artefato.
  VPN_DOMAIN="$DOMAIN" VPS_TAILNET_IP="$VPS_TAILNET_IP" VPS_PUBLIC_IP="$VPS_PUBLIC_IP" \
  DESKTOP_TAILNET_IP="$TAILNET_IP_PC" NAS_TAILNET_IP="$TAILNET_IP_NAS" \
  VPN_ADMIN_USERS_JSON="$VPS_ADMIN_USERS_JSON" VPN_GUEST_USERS_JSON="$VPS_GUEST_USERS_JSON" \
  VPS_SUITE_APPS_JSON="$VPS_SUITE_APPS_JSON" \
    python3 -I "$here/render.py" "$gen" --domain "$DOMAIN" ${extra_args[@]+"${extra_args[@]}"} >/dev/null
  if (( com_testes )); then
    cp "$gen/policy.hujson" "$out/srv/infra/host/headscale/policy.hujson"
  else
    jq 'del(.tests)' "$gen/policy.hujson" > "$out/srv/infra/host/headscale/policy.hujson"
  fi
  cp "$vps/host/caddy/Caddyfile" "$out/srv/vpn/caddy/Caddyfile"
  cp "$gen/internal.caddy" "$out/srv/vpn/caddy/internal.caddy"
  cp "$gen/apps.json" "$out/srv/vpn/apps/apps.json"
  cp "$gen/extra-records.json" "$out/srv/vpn/headscale/extra-records.json"
  # Lado da VPS do backup: a chave do NAS força este arquivo (authorized_keys do admin).
  install -d -m0755 "$out/srv/infra/backup"
  cp "$repo/services/backup/bin/backup-vps-remote.py" "$out/srv/infra/backup/backup-vps-remote.py"
  rm -rf "$gen"
}

# Só nomes e presença. As chaves do sops ficam em texto claro; nenhum valor é decifrado aqui.
check_secret_keys() {
  [[ -f "$SECRETS_FILE" ]] || die "arquivo de segredos não existe: $SECRETS_FILE"
  local keys=() entry
  for entry in "${SECRET_MAP[@]}"; do keys+=("${entry%%|*}"); done
  python3 -I - "$SECRETS_FILE" "${keys[@]}" <<'PY'
import sys, yaml
data = yaml.safe_load(open(sys.argv[1], encoding="utf-8")) or {}
for k in sys.argv[2:]:
    print(k + "\t" + ("presente" if k in data else "AUSENTE"))
PY
}

# Chave do agente do Beszel: só presença (valor nunca impresso nem em argv).
check_beszel_key() {
  if [[ -f "$BESZEL_ENV_FILE" ]] && grep -q '^BESZEL_KEY=.' "$BESZEL_ENV_FILE"; then
    echo "presente"
  else
    echo "AUSENTE"
  fi
}

put_beszel_key() {
  [[ "$(check_beszel_key)" == presente ]] || die "BESZEL_KEY ausente em $BESZEL_ENV_FILE (ver docs/services/beszel.md)"
  # O valor sai do .env local e entra no ssh por pipe; a linha KEY= é montada aqui, sem eco.
  local val
  val="$(sed -n 's/^BESZEL_KEY=//p' "$BESZEL_ENV_FILE" | head -n 1)"
  printf 'KEY=%s\n' "$val" | sudo_pipe "sh -c 'umask 077; mkdir -p /etc/infra/secrets/beszel && cat > $BESZEL_DEST && chmod 0400 $BESZEL_DEST'"
  unset val
  echo "segredo gravado: beszel (BESZEL_KEY) -> $BESZEL_DEST (valor não exibido)"
}

put_secrets() {
  local entry key dest val
  for entry in "${SECRET_MAP[@]}"; do
    key="${entry%%|*}"; dest="${entry#*|}"
    val="$(sops --decrypt --extract "[\"$key\"]" "$SECRETS_FILE")"
    # Valor em pipe: printf -> stdin do ssh -> cat remoto. Só o caminho vai em argv.
    if [[ "$dest" == /srv/vpn/authelia/users.yml ]]; then
      printf '%s\n' "$val" | sudo_pipe "sh -c 'umask 077; cat > $dest && chmod 0400 $dest'"
    else
      printf '%s' "$val" | sudo_pipe "sh -c 'umask 077; cat > $dest && chmod 0400 $dest'"
    fi
    unset val
    echo "segredo gravado: $key -> $dest (valor não exibido)"
  done
}

# DEPLOY_SOURCE_ONLY=1 (usado pelo teste): só define as funções, sem executar modo algum.
if [[ "${DEPLOY_SOURCE_ONLY:-0}" != 1 ]]; then
case "$mode" in
  dry)
    tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
    stage_tree "$tmp"
    echo "== arquivos (origem local -> destino na VPS)"
    (cd "$tmp" && find srv -type f | sort) | while read -r f; do echo "  $f -> /$f"; done
    echo
    echo "== policy enviada: $( (( com_testes )) && echo 'COM tests' || echo 'SEM tests (primeiro deploy)' )"
    echo
    echo "== segredos (chave sops -> arquivo na VPS; valores não exibidos)"
    check_secret_keys | while IFS=$'\t' read -r k st; do
      dest=""
      for entry in "${SECRET_MAP[@]}"; do [[ "${entry%%|*}" == "$k" ]] && dest="${entry#*|}"; done
      echo "  $k [$st] -> $dest"
    done
    echo
    echo "== gerados na VPS, sem valor (bootstrap.sh gen; só os que faltarem): ${GENERATED[*]}"
    echo
    echo "== agente do Beszel (chave local -> arquivo na VPS; valor não exibido)"
    echo "  BESZEL_KEY [$(check_beszel_key)] de $BESZEL_ENV_FILE -> $BESZEL_DEST"
    echo
    echo "== passos remotos, em ordem (deploy padrão):"
    echo "  sync -> bootstrap.sh prepare -> ssh novo (teste) -> bootstrap.sh confirm-firewall -> segredos -> beszel (agent.env) -> bootstrap.sh gen -> bootstrap.sh up (inclui beszel-agent) -> bootstrap.sh status"
    echo "  (se o ssh novo falhar, o deploy para antes dos segredos e o reversor da VPS desfaz o firewall em 120 s)"
    echo "  depois, à mão: --join-tailnet (com o user Fulano já criado) e --lock-ssh"
    echo
    echo "dry-run: nada enviado à VPS"
    ;;

  bootstrap)
    [[ -f "$PUBKEY_FILE" ]] || die "chave pública não existe: $PUBKEY_FILE (ajuste PUBKEY_FILE)"
    key="$(cat "$PUBKEY_FILE")"
    echo "entrando como $ROOT_USER@$VPS (vai pedir senha)"
    ssh "$ROOT_USER@$VPS" "bash -s -- create-admin $(printf '%q' "$key")" < "$vps/cloud-init/bootstrap.sh"
    ssh_admin true && echo "login do $ADMIN_USER por chave: ok. Agora rode o deploy padrão."
    ;;

  deploy)
    ask_sudo_password
    check_sudo_password
    missing="$(check_secret_keys | awk -F'\t' '$2=="AUSENTE"{print $1}')"
    [[ -z "$missing" ]] || die "segredo ausente em $SECRETS_FILE: $missing (crie com request-secret.sh <chave>, ~/Documents/Biblioteca/Tecnologia/README.md)"
    [[ "$(check_beszel_key)" == presente ]] || die "BESZEL_KEY ausente em $BESZEL_ENV_FILE (ver docs/services/beszel.md)"
    tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
    stage_tree "$tmp"
    echo "== sincronizando árvore"
    tar -C "$tmp" --owner=0 --group=0 -cf - srv | sudo_pipe "tar -C / --no-same-owner -xf -"
    echo "== preparando o host (firewall ativo, com reversor de 120 s)"
    sudo_cmd "$INFRA/cloud-init/bootstrap.sh prepare"
    # Conexão NOVA, de fora, com o firewall já carregado. Só com ela confirmamos: sem ela, o
    # reversor da VPS desfaz a tabela inet infra sozinho em até 120 s.
    echo "== conferindo ssh novo com o firewall ativo"
    if ! ssh -o ConnectTimeout=15 "$ADMIN_USER@$VPS" true; then
      die "sem ssh novo depois do prepare: o firewall não deixou a 22 entrar. Nada foi confirmado; o reversor desfaz a tabela inet infra em até ${NFT_REVERT_SECS:-120} s. Segredos não gravados. Ver scripts/README.md (roteiro de volta)."
    fi
    echo "== ssh novo ok: confirmando o firewall (cancela o reversor e grava para o boot)"
    sudo_cmd "$INFRA/cloud-init/bootstrap.sh confirm-firewall"
    echo "== gravando segredos"
    put_secrets
    echo "== gravando chave do agente do Beszel"
    put_beszel_key
    echo "== gerando o que falta"
    sudo_cmd "$INFRA/cloud-init/bootstrap.sh gen"
    echo "== subindo o stack"
    sudo_cmd "$INFRA/cloud-init/bootstrap.sh up"
    # status é o único comando com NOPASSWD no sudoers do admin; a senha no stdin é ignorada.
    sudo_cmd "$INFRA/cloud-init/bootstrap.sh status"
    ;;

  join)
    ask_sudo_password
    check_sudo_password
    sudo_cmd "$INFRA/cloud-init/bootstrap.sh join-tailnet"
    ;;

  lock)
    # O reload do nftables corta a sessão que não está na tailnet: por isso o acesso
    # é conferido antes, pelo nome da tailnet.
    ssh "$ADMIN_USER@$(ts_host)" true >/dev/null 2>&1 \
      || die "sem SSH pela tailnet ($(ts_host)); não feche a 22 pública. Ver scripts/README.md"
    ask_sudo_password
    printf '%s\n' "$SUDO_PW" | ssh "$ADMIN_USER@$(ts_host)" "sudo -S -p '' $INFRA/cloud-init/bootstrap.sh lock-ssh"
    ;;
esac
fi
