# vps: a VPS, só gateway VPN (Headscale, Caddy de `vpn.` e o repasse do `auth.`)

> O deploy é `redemoinho deploy vps` (Ansible; roles públicos, inventário e valores na instância).
> A lógica executável de render fica em `tools/desktop/redemoinho-cli/deploy/vps/`; os scripts de host
> em `ansible/files/border-server/`. Ver [`vps/scripts.md`](vps/scripts.md).

## Ansible (padrão da VPS)

Features da VPS, na ordem (`instance/ansible/inventory/host_vars/vps/features.yml`): `bootstrap`,
`border_server_sync`, `base`, `secrets`, `border_server_host`, `firewall`, `stacks`, `tailnet`, `ssh_lock`.

| Antes (`bootstrap.sh` / script manual) | Agora |
|---|---|
| `create-admin` | role `bootstrap` (`--tags bootstrap`, 1.ª vez como root) |
| `prepare`: pacotes, docker, tailscale, sshd só com chave, fail2ban, timer, pastas | roles `border_server_sync` (artefato do desktop) e `base` (`base_dirs`, `base_files`, `base_units` na instância) |
| segredos do cofre e gerados (`gen`) | role `secrets` (sops no controlador) |
| Caddyfile, segredo e digest do OIDC do Headscale, guarda do OIDC, `agent.env` do Beszel, vigia do NAS, limpeza do SSO antigo (`border_server_sso_purge`) | role **`border_server_host`**; backup é opt-in por `border_server_host_backup_enabled` |
| nftables com reversor de 120 s e confirmação por conexão nova | role `firewall` (tag `firewall`, sem `never`: roda no deploy inteiro quando a instância lista o role; a tag só estreita) |
| `up` + `config-restart.sh`; `render_border_server.py` (policy, `config.yaml`, `extra-records.json`) | role `stacks` (render no controlador por `stacks_render_*`) |
| `join-tailnet` / `lock-ssh` | roles `tailnet` / `ssh_lock` (`--tags`, com `never`) |

Só `bootstrap`, `tailnet` e `ssh_lock` levam tag `never` (podem tirar o acesso à máquina). O `firewall`
e o resto rodam no deploy inteiro quando a instância lista o role; as tags usadas nos comandos da ordem
de aplicação abaixo só estreitam o passo.

O `border_server_host` não toca firewall nem sshd, não tem tag `never` e é idempotente: sudoers validados com
`visudo -cf`, segredos só por `lookup` do sops ou gerados na VPS (`no_log: true`, nada em argv), o
snippet e os digests só refeitos quando faltam ou o segredo é mais novo. O sudoers e o drop-in do
vigia levam o IP do NAS da instância (`border_server_host_local_server_ip`); quando `border_server_host_backup_enabled` está ativo,
a chave do NAS no `authorized_keys` do admin entra com comando forçado e `from=`
(`border_server_host_backup_pubkey`, `border_server_host_backup_from`), com o sudoers
`91-backup-vps` liberando só aquele comando. O IP público da VPS nunca entra no repo: antes do
`ssh_lock` passe `-e ansible_host=<ip>` na linha de comando.

Ordem de aplicação (da pessoa, da pasta pública `ansible/`; `-C`/`--check --diff` antes de cada passo):

```sh
INV=../instance/ansible/inventory
P=playbooks/site.yml
ANSIBLE_INVENTORY=$INV ansible-playbook $P --check --diff --tags base,border_server_sync,secrets,border_server_host
ANSIBLE_INVENTORY=$INV ansible-playbook $P -e ansible_host=<ip-publico> -e ansible_user=root --tags bootstrap -k
ANSIBLE_INVENTORY=$INV ansible-playbook $P -K --tags border_server_sync,base,secrets,border_server_host
ANSIBLE_INVENTORY=$INV ansible-playbook $P -K --tags firewall
ANSIBLE_INVENTORY=$INV ansible-playbook $P -K --tags stacks
ANSIBLE_INVENTORY=$INV ansible-playbook $P -K --tags tailnet
ANSIBLE_INVENTORY=$INV ansible-playbook $P -K --tags ssh_lock
```

