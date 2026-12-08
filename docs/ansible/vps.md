# vps: a VPS (Headscale, Authelia, Caddy, apps e o Redis da sessão)

> **LEGADO:** o `deploy.sh`, o `deploy_runner.py` e o `deploy.yaml` desta pasta são substituídos por
> [`ansible/`](../ansible/ansible.md) (roles públicos; inventário, variáveis e provedor na instância).
> Continuam no repo até o Ansible provar na VPS; só então uma fatia própria os apaga.

## Ansible (padrão da VPS)

Features da VPS, na ordem (`instance/ansible/inventory/host_vars/vps/features.yml`): `bootstrap`,
`checkout`, `base`, `secrets`, `vps_host`, `firewall`, `stacks`, `tailnet`, `ssh_lock`.

| Antes (`bootstrap.sh` / `deploy.sh`) | Agora |
|---|---|
| `create-admin` | role `bootstrap` (`--tags bootstrap`, 1.ª vez como root) |
| `prepare`: pacotes, docker, tailscale, sshd só com chave, fail2ban, timer, pastas | roles `checkout` e `base` (`base_dirs`, `base_files`, `base_units` na instância) |
| segredos do cofre e gerados (`gen`) | role `secrets` (sops no controlador) |
| Caddyfile, senha do Redis, `requirepass.conf`, digests OIDC, `agent.env` do Beszel, vigia do NAS | role **`vps_host`**; backup é opt-in por `vps_host_backup_enabled` |
| nftables com reversor de 120 s e confirmação por conexão nova | role `firewall` (tag `firewall`, sem `never`: roda no deploy inteiro quando a instância lista o role; a tag só estreita) |
| `up` + `config-restart.sh`; `render.py` (policy, `internal.caddy`, `apps.json`, `extra-records.json`) | role `stacks` (render no controlador por `stacks_render_*`) |
| `join-tailnet` / `lock-ssh` | roles `tailnet` / `ssh_lock` (`--tags`, com `never`) |

Só `bootstrap`, `tailnet` e `ssh_lock` levam tag `never` (podem tirar o acesso à máquina). O `firewall`
e o resto rodam no deploy inteiro quando a instância lista o role; as tags usadas nos comandos da ordem
de aplicação abaixo só estreitam o passo.

O `vps_host` não toca firewall nem sshd, não tem tag `never` e é idempotente: sudoers validados com
`visudo -cf`, segredos só por `lookup` do sops ou gerados na VPS (`no_log: true`, nada em argv), o
snippet e os digests só refeitos quando faltam ou o segredo é mais novo. O sudoers e o drop-in do
vigia levam o IP do NAS da instância (`vps_host_nas_ip`); quando `vps_host_backup_enabled` está ativo,
a chave do NAS no `authorized_keys` do admin entra com comando forçado e `from=`
(`vps_host_backup_pubkey`, `vps_host_backup_from`), com o sudoers
`91-backup-vps` liberando só aquele comando. O IP público da VPS nunca entra no repo: antes do
`ssh_lock` passe `-e ansible_host=<ip>` na linha de comando.

Ordem de aplicação (da pessoa, da pasta pública `ansible/`; `-C`/`--check --diff` antes de cada passo):

```sh
INV=../instance/ansible/inventory
P=playbooks/site.yml
ANSIBLE_INVENTORY=$INV ansible-playbook $P --check --diff --tags base,checkout,secrets,vps_host
ANSIBLE_INVENTORY=$INV ansible-playbook $P -e ansible_host=<ip-publico> -e ansible_user=root --tags bootstrap -k
ANSIBLE_INVENTORY=$INV ansible-playbook $P -K --tags checkout,base,secrets,vps_host
ANSIBLE_INVENTORY=$INV ansible-playbook $P -K --tags firewall
ANSIBLE_INVENTORY=$INV ansible-playbook $P -K --tags stacks
ANSIBLE_INVENTORY=$INV ansible-playbook $P -K --tags tailnet
ANSIBLE_INVENTORY=$INV ansible-playbook $P -K --tags ssh_lock
```

