# Deploy por host

O caminho é `redemoinho deploy <host>` (a casca da CLI sobre o Ansible). O playbook e os roles são
**públicos**, em `ansible/`; a instância entrega só o valor: inventário, `host_vars`, o manifesto do
NAS e os arquivos de ambiente. Nenhum playbook, role, compose, unit ou configuração é copiado para a
instância.

| host | playbook público | inventário e valores | transporte |
|---|---|---|---|
| nas | `ansible/playbooks/nas.yml` | `instance/redemoinho.yaml`, `instance/ansible/inventory` e `instance/hosts/nas/deploy.yaml` | `ssh nas` |
| vps | `ansible/playbooks/site.yml` (`--limit vps`) | `instance/ansible/inventory` + `instance/redemoinho.yaml` | `ssh vps` |
| desktop | `ansible/playbooks/site.yml` | `instance/hosts/desktop/ansible/inventory` (roles públicos) | local |

- `redemoinho deploy <host> --check` só simula (`--check --diff`); `--tags` estreita o que roda. A
  senha de administrador é pedida no terminal pelo próprio Ansible (`--ask-become-pass`, o `-K`), por padrão,
  inclusive no `--check`; ela nunca vai em argv, ambiente ou arquivo. `--no-ask-become-pass` existe só
  para máquina com sudo sem senha. A chave SSH precisa estar no agente.
- `--login-user USUARIO` repassa `-e ansible_user=USUARIO` ao Ansible (vence o inventário). É a
  primeira rodada da migração de login; a segunda já roda sem a flag, como `admin`.
- O NAS e a VPS compartilham o inventário `instance/ansible/inventory`; a CLI passa `--limit nas` ou
  `--limit vps` para rodar um host por vez.
- O NAS tem o role `nas` (repos, units, drop-ins, arquivos, `/etc`, sudoers, symlinks, stacks e
  firewall) e o `nas_nut` (nobreak, desligado por padrão). O manifesto
  `instance/hosts/nas/deploy.yaml` diz o que instalar; `instance/redemoinho.yaml` diz os valores pessoais
  (rede, domínio, caminhos, UIDs) e o `host_vars` diz os do host (`nas_media_mount`, `nas_apps_root`,
  `nas_firewall_src`, `nas_nut_*`). O role gera o `site.env`/`.env` de cada stack e os arquivos de
  `/etc` a partir do `redemoinho.yaml`; o `.env` do host com segredo nunca é sobrescrito.

## Login e nome da máquina

O login padrão das três máquinas é `admin` e o desktop se chama `desktop` no hostname, no inventário,
no Tailscale/MagicDNS e no Caddy. O valor real mora na instância (`admin_user_*` em `host_vars`), e o
role público `admin_user` converge a máquina para ele: renomeia o grupo primário preservando o GID,
cria a conta com os grupos suplementares da antiga, move a home, copia a chave autorizada, ajusta dono
da home e das arvores em `/srv`, liga o linger, grava o hostname e troca o nome na tailnet. Tudo é
idempotente (`creates`, `stat`, `changed_when`), e a segunda rodada sai `changed=0`.

A primeira rodada ainda autentica pela conta antiga (a sessão SSH/gráfica não muda no meio). Por isso
o role encerra o host depois de migrar; a rodada seguinte, ja como `admin`, aplica o resto:

```sh
# NAS (uma vez, ainda na conta antiga):
redemoinho deploy nas --login-user <conta-antiga>   # o role migra e encerra o host
redemoinho deploy nas                               # já como admin, converge o resto

# desktop (uma vez, ainda na conta antiga; depois entre como admin e repita):
redemoinho deploy desktop --login-user <conta-antiga>
redemoinho deploy desktop
```