Pendências na instância (valores `CHANGEME`, o preflight reprova até preencher):
`border_server_infra`, `border_server_host_local_server_ip` (`host_vars/vps/vars.yml`) e os campos de `versions.lock.yml`.
O backup fica desligado até a chave pública do NAS ser configurada e `border_server_host_backup_enabled` ativado.
Antes do `ssh_lock`: `border_server_recovery_path`
(texto do caminho de volta pelo console do provedor, com a data do teste; sem ele o preflight recusa).
A conexão de confirmação do `ssh_lock` usa o que o inventário declara: aponte para o IP da tailnet.
Opcionais: `border_server_host_watch_topic_key`
(tópico do ntfy no cofre; vazio = copiar `/etc/infra/secrets/alerts/public-topic` à mão) e
`border_server_host_beszel_env_file` (arquivo local com `BESZEL_KEY=`).

Limites conhecidos: o `render_border_server.py` não tem opção de omitir o bloco `tests` da policy (o legado fazia isso
no primeiro deploy com `jq`); se o Headscale recusar a policy antes dos usuários existirem, aplique a
primeira vez sem `policy.hujson` em `stacks_render_outputs`. IPs da tailnet continuam literais
(placeholders `192.0.2.x`) em `services/border-server/edge/compose.yaml`, `nftables/infra.nft` e `vps.yaml`.

A VPS `<IP-publico-VPS>`, nó `<IP-tailnet>` (`tag:proxy`) da tailnet. Atende só `vpn.` e `auth.` (repasse pela tailnet
ao Authelia do NAS, arch-328, sec-208); os serviços da casa, o SSO e a página `apps.` ficam no NAS. Migração
e limpeza do SSO antigo: [`vps/host.md`](vps/host.md), seção "Migração do SSO para o NAS". Esta pasta
é dona do estado-alvo da VPS: policy, pessoas, deploy, firewall e units; a definição do stack fica em
`services/border-server/edge/`. Nada é aplicado
sozinho: cada modo é um comando seu.

## Mapa

| Caminho | O que é |
|---|---|
| `cloud-init/user-data.yaml` | Base do cloud-init: pacotes e o usuário `admin`. O resto (docker, nftables, fail2ban, sshd, timers, stack) é o deploy que aplica. |
| `cloud-init/bootstrap.sh` | Roda **na VPS** como root; comandos idempotentes (`create-admin`, `prepare`, `confirm-firewall`, `gen`, `up`, `join-tailnet`, `lock-ssh`, `status`). O `gen` só gera o segredo do OIDC do Headscale (e o digest); o SSO mora no NAS (arch-328). |
| `cloud-init/config-restart.sh` | Reinicia o Headscale (e recarrega o Caddy) quando a config muda (o `compose up -d` sozinho não recria por bind mount). |
| `cloud-init/units/` | `headscale-oidc.timer` (roda a guarda do OIDC do Headscale a cada minuto; o `.service` é template do role `border_server_host`) e `watch-nas.{service,timer}` (vigia do NAS). |
| `host/` | A config da máquina que a stack monta: `caddy/`, `headscale/`, `nftables/`, `fail2ban/`, `bin/` e `sudoers.d/`. A definição do stack está em `services/border-server/edge/`; Authelia, Redis e a página `apps.` estão em `services/local-server/`. Ver [`vps/host.md`](vps/host.md). |
| `ansible/files/border-server/bin/` e `cloud-init/` | scripts de host (bootstrap, config-restart, guest, guarda do OIDC, vigia); a lógica de render/ACL mora em `tools/desktop/redemoinho-cli/deploy/vps/`. Ver [`vps/scripts.md`](vps/scripts.md). |
| `vps.yaml` | IP da VPS e APKs da suíte (`suite_apps`); sem `apps:` desde o arch-328 (placeholder de IP `192.0.2.6`); o IP real vem de `instance/redemoinho.yaml` (`BORDER_SERVER_TAILNET_IP`), passado ao render pelo deploy. |
| `people.yaml` | Pessoas, grupos (`admins`, `guest`) e tags (`tag:homedesktop` e `tag:homenas` -> `admins`). |

## Entradas e deploy

- O render daqui **só lê** `ansible/files/trusted-device/services.yaml` (catálogo dos serviços da casa); o dono
  desse arquivo é `ansible/files/trusted-device/`. `vps.yaml` e `people.yaml` são desta pasta.
- Deploy da VPS: `redemoinho deploy vps` (ou `--check` para simular). Ordem completa, segredos, firewall
  e o roteiro de volta pelo console VNC: [`deploy.md`](deploy.md) e [`vps/scripts.md`](vps/scripts.md).
- `ansible/files/border-server/deploy.yaml` é a referência da máquina (repos, units, drop-ins, arquivos, stack e
  pacotes); os roles da VPS e o `bootstrap.sh` aplicam o que é declarado, e nenhum comando vem do manifesto.
