# Deploy por host (manifesto comum e plano JSON)

Motor legado: o Ansible (`redemoinho deploy`) o substitui. Na VPS o substituto é o `ansible/` do repo
([`../ansible/ansible.md`](../ansible/ansible.md)); `deploy.sh`, `deploy_runner.py` e `deploy.yaml` da VPS
são LEGADO até a prova.

O schema do deploy saiu de `hosts/nas/` e virou comum em `tools/deploy-kit/deploy_kit/`.
Cada host tem um `deploy.yaml` e um runner que aceita `--plan --json` (o que
muda) e `--apply --json` (resultado). O painel consome o JSON; nenhum comando
vem do manifesto.

| host | manifesto | runner | transporte |
|---|---|---|---|
| nas | `instance/hosts/nas/deploy.yaml` (modelo `hosts/nas/deploy.example.yaml`) | `hosts/nas/deploy.py` | `ssh nas` |
| vps | `hosts/vps/deploy.yaml` (LEGADO, `ansible/` o substitui) | `hosts/vps/scripts/deploy_runner.py` (LEGADO) | `ssh vps` |
| desktop | `instance/hosts/desktop/ansible/` (Ansible) | `redemoinho deploy desktop` | local |

## Schema (`version: 1`)

```yaml
version: 1
transport: ssh        # ssh | local
ssh: nas              # host do ssh quando transport: ssh
package_manager: apt  # apt | pacman | none
repos:     [...]      # clone/pull quando manage: true
units:     [...]      # systemd, copia ou link
dropins:   [...]      # systemd, sem restart do pai por padrao
files:     [...]      # arquivo de configuracao fora do systemd
symlinks:  [...]      # link fora do systemd
stacks:    [...]      # docker compose; up: false = so declarado
packages:  [...]      # nome ou {name, optional}; o apply nao instala
```

- `repos[].manage: false` declara o repo sem `git clone/pull` (fonte local ou
  arvore sincronizada por outro script).
- Segredo nunca entra no manifesto: `env_file`, `ssh_key` e afins carregam so o
  caminho (ex.: `~/.config/beszel/.env`).
- Pacote e declarativo: o plano mostra o que falta; a instalacao continua sendo
  decisao da pessoa (`apt`/`pacman` nao sao executados pelo runner).

## Saida JSON

`--plan --json` devolve `mode`, `offline`, `ok`, `counts` e `items` (secao,
rotulo, status `ok|drift|error|action`, detalhe). `drift` e o que mudaria;
`error` e o que impede o plano. `--offline --plan` lista o manifesto sem falar
com o host (validacao de schema e painel sem transporte).

## Por host

- **NAS**: o `deploy.py` continua com `--check`, `--apply` e `--rollback REV`;
  ganhou `--plan` e `--offline`. O `--check` autentica o sudo uma vez, como
  antes.
- **VPS**: `scripts/deploy.sh` continua dono do deploy (sincroniza a arvore,
  roda `bootstrap.sh` e grava segredos). `deploy.sh --dry-run --json` delega o
  plano ao `deploy_runner.py --plan --json --offline`; `deploy_runner.py --apply`
  roda o `deploy.sh` fixo. O repo do manifesto e somente a arvore
  `/srv/infra` (`manage: false`).
- **desktop** (desktop): um comando, `redemoinho deploy desktop [--check] [--tags X]`. Playbook
  Ansible na instância, conexão `local`, `-K` para o sudo. `--check` mostra o que mudaria sem
  escrever. Tags: `dotfiles` (com `link`, `zshrc`, `untrack_zshrc` e uma por assunto: `sway`,
  `waybar`, `yazi`, `rofi`, `ghostty`, `nvim`, `micro`, `gtk`, `shell`, `session`), `env`, `files`,
  `nftables`, `units`, `alerts`, `stacks`, `theme` (`redemoinho theme --no-reload`, depois recarrega
  o que estiver rodando).
- **Pacotes do desktop não entram no deploy comum.** `redemoinho deploy desktop` (sem tags) NÃO
  instala pacote. São duas tags, ambas `never`:
  - `--tags pkgs`: instala os faltantes da lista curada, `dotfiles/pkg/arch-base.txt` do checkout.
  - `--tags pkgs_all`: instala os faltantes da lista completa da instância (`pkglist.txt` mais os
    packages do `deploy.yaml`). A lista é um snapshot antigo; confira antes.
  - Para ver a diferença sem instalar: `redemoinho deploy desktop --check --tags pkgs_all` (ou
    `--tags pkgs`). O `--check` só mostra a lista de faltantes.
- O `deploy_runner.py` do desktop sai do uso quando apagar os scripts legados.

## Testes

- `cd hosts/nas && python3 -m unittest discover -s tests`
- `pytest hosts/vps/scripts/tests`
- `pytest hosts/desktop/scripts/tests`

Os testes cobrem o schema nos tres manifestos, o plano declarado sem
transporte, o plano remoto com runner falso (NAS) e o `--dry-run --json` do
VPS.

## Fora desta fatia

A API do painel que consome o plano é item separado. Aplicar na VPS
continua manual pelo `deploy.sh`; o runner novo nao substitui o firewall, os
segredos nem o `bootstrap.sh`.
