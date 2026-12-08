#!/usr/bin/env bash
#
# Teste de espelho: compara, byte a byte, cada arquivo instalado no NAS com a sua fonte no repo, e confere
# que o clone que o NAS roda (/srv/redemoinho) está no mesmo commit que este, sem mudança local, com o
# origin no repo público e o `core.sshCommand` da deploy key.
# Lê o NAS por `ssh nas` (só leitura: `sudo cat`). Não grava nada no NAS e não imprime conteúdo:
# só o caminho e o veredito. Segredo (.env, rclone.conf, credencial de app) não está na lista, de propósito.
#
# Uso (da raiz do repo, à mão):   bash tools/desktop/redemoinho-cli/deploy/nas/test-mirror.sh
# Sai com 0 se tudo for igual; 1 se algo difere ou não pôde ser lido.
#
# Os pares são: caminho no NAS | caminho no repo (relativo à raiz). Quem instala o arquivo no NAS, e
# como, está em `docs/ansible/nas.md`. O resto (units e composes apontam para /srv/redemoinho) é o clone
# do repo público, que o `redemoinho deploy nas` avança a cada deploy.
set -u

# O sudo do NAS é estreito: autentica uma vez e o timestamp global vale para os `sudo cat` sem tty.
if ! ssh -t nas sudo -v; then
  echo "ERRO    sudo  (autentique com: ssh -t nas sudo -v)" >&2
  exit 1
fi

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../../../.." && pwd)"

# Remote e chave esperados vêm do manifesto: o teste não repete a URL nem o comando SSH.
manifest="$(python3 - "$REPO" <<'PY'
import sys
from pathlib import Path

import yaml

root = Path(sys.argv[1])
real = root / "instance" / "hosts" / "nas" / "deploy.yaml"
if not real.is_file():
    sys.exit(f"ERRO: falta {real} (manifesto real; ver docs/ansible/nas.md)")
data = yaml.safe_load(real.read_text(encoding="utf-8")) or {}
core = next((r for r in data.get("repos") or [] if r.get("name") == "core"), None)
if core is None:
    sys.exit("ERRO: manifesto sem o repo core")
print(core.get("remote") or "", "", sep="\t")
PY
)"
IFS=$'\t' read -r expected_remote expected_ssh <<<"$manifest"

PAIRS=(
  # instalados no sistema (cópia, como o README diz)
  "/etc/docker/daemon.json|ansible/files/nas/etc/docker/daemon.json"
  # sudoers é template do role `nas` (nas_apps_root): não é cópia byte a byte, fica fora.
  "/etc/nftables.conf|ansible/files/nas/etc/nftables.conf"
  "/etc/nftables-lan.nft|instance/hosts/nas/etc/nftables-lan.nft"
  "/etc/redemoinho/nas-dns-ll.env|instance/hosts/nas/etc/nas-dns-ll.env"
  "/etc/resolv.conf.head|ansible/files/nas/etc/resolv.conf.head"
  "/etc/systemd/system/nas-dns-ll.service|ansible/files/nas/etc/systemd/system/nas-dns-ll.service"
  "/etc/systemd/system/nftables.service.d/nas.conf|ansible/files/nas/etc/systemd/system/nftables.service.d/nas.conf"
  "/etc/ssh/sshd_config.d/10-sem-senha.conf|ansible/files/nas/etc/ssh/sshd_config.d/10-sem-senha.conf"
  "/etc/systemd/system/nas-backup.service|services/nas/backup/systemd/nas-backup.service"
  "/etc/systemd/system/nas-backup.timer|services/nas/backup/systemd/nas-backup.timer"
  "/etc/systemd/system/ntfy-heartbeat.service|services/nas/ntfy/systemd/ntfy-heartbeat.service"
  "/etc/systemd/system/ntfy-heartbeat.timer|services/nas/ntfy/systemd/ntfy-heartbeat.timer"
  "/etc/systemd/system/watch-vps.service|ansible/files/nas/systemd/watch-vps.service"
  "/etc/systemd/system/watch-vps.timer|ansible/files/nas/systemd/watch-vps.timer"
  # Os stacks de mídia saíram para o repo `redemoinho-extras` e não são espelhados aqui.
  # cupsd.conf é renderizado do .in pelo install.sh (IP e rede da instância): não é cópia, fica fora.
  # usuário nas (systemd --user)
  "/home/admin/.config/systemd/user/caddy-sync.service|ansible/files/desktop/systemd/caddy-sync.service"
  "/home/admin/.config/systemd/user/caddy-sync.timer|ansible/files/desktop/systemd/caddy-sync.timer"
  "/home/admin/.config/systemd/user/caddy-sync.service.d/nas.conf|ansible/files/nas/systemd/user/caddy-sync.service.d/nas.conf"
  "/home/admin/.config/systemd/user/uptime-kuma-watchdog.service|services/nas/uptime-kuma/systemd/uptime-kuma-watchdog.service"
  "/home/admin/.config/systemd/user/uptime-kuma-watchdog.timer|services/nas/uptime-kuma/systemd/uptime-kuma-watchdog.timer"
  # dado (não é código): o .stignore da pasta Biblioteca do Syncthing, instalado à mão
  "${NAS_MEDIA_ROOT:?defina NAS_MEDIA_ROOT: raiz do disco de mídia no NAS (docs/ansible/nas.md)}/Apps/syncthing/Biblioteca/.stignore|services/nas/syncthing/stignore"
)

