# ARCH.md: hosts

Ficha da camada `hosts/`. O contrato do repo (camadas, direção de dependência, decisões do
arquiteto) fica no [`ARCH.md`](../../ARCH.md) da raiz; esta ficha guarda o detalhe das máquinas.

`hosts/` é legado em dissolução (decisão): o que for config de máquina vira role
genérico em `ansible/`, e o valor real vai para a instância. O deploy principal é
`redemoinho deploy <host>`; `hosts/nas/deploy.py`, `hosts/vps/scripts/deploy.sh` e os
`deploy_runner.py` são legado até uma fatia própria apagá-los.

## Responsabilidade

- Declarar a máquina: cloud-init, units, scripts, `services.yaml`, `etc/` espelhado e o doc do
  host (`docs/hosts/<máquina>.md`).
- Ser a fronteira operacional: o que roda em cada nó e como se aplica. Nada é aplicado sozinho;
  cada modo é um comando da pessoa.
- Estrutura fixa (freio `LayerShape`): `hosts/` só tem `desktop`, `nas` e `vps`; biblioteca não mora
  aqui (o motor de deploy legado vive em `tools/deploy-kit/`).
- Referenciar `services/` por caminho e manter cópia dos ícones de `brand/services/own/`,
  `brand/services/upstream/` e `brand/ui/` que o portal serve.

## Proibido

- Embutir segredo ou valor da casa (só caminho ou variável lida da instância, nunca o valor).
- Comandar serviço de outra máquina; cada host declara o que é dele.
- Importar código de outra camada (a referência é por caminho).
- Editar `/srv/redemoinho` no NAS à mão: o `hosts/nas/deploy.py --apply` só avança (`pull --ff-only`)
  e para se houver mudança local.

## Donos de efeito

| efeito | como se pede |
|---|---|
| escrita de arquivo na máquina | `hosts/<máquina>/scripts/` (ou `bin/`), no domínio da máquina; no NAS, `hosts/nas/deploy.py` guiado por `instance/hosts/nas/deploy.yaml` (modelo `hosts/nas/deploy.example.yaml`) |
| manifesto e plano de deploy | `tools/deploy-kit/deploy_kit/` lê o `hosts/<máquina>/deploy.yaml` e emite `--plan --json`; nenhum comando vem do manifesto |
| catálogo de serviços | `hosts/<máquina>/services.yaml`; o `render.py` do host lê e gera |
| Caddy da casa (NAS, entrada única) | `hosts/desktop/scripts/render.py` e `gates.py`, aplicados por `bin/caddy-sync.sh --node nas` |
| alvo da VPS | `hosts/vps/scripts/render.py` e `deploy.sh` |
| unit do `systemd` | `hosts/<máquina>/systemd/` e `hosts/nas/etc/systemd/` |
| texto ao usuário | `docs/hosts/<máquina>.md` |

## Config e estado

| arquivo | dono do formato | escritores |
|---|---|---|
| `hosts/<máquina>/*.yaml` | `render.py` do host | a pessoa |
| `instance/hosts/nas/deploy.yaml` (modelo `hosts/nas/deploy.example.yaml`) | `hosts/nas/deploy.py` | a pessoa (caminhos, units e stacks) |
| `hosts/vps/deploy.yaml` | `hosts/vps/scripts/deploy_runner.py` | a pessoa (caminhos, units e stacks) |
| `hosts/desktop/deploy.yaml` | `hosts/desktop/scripts/deploy_runner.py` | a pessoa (caminhos, units e stacks) |
| `hosts/desktop/services.yaml` | `hosts/desktop/` | a pessoa (o render da VPS só lê) |
| `hosts/vps/{vps,people}.yaml` | `hosts/vps/` | a pessoa |
| `hosts/nas/etc/` | `test-espelho.sh` confere | a pessoa instala com `install`/`visudo` |

## Integração externa

| máquina | papel | ponto de contato |
|---|---|---|
| `nas/` | NAS: repo público como remote git, Syncthing, mídia, clones em `/srv/redemoinho*` | deploy key `redemoinho_deploy`; `deploy.py`; `test-espelho.sh` |
| `vps/` | VPS pública (`vpn.`, `auth.`, `apps.`): Headscale, Authelia, Caddy | `scripts/deploy.sh` por SSH |
| `desktop/` | desktop: catálogo, backup e alertas; sem Caddy (decisão do arquiteto). O `caddy-sync.sh` da pasta é o do NAS; o Caddy legado do desktop (só `opencode.`, dono pendente) | `bin/caddy-sync.sh` |

## Caminhos-chave

| caminho | o que é |
|---|---|
| `docs/hosts/<máquina>.md` | índice e contrato daquela máquina |
| `hosts/<máquina>/systemd/` | units do host |
| `hosts/desktop/services.yaml` | catálogo dos serviços da casa |
| `hosts/desktop/scripts/render.py` | gera o Caddy por nó |
| `hosts/vps/scripts/render.py` | policy, grants, `extra-records.json`, `apps.json` e `internal.caddy` |
| `hosts/vps/scripts/deploy.sh` | deploy da VPS |
| `instance/hosts/nas/deploy.yaml` | manifesto do deploy do NAS (repos, units, drop-ins, symlinks, stacks) |
| `hosts/nas/deploy.py` | aplica o manifesto com `--check`, `--apply` e `--rollback` |
| `tools/deploy-kit/deploy_kit/` | schema comum do manifesto e plano `--plan --json` dos três hosts; motor de deploy LEGADO, que o Ansible (`redemoinho deploy`) substitui |
| `hosts/vps/scripts/deploy_runner.py` e `hosts/desktop/scripts/deploy_runner.py` | runner do manifesto do host, por transporte |
| `hosts/nas/test-espelho.sh` | confere os arquivos instalados e o commit do clone (legado) |
| `hosts/<máquina>/tests/` | suíte do host, quando existe |
