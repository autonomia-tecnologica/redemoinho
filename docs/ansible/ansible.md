# ansible: Ansible do Redemoinho (parte do repo de definição)

O deploy de uma máquina é Ansible. Código, configuração e dependências ficam aqui (`ansible/`); a
instância guarda **só valor**: a config unificada `instance/redemoinho.yaml`, o inventário/`host_vars`,
o manifesto do NAS e o cofre. Não há playbook, role, compose, unit, configuração nem pasta por stack
na instância; quando um arquivo versionado precisa de um dado da casa, o role lê o `redemoinho.yaml` e gera
no host o `.env`/`site.env` da stack ou o arquivo de `/etc` (`local_server_media_mount`, `local_server_apps_root`). Nada é aplicado sozinho: o comando é da
pessoa e o Ansible só conecta onde ela apontar. `ansible/` só declara a máquina: playbook, role,
task, template e a config/estado em `files/`. A lógica executável de deploy que os roles chamam no
controlador mora em `tools/desktop/redemoinho-cli/deploy/`; os scripts de apoio de cada máquina ficam
em `ansible/files/<máquina>/bin/`.

## Camadas

Do geral para o detalhe, cada camada só chama a de baixo:

| camada | onde | o que decide |
|---|---|---|
| casa | `instance/ansible/inventory`, `instance/redemoinho.yaml` | quais máquinas existem e os valores delas |
| máquina | `ansible/playbooks/` | o playbook que ela roda: `nas.yml` ou `site.yml` |
| papel | `ansible/playbooks/group_vars/all.yml` (`role_features`) | a lista de roles do papel, na ordem |
| função | `ansible/roles/<role>/` | um assunto (firewall, segredos, login) |
| componente | `ansible/roles/<role>/tasks/<componente>.yml` | um passo do assunto |

Para saber o que uma máquina recebe, leia a tabela abaixo; para saber o que um role faz, leia o
`tasks/main.yml` dele. Nos roles maiores o `main.yml` é só o índice dos componentes.

## Quem usa cada role

| máquina | playbook | roles, na ordem |
|---|---|---|
| NAS (`local_server`) | `nas.yml` | `admin_user`, `local_server`, `api`, `local_server_nut` |
| VPS (`border_server`) | `site.yml` | `bootstrap`, `border_server_sync`, `base`, `secrets`, `border_server_host`, `firewall`, `stacks`, `tailnet`, `ssh_lock` |
| desktop (`trusted_device`) | `site.yml` | `trusted_device_packages`, `trusted_device_dotfiles`, `trusted_device_theme`, `trusted_device_services`, `trusted_device_login`, `trusted_device_secrets` |
| todas | os dois | `preflight` (conferência, não altera nada) |

`base`, `secrets`, `firewall`, `stacks`, `tailnet`, `ssh_lock` e `bootstrap` têm nome genérico, mas hoje só a
VPS os usa. `trusted_device_system`, `trusted_device_firewall` e `trusted_device_stack` ficam fora da lista
padrão: a instância os liga em `redemoinho_features`.

## Pastas

| pasta | o que é |
|---|---|
| `ansible/files/<máquina>/` | a config estática da máquina (units, `/etc`, catálogo, cloud-init e scripts de apoio em `bin/`) |
| `ansible/files/shared/bin/` | script que mais de um role usa |
| `ansible/callback_plugins/` | mostra as tarefas mais lentas no fim do deploy |
| `tools/desktop/redemoinho-cli/deploy/` | a lógica executável de deploy chamada no controlador (render, gates, guests, sonda do NAS) |
| `tests/ansible/` | a suíte do próprio Ansible |

A definição do serviço (`compose.yaml`, units e config do app) fica em `services/<local>/<stack>/`;
`ansible/files/<máquina>/` guarda só o que é da máquina.

## Como optar (opt-in)

O repo não roda nada sem a instância declarar:

1. `redemoinho_instance_marker` em `group_vars/all.yml` da instância (identifica a instância).
2. `redemoinho_features` em `host_vars/<papel>/features.yml`: a lista dos roles que aquele host usa.
   Sem ela vale a lista do papel (`role_features`). O `nas.yml` não lê esta lista.
3. As variáveis obrigatórias de cada feature (`<role>_required_vars`, nos defaults do role), em
   `host_vars/<papel>/vars.yml`.

O play `preflight` (`hosts: all`, `gather_facts: false`) usa `assert` e **falha** se faltar a marca,
se a lista estiver vazia ou repetida, ou se faltar (ou continuar `CHANGEME`) uma variável
obrigatória; só o nome da variável aparece na mensagem, nunca o valor. Inventário vazio também
falha (um play em `localhost` confere, porque `hosts: all` sem host não rodaria nem avisaria).

