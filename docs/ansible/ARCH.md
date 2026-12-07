# ARCH.md: ansible

Ficha da camada `ansible/`. O contrato do repo (camadas, direção de dependência, decisões do
arquiteto) fica no [`ARCH.md`](../../ARCH.md) da raiz; o uso está em [`ansible.md`](ansible.md).

## Responsabilidade

- Guardar os roles reutilizáveis que aplicam uma máquina (VPS, NAS e desktop, o mesmo padrão) e o playbook único `playbooks/site.yml`.
- Impor o opt-in: o repo não roda nada em máquina nenhuma sem a instância declarar a marca
  (`redemoinho_instance_marker`), a lista `redemoinho_features` e as variáveis obrigatórias de cada
  feature. O role `preflight` falha (nunca sai em silêncio) quando falta qualquer uma.
- Ser genérico: variáveis no lugar de provedor, IP, domínio e usuário. Todo role vem com
  `<role>_enabled: false` (interruptor interno, que o `site.yml` liga sozinho quando a instância lista
  o role) e `<role>_required_vars`.

## Proibido

- Inventário, `host_vars`, `group_vars` e valor real (nome do provedor, domínio, IP, credencial)
  fora da instância: moram só nela (`instance/ansible/`). A lógica de provedor de nuvem
  (cloud-init, user-data, bootstrap da VPS) e os playbooks por host são definição e ficam públicos,
  lendo os valores da instância (decisão no [`ARCH.md`](../../ARCH.md)).
- `inventory=` ou `become=True` no `ansible.cfg`; role listado em `roles:` ou `import_role` no
  `site.yml` (só `include_role` no loop sobre `redemoinho_features`).
- Segredo em argv, em variável de ambiente de tarefa ou impresso; tarefa que toca segredo sem
  `no_log: true`; `ansible-vault` (o cofre é sops+age).
- Ação que pode tirar o acesso à máquina (bootstrap, tailnet, ssh_lock) sem a tag `never`; tag nunca é o opt-in, o opt-in é a instância listar o role.
- Imagem de container sem tag exata.

## Donos de efeito

| efeito | como se pede |
|---|---|
| firewall (nftables) | role `firewall`, tag `firewall` (sem `never`; roda no deploy quando a instância lista o role): `nft -c -f` por `validate`, reversor de 120 s e confirmação por conexão nova |
| administrador e sshd | roles `bootstrap` (tag `bootstrap`), `base` e `ssh_lock` (tag `ssh_lock`) |
| entrada na tailnet | role `tailnet`, tag `tailnet` (`never`) |
| segredo no host | role `secrets` (cofre sops no controlador, arquivo 0400/0600 no host) |
| stacks de compose | role `stacks`: `.env` em `~/.config/<stack>/`, checagem de existência, `compose up` |
| clone do repo no host | role `checkout` (clone limpo, na revisão pedida) |
| pacotes, links de dotfiles, tema, units de usuário e segredos do desktop | roles `desktop_packages` (tag `packages`; root só por tarefa, com `become: true`), `desktop_dotfiles` (`dotfiles`, `zshrc`, `ui`), `desktop_theme`, `desktop_services`, `desktop_secrets` |
| firewall do desktop (nftables) | role `desktop_firewall` (tag `firewall`, sem `never`; ação perigosa: entra no deploy inteiro quando a instância lista o role; `nft -c -f`, reversor e confirmação local) |
| login do desktop: greetd + ReGreet no cage, PAM com o destrave do keyring e sessão do Sway (sem `gamer`, grub nem Sunshine) | role `desktop_login` (tag `login`; root por tarefa; ação perigosa: só roda com a instância listando o role e `--tags login`; troca o login do próximo boot, sem iniciar) |
| sistema do desktop: units e arquivos de `/etc` e `/usr/local/bin`, grub, parte do Moonlight | role `desktop_system` (tag `system`; root por tarefa; ação perigosa: só roda com a instância listando o role e `--tags system`) |
| stacks de compose do desktop | role `desktop_stack` (sem root, como o usuário da sessão; entra no deploy quando a instância lista o role; sobe só o que `desktop_stack_selected` pede) |
| VPS: Caddyfile, segredos derivados, vigia e backup | role `vps_host` (tags `vps_*`) |
| NAS: repos, units, drop-ins, sudoers, `.env` dos stacks; NUT | roles `nas` (playbook `nas.yml`) e `nas_nut` (opt-in: a instância lista `nas_nut` em `redemoinho_features`; `nas_nut_enabled: false` é só o padrão interno; sem tag `never`) |
| preflight (opt-in) | role `preflight`, chamado pelo `site.yml` antes de qualquer feature |

## Caminhos-chave

| caminho | o que é |
|---|---|
| `ansible/ansible.cfg` | configuração pública: sem `inventory`, sem `become`; o inventário privado entra por `ANSIBLE_INVENTORY` |
| `ansible/playbooks/site.yml` | preflight e o loop de features |
| `ansible/roles/` | `desktop_*`, `nas`, `nas_nut`, `vps_host`, `preflight`, `bootstrap`, `base`, `checkout`, `firewall`, `stacks`, `secrets`, `tailnet`, `ssh_lock` |
| `ansible/tests/` | suíte `unittest` (pula sem `ansible-playbook`) e fixtures de inventário |
| `docs/ansible/ansible.md` | como optar, onde ficam variáveis e segredos, como adicionar role |