`admin_user_remove_old` fica `false` até a conta nova provar login, chave e sudo; depois vira `true` na
instância e o deploy remove a conta antiga. Dado de container (UID/GID numérico de mídia, Caddy,
Syncthing) não entra em `admin_user_paths` e não é chownado.
- A VPS usa o `site.yml` com as features listadas em
  `instance/ansible/inventory/host_vars/vps/features.yml`. Os **valores da casa** não ficam no
  `vars.yml`: `redemoinho deploy vps` lê a seção `values` de `instance/redemoinho.yaml`, grava um
  JSON 0600 fora do repositório e o passa ao playbook como `-e @arquivo`. O `host_vars` guarda só
  estrutura (caminhos, listas de units/arquivos, catálogo, seleção de stacks).

  | conf (`values`) | variável do Ansible |
  |---|---|
  | `DOMAIN` | `vps_domain` |
  | `VPS_TAILNET_IP` | `ansible_host` e `VPS_TAILNET_IP` |
  | `VPS_PUBLIC_IP` | `vps_public_ip` |
  | `TAILNET_IP_PC` | `vps_desktop_tailnet_ip` |
  | `TAILNET_IP_NAS` | `vps_nas_tailnet_ip` |
  | `DNS_PROVIDER` | `vps_dns_provider` |
  | `DNS_MODULE_VERSION` | `vps_dns_module_version` |
  | `DNS_TOKEN_VAULT_KEY` | `vps_dns_token_vault_key` |
  | `VPS_ADMIN_USERS` | `vps_admin_users` |
  | `VPS_GUEST_USERS` | `vps_guest_users` |
  | `VPS_SUITE_APPS` | `vps_suite_apps` |

  Precedência: o extra-var vence `host_vars` e `group_vars`; por isso as chaves duplicadas saíram
  do `vars.yml`. Chave ausente/vazia no host `vps` interrompe o deploy antes da conexão,
  citando só o nome da chave. O arquivo temporário é removido ao fim (inclusive no `--check`).
  Rodar `ansible-playbook` da VPS à mão exige o mesmo `-e @`; o caminho suportado é a CLI.
- O NAS continua lendo o `redemoinho.yaml` dentro do role; ele não depende dessas extra-vars.

## Lógica de deploy e scripts de host

A lógica executável que os roles chamam no controlador mora em
`tools/desktop/redemoinho-cli/deploy/`: o render da VPS (`vps/render_vps.py`), o render e os gates do
Caddy (`desktop/render.py`, `desktop/gates.py`), a edição de guests (`vps/guests.py`), a sonda de
ACL (`vps/acl-probe.sh`) e a conferência de espelho do NAS
(`nas/test-mirror.sh`). Os runners legados (`deploy.py`, `deploy_runner.py`, `deploy.sh`) e o
`tools/deploy-kit/` saíram; o `redemoinho deploy` é o caminho único.

Os scripts que rodam na máquina (Caddy do desktop/NAS, alertas, IOMMU, gamer, vigia e migração) ficam
em `ansible/files/<máquina>/bin/` e são instalados ou copiados pelos roles, como o resto da config da
máquina.

## Schema do manifesto do NAS (`version: 1`)

```yaml
version: 1
ssh: nas
repos:     [...]      # árvore de trabalho do desktop -> `path`; manage: false so declara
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
- `repo` aponta a árvore publicada no host (`core`, `extras`, `instance`, `media`); `source` é
  relativo a essa árvore. O deploy publica a árvore de trabalho do `local` (sem `.git`, sem os outros
  repos e sem o backlog privado): o servidor não clona, não faz `pull` e não precisa de deploy key.
  O selo `.redemoinho-artifact` em `path` guarda o sha256 e `worktree`. Commit e push são publicação
  de código, não deploy. O valor real de um arquivo público entra por variável ou pelo `site.env`
  gerado do `instance/redemoinho.yaml`, nunca por cópia.
- O drop-in que espera o disco de mídia não é entrada de manifesto: o role `nas` o gera quando
  `nas_media_mount` está preenchido.

## Extensões de deploy

O núcleo não conhece o repo de extras. A instância declara a composição no `redemoinho.yaml`:

```yaml
extensions:
  - path: extras/media
    targets: [nas]
```

`path` é relativo à raiz do checkout. Para cada host em `targets`, a extensão precisa de
`<path>/deploy/<host>.yaml` com as mesmas seções do manifesto (`units`, `dropins`, `files`,
`system_files`, `sudoers`, `symlinks`, `stacks`, `packages`). O resolvedor funde as listas, reprova
nome repetido e escreve o manifesto efetivo num arquivo 0600 fora do repo, passado ao Ansible como
`-e nas_manifest_file=<arquivo>`. O catálogo `<path>/services.yaml` entra no render de apps e rotas
(`--extra-catalog`), independente do host de deploy.

O fragmento do extras é versionado no repo da extensão; a instância não guarda cópia. Extensão
habilitada e ausente, ou sem `deploy/<host>.yaml`, falha antes de tocar a máquina. A extensão não
sobrescreve o núcleo: nome repetido é erro, e a cópia manual sai do manifesto do host no mesmo
commit em que a extensão é habilitada.

## Testes

- `make test-ansible` (`tests/ansible`: preflight, roles `nas`, `nas_nut`, `vps_*` e desktop).
- `make test-tools/desktop/redemoinho-cli/deploy` (`tests/tools/desktop/redemoinho-cli/deploy`:
  render da VPS e do desktop, gates, guests, sonda do NAS e os testes das máquinas
  que antes ficavam em `ansible/scripts/*/tests`).

A API do Redemoinho que consome o plano é item separado. Aplicar na VPS continua manual pelo comando da
pessoa; o deploy não substitui o firewall, os segredos nem o bootstrap.
