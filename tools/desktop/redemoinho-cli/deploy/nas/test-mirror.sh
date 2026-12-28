#!/usr/bin/env bash
#
# Teste de espelho: compara, byte a byte, cada arquivo instalado no NAS com a sua fonte no repo, e confere
# que a arvore publicada em /srv/redemoinho tem o sha256 do que este checkout publicaria (arvore de trabalho),
# sem clone nem git no NAS.
# Lê o NAS por `ssh nas` (só leitura: `sudo cat`). Não grava nada no NAS e não imprime conteúdo:
# só o caminho e o veredito. Segredo (.env, rclone.conf, credencial de app) não está na lista, de propósito.
#
# Uso (da raiz do repo, à mão):   bash tools/desktop/redemoinho-cli/deploy/nas/test-mirror.sh
# Sai com 0 se tudo for igual; 1 se algo difere ou não pôde ser lido.
#
# Os pares são: caminho no NAS | caminho no repo (relativo à raiz). Quem instala o arquivo no NAS, e
# como, está em `docs/ansible/nas.md`. O resto (units e composes apontam para /srv/redemoinho) é a
# arvore que o `redemoinho deploy nas` publica a cada deploy.
set -u

# O sudo do NAS é estreito: autentica uma vez e o timestamp global vale para os `sudo cat` sem tty.
if ! ssh -t nas sudo -v; then
  echo "ERRO    sudo  (autentique com: ssh -t nas sudo -v)" >&2
  exit 1
fi

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../../../.." && pwd)"

PAIRS=(
  # instalados no sistema (cópia, como o README diz)
  "/etc/docker/daemon.json|ansible/files/local-server/etc/docker/daemon.json"
  # sudoers é template do role `nas` (local_server_apps_root): não é cópia byte a byte, fica fora.
  "/etc/nftables.conf|ansible/files/local-server/etc/nftables.conf"
  "/etc/nftables-lan.nft|instance/hosts/nas/etc/nftables-lan.nft"
  "/etc/redemoinho/nas-dns-ll.env|instance/hosts/nas/etc/nas-dns-ll.env"
  "/etc/resolv.conf.head|ansible/files/local-server/etc/resolv.conf.head"
  "/etc/systemd/system/nas-dns-ll.service|ansible/files/local-server/etc/systemd/system/nas-dns-ll.service"
  "/etc/systemd/system/nftables.service.d/nas.conf|ansible/files/local-server/etc/systemd/system/nftables.service.d/nas.conf"
  "/etc/ssh/sshd_config.d/10-sem-senha.conf|ansible/files/local-server/etc/ssh/sshd_config.d/10-sem-senha.conf"
  "/etc/systemd/system/nas-backup.service|services/local-server/backup/systemd/nas-backup.service"
  "/etc/systemd/system/nas-backup.timer|services/local-server/backup/systemd/nas-backup.timer"
  "/etc/systemd/system/ntfy-heartbeat.service|services/local-server/ntfy/systemd/ntfy-heartbeat.service"
  "/etc/systemd/system/ntfy-heartbeat.timer|services/local-server/ntfy/systemd/ntfy-heartbeat.timer"
  "/etc/systemd/system/watch-vps.service|ansible/files/local-server/systemd/watch-vps.service"
  "/etc/systemd/system/watch-vps.timer|ansible/files/local-server/systemd/watch-vps.timer"
  # Os stacks de mídia saíram para o repo `redemoinho-extras` e não são espelhados aqui.
  # cupsd.conf é renderizado do .in pelo install.sh (IP e rede da instância): não é cópia, fica fora.
  # usuário nas (systemd --user)
  "/home/admin/.config/systemd/user/caddy-sync.service|ansible/files/trusted-device/systemd/caddy-sync.service"
  "/home/admin/.config/systemd/user/caddy-sync.timer|ansible/files/trusted-device/systemd/caddy-sync.timer"
  "/home/admin/.config/systemd/user/caddy-sync.service.d/nas.conf|ansible/files/local-server/systemd/user/caddy-sync.service.d/nas.conf"
  "/home/admin/.config/systemd/user/uptime-kuma-watchdog.service|services/local-server/uptime-kuma/systemd/uptime-kuma-watchdog.service"
  "/home/admin/.config/systemd/user/uptime-kuma-watchdog.timer|services/local-server/uptime-kuma/systemd/uptime-kuma-watchdog.timer"
  # dado (não é código): o .stignore da pasta Biblioteca do Syncthing, instalado à mão
  "${NAS_MEDIA_ROOT:?defina NAS_MEDIA_ROOT: raiz do disco de mídia no NAS (docs/ansible/nas.md)}/Apps/syncthing/Biblioteca/.stignore|services/local-server/syncthing/stignore"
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

# A arvore publicada: o selo `.redemoinho-artifact` guarda o sha256 da arvore de trabalho.
local_sum="$(tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner --format=gnu \
  --exclude=.git --exclude=.venv --exclude=instance --exclude=extras --exclude=backlog --exclude=dist \
  --exclude=backups --exclude=repos --exclude=models --exclude=__pycache__ --exclude=.pytest_cache \
  --exclude=.mypy_cache --exclude=.ruff_cache --exclude='*.pyc' \
  -cf - -C "$REPO" . | sha256sum | cut -d' ' -f1)"
nas_stamp="$(ssh -o BatchMode=yes nas 'cat /srv/redemoinho/.redemoinho-artifact 2>/dev/null' || true)"
nas_sum="$(sed -n 1p <<<"$nas_stamp")"
nas_note="$(sed -n 2p <<<"$nas_stamp")"
if [[ -z "$nas_sum" ]]; then
  echo "ERRO    /srv/redemoinho  (sem selo do artefato; rode: redemoinho deploy nas)"; erro=$((erro+1))
elif [[ "$nas_sum" == "$local_sum" ]]; then
  echo "IGUAL   /srv/redemoinho  (${nas_note:-worktree})"; ok=$((ok+1))
else
  echo "DIFERE  /srv/redemoinho  (NAS ${nas_sum:0:12}, local ${local_sum:0:12})"
  diff=$((diff+1))
fi

echo "---"
echo "iguais: $ok   diferentes: $diff   erros: $erro   de $(( ${#PAIRS[@]} + 1 ))"
[[ $diff -eq 0 && $erro -eq 0 ]]
