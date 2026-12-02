# Deploy por host (manifesto comum e plano JSON)

O schema do deploy saiu de `hosts/nas/` e virou comum em `hosts/deploy_kit/`.
Cada host tem um `deploy.yaml` e um runner que aceita `--plan --json` (o que
muda) e `--apply --json` (resultado). O painel consome o JSON; nenhum comando
vem do manifesto.

| host | manifesto | runner | transporte |
|---|---|---|---|
| nas | `hosts/nas/deploy.yaml` | `hosts/nas/deploy.py` | `ssh nas` |
| vps | `hosts/vps/deploy.yaml` | `hosts/vps/scripts/deploy_runner.py` | `ssh vps` |
| desktop | `hosts/desktop/deploy.yaml` | `hosts/desktop/scripts/deploy_runner.py` | local |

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
  caminho (ex.: `/home/user/.config/beszel/.env`).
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
- **desktop**: `transport: local`; o runner instala units/arquivos com
  `sudo -n` quando o apply precisa de root e nao atualiza o checkout (a fonte e
  o repo da pessoa).

## Testes

- `cd hosts/nas && python3 -m unittest discover -s tests`
- `pytest hosts/vps/scripts/tests`
- `pytest hosts/desktop/scripts/tests`

Os testes cobrem o schema nos tres manifestos, o plano declarado sem
transporte, o plano remoto com runner falso (NAS) e o `--dry-run --json` do
VPS.

## Fora desta fatia

A API do painel que consome o plano e item separado. Aplicar no VPS
continua manual pelo `deploy.sh`; o runner novo nao substitui o firewall, os
segredos nem o `bootstrap.sh`.
