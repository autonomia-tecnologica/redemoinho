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
| `access/` | Modelo de acesso: papéis, pessoas, regras e fluxos |
| `instance/` | Valores e dados da casa, fora do git público |

## Máquinas

| Máquina | Playbook | Recebe | Serviços |
|---|---|---|---|
| NAS | `nas.yml` | repos, units, stacks, API, NUT | `SERVICES_ENABLED` na instância |
| VPS | `site.yml` | `role_features.border_server` | `stacks_selected` na instância |
| Desktop | `site.yml` | `role_features.trusted_device` | os roles `trusted_device_*` |

A lista por máquina está em `ansible/playbooks/group_vars/all.yml`; a instância só sobrepõe se precisar.
No fim de cada deploy saem as tarefas mais lentas.

## Papéis e acesso

O papel diz para que a máquina serve; o nome (`desktop`, `nas`, `vps`) é só o apelido dela. Papel,
`authority` (quem assina), pessoas e fluxos de rede moram em [`access/model.yaml`](access/model.yaml);
`access/model.py` decide a partir dali e nega o que não está escrito. Guia:
[`docs/access.md`](docs/access.md).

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
