#!/usr/bin/env bash
#
# Teste de espelho: compara, byte a byte, cada arquivo instalado no NAS com a sua fonte no repo, e confere
# que o clone que o NAS roda (/srv/redemoinho) está no mesmo commit que este e sem mudança local.
# Lê o NAS por `ssh nas` (só leitura: `sudo cat`). Não grava nada no NAS e não imprime conteúdo:
# só o caminho e o veredito. Segredo (.env, rclone.conf, immich.json) não está na lista, de propósito.
#
# Uso (da raiz do repo, à mão):   bash hosts/nas/test-espelho.sh
# Sai com 0 se tudo for igual; 1 se algo difere ou não pôde ser lido.
#
# Os pares são: caminho no NAS | caminho no repo (relativo à raiz). Quem instala o arquivo no NAS, e
# como, está em hosts/nas/README.md. O resto (units e composes apontam para /srv/redemoinho) é o clone
# do repo, que o hook post-receive do remote atualiza a cada push.
set -u

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
PAIRS=(
  # instalados no sistema (cópia, como o README diz)
  "/etc/docker/daemon.json|hosts/nas/etc/docker/daemon.json"
  "/etc/sudoers.d/nas|hosts/nas/etc/sudoers.d/nas"
  "/etc/nftables.conf|hosts/nas/etc/nftables.conf"
  "/etc/resolv.conf.head|hosts/nas/etc/resolv.conf.head"
  "/etc/systemd/system/nas-dns-ll.service|hosts/nas/etc/systemd/system/nas-dns-ll.service"
  "/etc/systemd/system/nftables.service.d/nas.conf|hosts/nas/etc/systemd/system/nftables.service.d/nas.conf"
  "/etc/ssh/sshd_config.d/10-sem-senha.conf|hosts/nas/etc/ssh/sshd_config.d/10-sem-senha.conf"
  "/etc/systemd/system/nas-backup.service|services/backup/systemd/nas-backup.service"
  "/etc/systemd/system/nas-backup.timer|services/backup/systemd/nas-backup.timer"
  "/etc/systemd/system/ntfy-heartbeat.service|services/ntfy/systemd/ntfy-heartbeat.service"
  "/etc/systemd/system/ntfy-heartbeat.timer|services/ntfy/systemd/ntfy-heartbeat.timer"
  "/etc/systemd/system/watch-vps.service|hosts/nas/systemd/watch-vps.service"
  "/etc/systemd/system/watch-vps.timer|hosts/nas/systemd/watch-vps.timer"
  "/etc/systemd/system/docker.service.d/requires-media.conf|services/media/systemd/docker-requires-media.conf"
  "/etc/systemd/system/gluetun-watch.service|services/media/systemd/gluetun-watch.service"
  "/etc/cups/cupsd.conf|services/cups/etc/cups/cupsd.conf"
  "/usr/share/cups/drv/<arquivo-driver>.drv|services/cups/etc/cups/drv/<arquivo-driver>.drv"
  # hook do remote git (atualiza /srv/redemoinho a cada push)
  "/home/fulano/Apps/git/redemoinho.git/hooks/post-receive|hosts/nas/git/post-receive"
  # link para o script do repo (/srv/redemoinho)
  "/usr/local/sbin/backup-mount|services/immich/bin/backup-mount.sh"
  # usuário nas (systemd --user)
  "/home/exemplo/.config/systemd/user/caddy-sync.service|hosts/desktop/systemd/caddy-sync.service"
  "/home/exemplo/.config/systemd/user/caddy-sync.timer|hosts/desktop/systemd/caddy-sync.timer"
  "/home/exemplo/.config/systemd/user/caddy-sync.service.d/nas.conf|hosts/nas/systemd/user/caddy-sync.service.d/nas.conf"
  "/home/exemplo/.config/systemd/user/uptime-kuma-vigia.service|services/uptime-kuma/systemd/uptime-kuma-vigia.service"
  "/home/exemplo/.config/systemd/user/uptime-kuma-vigia.timer|services/uptime-kuma/systemd/uptime-kuma-vigia.timer"
  # dado (não é código): o .stignore da pasta Biblioteca do Syncthing, instalado à mão
  "/home/fulano/Apps/syncthing/Biblioteca/.stignore|services/syncthing/stignore"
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

# o clone do NAS: mesmo commit que o HEAD local e sem mudança local
local_head="$(git -C "$REPO" rev-parse HEAD)"
nas_state="$(ssh -o BatchMode=yes nas 'git -C /srv/redemoinho rev-parse HEAD && git -C /srv/redemoinho status --porcelain | wc -l')"
nas_head="$(sed -n 1p <<<"$nas_state")"; nas_dirty="$(sed -n 2p <<<"$nas_state")"
if [[ -z "$nas_head" ]]; then
  echo "ERRO    /srv/redemoinho  (ssh/git falhou)"; erro=$((erro+1))
elif [[ "$nas_head" != "$local_head" || "$nas_dirty" != "0" ]]; then
  echo "DIFERE  /srv/redemoinho  (NAS ${nas_head:0:12}, local ${local_head:0:12}, $nas_dirty mudança(s) local(is) no NAS)"; diff=$((diff+1))
else
  echo "IGUAL   /srv/redemoinho  (${local_head:0:12})"; ok=$((ok+1))
fi

echo "---"
echo "iguais: $ok   diferentes: $diff   erros: $erro   de $(( ${#PAIRS[@]} + 1 ))"
[[ $diff -eq 0 && $erro -eq 0 ]]