O `site.yml` liga cada feature (`<role>_enabled: true` por `set_fact`) e inclui o role por
`include_role` num loop sobre `redemoinho_features`; nenhum role entra por `roles:`. Todo role vem
com `<role>_enabled: false`. Tags só estreitam o que roda.

## Ações perigosas: tag `never`

`bootstrap`, `tailnet` e `ssh_lock` são as únicas ações que podem tirar o acesso à máquina; elas levam
`never` e só rodam com a tag pedida. Nas demais ações o opt-in é a instância listar o role em
`redemoinho_features` (ou preencher a variável própria); a tag só estreita o que roda, e o `firewall`,
por exemplo, roda no deploy inteiro quando a instância lista o role, sem tag `never`.

```sh
cd ansible
ANSIBLE_INVENTORY=../instance/ansible/inventory ansible-playbook playbooks/site.yml --list-tasks --tags tailnet   # só lista
ANSIBLE_INVENTORY=../instance/ansible/inventory ansible-playbook playbooks/site.yml --check --tags base,border_server_sync   # simula
ANSIBLE_INVENTORY=../instance/ansible/inventory ansible-playbook playbooks/site.yml --tags tailnet -K            # aplica (da pessoa)
```

Ordem da VPS: `bootstrap` (`-u root`, 1.ª vez) -> `border_server_sync`, `base`, `secrets` -> `firewall` ->
`stacks` -> `tailnet` -> `ssh_lock`. O `firewall` carrega o nftables depois de `nft -c -f`, arma um
reversor (`systemd-run`, 120 s), fecha a conexão reaproveitada, exige uma **conexão nova** e só então
cancela o reversor e grava para o boot; sem a conexão nova a tabela some sozinha. O `ssh_lock` confere
a tag na tailnet e o acesso à porta 22 pelo IP da tailnet antes de fechar a 22 pública. Antes de trocar
qualquer coisa ele guarda a regra da 22, o drop-in do `ListenAddress` e o estado do `ssh.socket` em
`/etc/infra/ssh-lock` e arma um reversor (`infra-ssh-lock-revert`, 120 s) que volta a esse estado. A
troca só fica de pé depois de uma conexão nova confirmar o acesso; se qualquer passo falhar, o reversor
roda na hora. O preflight exige `border_server_recovery_path` (texto da instância: o caminho de volta pelo console
do provedor, com a data do teste) antes de deixar o `ssh_lock` rodar.

## NAS

O NAS usa o playbook próprio `ansible/playbooks/nas.yml` (hosts `nas`), com os roles `local_server` (repos, units,
drop-ins, arquivos, `/etc`, sudoers, symlinks, stacks compose e `.env` por stack vindo de
`instance/redemoinho.yaml`) e `local_server_nut` (nobreak; desligado por `local_server_nut_enabled: false`, sem tag `never`).
O role `admin_user` roda antes (`--tags identity` na primeira vez) e converge o login para
`admin` com GID, home, chave, sudoers e dono dos clones preservados; ver [`deploy.md`](deploy.md).
Os dados são o manifesto `instance/hosts/nas/deploy.yaml`, o `host_vars` em
`instance/ansible/inventory/host_vars/nas/` e a config unificada `instance/redemoinho.yaml` (o role gera
a partir dela o `site.env` de cada stack e os arquivos de valor do host). O drop-in que espera o
disco de mídia e o sudoers vêm de templates do role, preenchidos por `local_server_media_mount` e
`local_server_apps_root`. Tags `packages`, `repos`,
`units`, `dropins`, `files`, `system`, `sudoers`, `symlinks`, `stacks`, `firewall` e `nut`. O
`firewall` só age com `local_server_firewall_src` declarado; o `nut` só roda com `local_server_nut_enabled: true` na
instância. As tags só estreitam. Detalhes e comandos: [`docs/ansible/nas.md`](nas.md).

## Variáveis e segredos

| o quê | onde |
|---|---|
| valores pessoais que não são segredo | instância: `instance/redemoinho.yaml` (um arquivo, também escrito por `redemoinho set`) |
| marca, features, domínio, usuário, IP, caminhos | instância: `instance/ansible/inventory/{group_vars,host_vars}` |
| versões e revisões travadas | instância: `instance/ansible/versions.lock.yml` |
| segredo | cofre `instance/dotfiles/secrets.enc.yaml` (sops+age), nunca em `vars.yml` |
| nome do host | o papel (`vps`), nunca o nome da máquina |

