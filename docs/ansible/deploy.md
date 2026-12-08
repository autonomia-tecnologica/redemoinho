# Deploy por host

O caminho é `redemoinho deploy <host>` (a casca da CLI sobre o Ansible). O playbook e os roles são
**públicos**, em `ansible/`; a instância entrega só o valor: inventário, `host_vars`, o manifesto do
NAS e os arquivos de ambiente. Nenhum playbook, role, compose, unit ou configuração é copiado para a
instância.

| host | playbook público | inventário e valores | transporte |
|---|---|---|---|
| nas | `ansible/playbooks/nas.yml` | `instance/redemoinho.conf`, `instance/ansible/inventory` e `instance/hosts/nas/deploy.yaml` | `ssh nas` |
| vps | `ansible/playbooks/site.yml` (`--limit vps`) | `instance/ansible/inventory` + `instance/redemoinho.conf` | `ssh vps` |
| desktop | `ansible/playbooks/site.yml` | `instance/hosts/desktop/ansible/inventory` (legado em migração) | local |

- `redemoinho deploy <host> --check` só simula (`--check --diff`); `--tags` estreita o que roda. A
  senha do sudo é pedida uma vez (`-K`) e fica só em memória; a chave SSH precisa estar no agente.
- O NAS e a VPS compartilham o inventário `instance/ansible/inventory`; a CLI passa `--limit nas` ou
  `--limit vps` para rodar um host por vez.
- O NAS tem o role `nas` (repos, units, drop-ins, arquivos, `/etc`, sudoers, symlinks, stacks e
  firewall) e o `nas_nut` (nobreak, desligado por padrão). O manifesto
  `instance/hosts/nas/deploy.yaml` diz o que instalar; `instance/redemoinho.conf` diz os valores pessoais
  (rede, domínio, caminhos, UIDs) e o `host_vars` diz os do host (`nas_media_mount`, `nas_apps_root`,
  `nas_firewall_src`, `nas_nut_*`). O role gera o `site.env`/`.env` de cada stack e os arquivos de
  `/etc` a partir do `redemoinho.conf`; o `.env` do host com segredo nunca é sobrescrito.
- A VPS usa o `site.yml` com as features listadas em
  `instance/ansible/inventory/host_vars/vps/features.yml`. Os **valores da casa** não ficam no
  `vars.yml`: `redemoinho deploy vps` lê a seção `values` de `instance/redemoinho.conf`, grava um
  JSON 0600 fora do repositório e o passa ao playbook como `-e @arquivo`. O `host_vars` guarda só
  estrutura (caminhos, listas de units/arquivos, catálogo, seleção de stacks).

  | conf (`values`) | variável do Ansible |
  |---|---|
  | `DOMAIN` | `vps_domain` |
  | `VPS_TAILNET_IP` | `ansible_host` e `VPS_TAILNET_IP` |
  | `VPS_PUBLIC_IP` | `vps_public_ip` |
  | `TAILNET_IP_PC` | `vps_desktop_tailnet_ip` |
  | `TAILNET_IP_NAS` | `vps_nas_tailnet_ip` |
  | `VPS_ADMIN_USERS` | `vps_admin_users` |
  | `VPS_GUEST_USERS` | `vps_guest_users` |
  | `VPS_SUITE_APPS` | `vps_suite_apps` |

  Precedência: o extra-var vence `host_vars` e `group_vars`; por isso as chaves duplicadas saíram
  do `vars.yml`. Chave ausente/vazia no host `vps` interrompe o deploy antes do push e da conexão,
  citando só o nome da chave. O arquivo temporário é removido ao fim (inclusive no `--check`).
  Rodar `ansible-playbook` da VPS à mão exige o mesmo `-e @`; o caminho suportado é a CLI.
- O NAS continua lendo o `redemoinho.conf` dentro do role; ele não depende dessas extra-vars.

## Scripts legados

`ansible/scripts/nas/deploy.py` (e módulos), `ansible/scripts/vps/deploy.sh`, `deploy_runner.py` e o
`deploy_runner.py` do desktop são LEGADO. Eles continuam no repositório até a fatia que os apaga
(item 327 do backlog), depois de o `redemoinho deploy` provar nos três hosts. O `deploy.py` do NAS lê
o mesmo manifesto e ainda serve de conferência (`--check`, `--apply`, `--rollback`), mas não aplica o
drop-in que espera o disco nem o sudoers: isso é do role `nas`.

O `deploy.sh` da VPS (legado) também lê o conf único, por `conf_vars.py`, que reutiliza o leitor da
CLI: `VPS`, `DOMAIN` e `VPS_TAILNET_IP` (mais o IP público, os IPs do desktop/NAS e as listas de
usuários/apps) vêm de `instance/redemoinho.conf`, não de variável de ambiente nem do `vps.yaml`.
Chave faltando para o script com mensagem clara antes de qualquer SSH. Ele continua exportando
`VPN_DOMAIN`/`VPS_TAILNET_IP` ao `bootstrap.sh up`, porque o compose da VPS interpola os dois.
O `merge_extras.py` (regras/clientes de mídia do extras) é idempotente: identifica o que já está no
núcleo por domínio/`client_id` e insere só o que falta, sem depender de comentário marcador; um
núcleo que já tem as regras e o client OIDC de mídia passa sem duplicar.

## Schema do manifesto do NAS (`version: 1`)

```yaml
version: 1
ssh: nas
repos:     [...]      # clone/pull quando manage: true
units:     [...]      # systemd, cópia ou link
dropins:   [...]      # systemd, sem restart do pai por padrão
files:     [...]      # arquivo de configuração fora do systemd
system_files: [...]   # /etc (só Ansible)
sudoers:   [...]      # /etc/sudoers.d (só Ansible; aceita `template` do role)
symlinks:  [...]      # link fora do systemd
stacks:    [...]      # docker compose; up: false = só declarado
packages:  [...]      # nome ou {name, optional}
```

- Segredo nunca entra no manifesto: `env_file`, caminhos de segredo e afins carregam só o caminho (ex.:
  `~/.config/beszel/.env`).
- `repo` aponta o clone no host (`core`, `extras`, `instance`, `media`); `source` é relativo a esse
  clone. O valor real de um arquivo público entra por variável ou pelo `site.env` gerado do
  `instance/redemoinho.conf`, nunca por cópia.
- `system_files` e `sudoers` são só do Ansible; o `deploy.py` legado ignora as duas seções.
- O drop-in que espera o disco de mídia não é entrada de manifesto: o role `nas` o gera quando
  `nas_media_mount` está preenchido.

## Testes

- `make test-ansible` (`ansible/tests`: preflight, roles `nas`, `nas_nut`, `vps_*` e desktop).
- `make test-ansible/scripts/nas` (`ansible/scripts/nas/tests`: `deploy.py` legado, sem SSH).
- `pytest ansible/scripts/vps/tests` e `pytest ansible/scripts/desktop/tests`.

A API do painel que consome o plano é item separado. Aplicar na VPS continua manual pelo comando da
pessoa; o deploy não substitui o firewall, os segredos nem o bootstrap.