ok=0; diff=0; erro=0
for par in "${PAIRS[@]}"; do
  host="${par%%|*}"; rel="${par#*|}"
  src="$REPO/$rel"
  if [[ ! -f "$src" ]]; then
    echo "ERRO    $host  (fonte não existe no repo: $rel)"; erro=$((erro+1)); continue
  fi
  ssh -o BatchMode=yes nas "sudo cat '$host'" | cmp -s - "$src"
  st=("${PIPESTATUS[@]}")
  if [[ ${st[0]} -ne 0 ]]; then
    echo "ERRO    $host  (ssh/sudo falhou)"; erro=$((erro+1))
  elif [[ ${st[1]} -eq 0 ]]; then
    echo "IGUAL   $host"; ok=$((ok+1))
  else
    echo "DIFERE  $host  (repo: $rel)"; diff=$((diff+1))
  fi
done

# o clone do NAS: mesmo commit que o HEAD local, sem mudança local, origin no repo público e
# `core.sshCommand` apontando para a deploy key declarada no manifesto.
local_head="$(git -C "$REPO" rev-parse HEAD)"
nas_state="$(ssh -o BatchMode=yes nas '
  git -C /srv/redemoinho rev-parse HEAD || exit 1
  git -C /srv/redemoinho status --porcelain | wc -l
  git -C /srv/redemoinho remote get-url origin 2>/dev/null || true
  git -C /srv/redemoinho config --get core.sshCommand 2>/dev/null || true
')"
nas_head="$(sed -n 1p <<<"$nas_state")"
nas_dirty="$(sed -n 2p <<<"$nas_state")"
nas_origin="$(sed -n 3p <<<"$nas_state")"
nas_ssh="$(sed -n 4p <<<"$nas_state")"
if [[ -z "$nas_head" ]]; then
  echo "ERRO    /srv/redemoinho  (ssh/git falhou)"; erro=$((erro+1))
else
  why=()
  [[ "$nas_head" == "$local_head" ]] || why+=("NAS ${nas_head:0:12}, local ${local_head:0:12}")
  [[ "$nas_dirty" == "0" ]] || why+=("$nas_dirty mudança(s) local(is) no NAS")
  [[ "$nas_origin" == "$expected_remote" ]] || why+=("origin ${nas_origin:-ausente}")
  [[ -z "$expected_ssh" || "$nas_ssh" == "$expected_ssh" ]] || why+=("core.sshCommand difere")
  if [[ ${#why[@]} -eq 0 ]]; then
    echo "IGUAL   /srv/redemoinho  (${local_head:0:12})"; ok=$((ok+1))
  else
    joined=""
    for reason in "${why[@]}"; do joined+="${joined:+; }$reason"; done
    printf 'DIFERE  /srv/redemoinho  (%s)\n' "$joined"
    diff=$((diff+1))
  fi
fi

echo "---"
echo "iguais: $ok   diferentes: $diff   erros: $erro   de $(( ${#PAIRS[@]} + 1 ))"
[[ $diff -eq 0 && $erro -eq 0 ]]