O role `secrets` lê o cofre no controlador com `lookup('community.sops.sops', ...)` (coleção pinada
em `ansible/requirements.yml`) e grava arquivo 0400 (ou `.env` 0600) no host. O preflight decifra
as chaves necessárias antes de alterar a máquina; valores nunca vão em argv nem em variável de
ambiente de tarefa, e toda tarefa que toca segredo tem `no_log: true`. `sops`, `age` e a chave age
precisam estar disponíveis no controlador. Não há `ansible-vault`. As stacks leem `.env` em `~/.config/<stack>/` e o role
`stacks` confere a existência dos arquivos antes do `compose up`. O role `stacks` não instala imagem
sem tag exata: o compose do repo fixa as tags (freio `test_images_pinned`).

## Como adicionar um role

1. `ansible/roles/<role>/` com `defaults/main.yml` (`<role>_enabled: false`, `<role>_required_vars`
   e os valores neutros), `tasks/required.yml` (inclui `preflight` com `check_required.yml`) e
   `tasks/main.yml` com **um bloco** guardado por `when: <role>_enabled | bool` e `become: true`
   quando precisar de root. Com mais de um assunto, cada um vai para `tasks/<componente>.yml` e o bloco só
   importa (`import_tasks`), com a tag escrita no `main.yml` na forma `tags: [nome]`, que o preflight lê.
   Arquivo de fora do role entra por uma variável nos defaults, nunca por caminho no meio da tarefa.
2. Ação que pode tirar o acesso à máquina (bootstrap, tailnet, ssh_lock) leva `never` nas tags do bloco; as demais não. Tarefa com segredo leva `no_log: true`.
3. Sem nome de provedor, IP, domínio ou usuário real: variável.
4. Declare a feature na lista do host (instância) e rode `make test-ansible`.

## VPS: role `border_server_host`

Além dos roles comuns, a VPS tem o `border_server_host` (`ansible/roles/border_server_host/`): Caddyfile, Redis da sessão e
digests OIDC derivados, `agent.env` do Beszel, vigia do NAS e lado da VPS do backup. Tags `border_server_host`,
`border_server_config`, `border_server_derived`, `border_server_beszel`, `border_server_watch`, `border_server_backup`; sem `never`. Mapa completo,
ordem de aplicação e pendências em [`vps.md`](vps.md). Teste:
`tests/ansible/test_vps_host.py`.

## Desktop

Roles `trusted_device_packages`, `trusted_device_dotfiles`, `trusted_device_theme`, `trusted_device_services` e `trusted_device_secrets`,
com inventário em `instance/hosts/desktop/ansible/` (conexão `local`, papel `desktop`). Tags: `packages`,
`dotfiles`, `zshrc`, `ohmyzsh`, `ui`, `theme`, `services`, `secrets`. Uso e comandos em
[`docs/ansible/desktop.md`](desktop.md). Regras: sem `become` fora do `pacman -S` (tag
`packages`), `--check` não abre sudo, nada de `--force` nos links, segredo só por sops.

**Lacunas do desktop**: unit de sistema (`gamer-session`, `sunshine`) e `/etc` (grub, nftables) seguem
fora (root, comando da pessoa); AUR só é reportado; pacote de grupo do pacman reaparece como faltante;
`dunst` ainda não existe no payload (o prefixo é ignorado até existir); `trusted_device_secrets_files` vem
vazio (a pessoa declara o que consome); `apply-env.py` (environment.d, settings) ainda é manual; o
`redemoinho theme` real não é exercitado nos testes (só com stub); `ansible-lint` não está instalado
aqui.

## Extensão declarada pela instância

O que é útil mas não é a definição da rede (mídia, jogos, Lauda e afins) mora numa extensão declarada
pela instância, com o clone fora do git deste repo. O núcleo não nomeia o caminho nem o conteúdo; a
instância declara a pasta no `redemoinho.yaml` e o deploy funde o fragmento. Role de extensão segue a
mesma regra do núcleo: defaults desligados e `<role>_required_vars`.

## Testes

`make test-ansible` (`tests/ansible/`, `unittest`; pula sem `ansible-playbook`). Provam: inventário
vazio ou sem marca reprova o preflight; com `features: [firewall]` só as tarefas do firewall existem;
nenhuma tarefa de role fora da lista aparece; roles de teste (`debug`, conexão `local`) mostram que só
a feature declarada roda; a ação perigosa não lista tarefa sem a tag.
