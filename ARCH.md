# Arquitetura

O Redemoinho é a rede de casa em uma pasta: o Ansible aplica, a CLI `redemoinho` gerencia.

## Pastas

| Pasta | O que guarda |
|---|---|
| `ansible/` | O que cada máquina recebe |
| `services/` | Um serviço por pasta, `services/<máquina>/<serviço>/` |
| `apps/` | Aplicativos e o gerador de marca |
| `tools/` | A CLI `redemoinho` e ferramentas avulsas |
| `dotfiles/` | O ambiente do desktop; `home/` espelha o `$HOME` |
| `brand/` | Dados da marca |
| `deps/` | Dependências declaradas |
| `tests/` | Os testes, espelhando as pastas acima |
| `instance/` | Valores e dados da casa, fora do git público |

## Máquinas

| Máquina | Playbook | Recebe | Serviços |
|---|---|---|---|
| NAS | `nas.yml` | repos, units, stacks, API, NUT | `SERVICES_ENABLED` na instância |
| VPS | `site.yml` | `machine_roles.vps` | `stacks_selected` na instância |
| Desktop | `site.yml` | `machine_roles.desktop` | os roles `desktop_*` |

A lista por máquina está em `ansible/playbooks/group_vars/all.yml`; a instância só sobrepõe se precisar.
No fim de cada deploy saem as tarefas mais lentas.

## Regras que o código não garante sozinho

- Segredo nunca entra no repositório, no chat, em argumento ou em variável de ambiente.
- `sudo`, deploy, acesso remoto e merge são da pessoa.
- Só o desktop tem clone; NAS e VPS recebem artefato do deploy.
- Serviço da casa fica na tailnet; públicos só o `auth.` e a VPN.

## Validação

```sh
make lint
make check      # segredos, dado pessoal e todos os testes
make test-<pasta>
```