Pendências na instância (valores `CHANGEME`, o preflight reprova até preencher):
`checkout_repo_url`, `vps_host_nas_ip` (`host_vars/vps/vars.yml`) e os campos de `versions.lock.yml`.
O backup fica desligado até a chave pública do NAS ser configurada e `vps_host_backup_enabled` ativado.
Antes do `ssh_lock`: `vps_recovery_path`
(texto do caminho de volta pelo console do provedor, com a data do teste; sem ele o preflight recusa).
A conexão de confirmação do `ssh_lock` usa o que o inventário declara: aponte para o IP da tailnet.
Opcionais: `vps_host_watch_topic_key`
(tópico do ntfy no cofre; vazio = copiar `/etc/infra/secrets/alerts/public-topic` à mão) e
`vps_host_beszel_env_file` (arquivo local com `BESZEL_KEY=`).

Limites conhecidos: o `render.py` não tem opção de omitir o bloco `tests` da policy (o legado fazia isso
no primeiro deploy com `jq`); se o Headscale recusar a policy antes dos usuários existirem, aplique a
primeira vez sem `policy.hujson` em `stacks_render_outputs`. IPs da tailnet continuam literais
(placeholders `192.0.2.x`) em `services/vps/edge/compose.yaml`, `nftables/infra.nft` e `vps.yaml`.

A VPS `<IP-publico-VPS>`, nó `<IP-tailnet>` (`tag:proxy`) da tailnet. Atende só `vpn.`, `auth.` e `apps.`;
os serviços da casa ficam no Caddy do nó dono do host (NAS). Esta pasta
é dona do estado-alvo da VPS: policy, pessoas, deploy, firewall e units; a definição do stack fica em
`services/vps/edge/`. Nada é aplicado
sozinho: cada modo é um comando seu.

## Mapa

| Caminho | O que é |
|---|---|
| `cloud-init/user-data.yaml` | Base do cloud-init: pacotes e o usuário `admin`. O resto (docker, nftables, fail2ban, sshd, timers, stack) é o deploy que aplica. |
| `cloud-init/bootstrap.sh` | Roda **na VPS** como root; comandos idempotentes (`create-admin`, `prepare`, `confirm-firewall`, `gen`, `up`, `join-tailnet`, `lock-ssh`, `status`). O `gen` também gera a senha do Redis da sessão. |
| `cloud-init/config-restart.sh` | Reinicia Authelia e Headscale quando a config deles muda (o `compose up -d` sozinho não recria por bind mount). |
| `cloud-init/units/` | `infra-sync.{service,timer}` (roda o `node-map.sh` a cada minuto) e `watch-nas.{service,timer}` (vigia do NAS). |
| `host/` | A config da máquina que a stack monta: `caddy/`, `headscale/`, `apps/`, `redis/`, `nftables/`, `fail2ban/`, `bin/` e `sudoers.d/`. A definição do stack e a config do Authelia estão em `services/vps/edge/`. Ver [`vps/host.md`](vps/host.md). |
| `scripts/` | `render.py` (policy, grants, `extra-records.json`, `apps.json`, `internal.caddy`), `deploy.sh`, `acl-probe.sh`, `guests.py` e `tests/`. Ver [`vps/scripts.md`](vps/scripts.md). |
| `vps.yaml` | Catálogo de apps da VPS (placeholder de IP `192.0.2.6`); o IP real vem de `instance/redemoinho.conf` (`VPS_TAILNET_IP`), passado ao render pelo deploy. |
| `people.yaml` | Pessoas, grupos (`admins`, `guest`) e tags (`tag:homedesktop` e `tag:homenas` -> `admins`). |

## Entradas e deploy

- O render daqui **só lê** `ansible/files/desktop/services.yaml` (catálogo dos serviços da casa); o dono
  desse arquivo é `ansible/files/desktop/`. `vps.yaml` e `people.yaml` são desta pasta.
- Deploy da VPS por SSH: `ansible/scripts/vps/deploy.sh --dry-run` (lista arquivos, policy e
  presença das chaves, sem valores), depois `deploy.sh`. Ordem completa, segredos, firewall e o
  roteiro de volta pelo console VNC: [`vps/scripts.md`](vps/scripts.md).
- Manifesto e plano JSON: `ansible/files/vps/deploy.yaml` declara repos, units, drop-ins,
  arquivos, stack e pacotes no schema comum (`tools/deploy-kit/deploy_kit/`). `scripts/deploy_runner.py
  --plan --json` lê o estado real por `ssh vps`; `--offline` lista o manifesto sem transporte; e
  `deploy.sh --dry-run --json` entrega o mesmo plano em JSON. O `--apply --json` do runner roda o
  `deploy.sh` fixo (nenhum comando vem do manifesto). O detalhe do schema está em
  [`../deploy.md`](deploy.md).
