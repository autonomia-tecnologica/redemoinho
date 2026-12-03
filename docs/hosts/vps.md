# vps: a VPS (Headscale, Authelia, Caddy, apps e o Redis da sessão)

> **LEGADO:** o `deploy.sh`, o `deploy_runner.py` e o `deploy.yaml` desta pasta são substituídos por
> [`ansible/`](../ansible/ansible.md) (roles públicos; inventário, variáveis e provedor na instância).
> Continuam no repo até o Ansible provar na VPS; só então uma fatia própria os apaga.

A VPS `<IP-publico-VPS>`, nó `<IP-tailnet>` (`tag:proxy`) da tailnet. Atende só `vpn.`, `auth.` e `apps.`;
os serviços da casa ficam no Caddy do nó dono do host (NAS; o do desktop atende só `opencode.`). Esta pasta
é dona do estado-alvo da VPS: stack, policy, pessoas, deploy, firewall e units. Nada é aplicado
sozinho: cada modo é um comando seu.

## Mapa

| Caminho | O que é |
|---|---|
| `cloud-init/user-data.yaml` | Base do cloud-init: pacotes e o usuário `admin`. O resto (docker, nftables, fail2ban, sshd, timers, stack) é o deploy que aplica. |
| `cloud-init/bootstrap.sh` | Roda **na VPS** como root; comandos idempotentes (`create-admin`, `prepare`, `confirm-firewall`, `gen`, `up`, `join-tailnet`, `lock-ssh`, `status`). O `gen` também gera a senha do Redis da sessão. |
| `cloud-init/config-restart.sh` | Reinicia Authelia e Headscale quando a config deles muda (o `compose up -d` sozinho não recria por bind mount). |
| `cloud-init/units/` | `infra-sync.{service,timer}` (roda o `node-map.sh` a cada minuto) e `watch-nas.{service,timer}` (vigia do NAS). |
| `host/` | A stack da VPS: Caddy, Authelia, Headscale, app `apps`, agente do Beszel, Redis da sessão, `nftables/`, `fail2ban/`, `bin/` e `sudoers.d/`. Ver [`vps/host.md`](vps/host.md). |
| `scripts/` | `render.py` (policy, grants, `extra-records.json`, `apps.json`, `internal.caddy`), `deploy.sh`, `acl-probe.sh`, `guests.py` e `tests/`. Ver [`vps/scripts.md`](vps/scripts.md). |
| `vps.yaml` | IP da VPS na tailnet e os apps que rodam nela. |
| `people.yaml` | Pessoas, grupos (`admins`, `guest`) e tags (`tag:homedesktop` e `tag:homenas` -> `admins`). |

## Entradas e deploy

- O render daqui **só lê** `hosts/desktop/services.yaml` (catálogo dos serviços da casa); o dono
  desse arquivo é `hosts/desktop/`. `vps.yaml` e `people.yaml` são desta pasta.
- Deploy da VPS por SSH: `hosts/vps/scripts/deploy.sh --dry-run` (lista arquivos, policy e
  presença das chaves, sem valores), depois `deploy.sh`. Ordem completa, segredos, firewall e o
  roteiro de volta pelo console VNC: [`vps/scripts.md`](vps/scripts.md).
- Manifesto e plano JSON: `hosts/vps/deploy.yaml` declara repos, units, drop-ins,
  arquivos, stack e pacotes no schema comum (`tools/deploy-kit/deploy_kit/`). `scripts/deploy_runner.py
  --plan --json` lê o estado real por `ssh vps`; `--offline` lista o manifesto sem transporte; e
  `deploy.sh --dry-run --json` entrega o mesmo plano em JSON. O `--apply --json` do runner roda o
  `deploy.sh` fixo (nenhum comando vem do manifesto). O detalhe do schema está em
  [`../deploy.md`](deploy.md).
