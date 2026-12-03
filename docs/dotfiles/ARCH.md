# ARCH.md: dotfiles

Ficha da camada `dotfiles/`. O contrato do repo (camadas, direção de dependência, decisões do
arquiteto) fica no [`ARCH.md`](../../ARCH.md) da raiz; esta ficha guarda o detalhe do ambiente.

## Responsabilidade

- Dono do ambiente do desktop: ponteiros do `$HOME`, variáveis, segredos cifrados e tema aplicado.
- `home/` espelha o `$HOME` (o destino de um arquivo é o caminho dele); `bin/` é o que escreve.
- Reproduzir o ambiente com `clone → decrypt → apply`: `bin/link-configs.sh` e `bin/apply-env.py`.
- Aplicar o que saiu de `brand/dist/`; não gerar tema.

## Proibido

- O código ou a sessão elevar privilégio por conta própria: comando com `sudo` pode existir, mas quem
  aplica é a pessoa, depois de ver o que muda, o risco e a volta.
- Gravar segredo em claro; o cofre é sempre cifrado.
- Abrir janela, diálogo, som ou notificação no desktop da pessoa.
- Importar `apps/`; o tema vem de `brand/dist/`, não de código de outra camada.

## Donos de efeito

| efeito | como se pede |
|---|---|
| tema aplicado no desktop | `redemoinho theme` (`tools/redemoinho-cli/src/theme_cmd.py`); gera `brand/dist/` e copia com backup |
| ponteiro do `$HOME` | `bin/link-configs.sh`; adiciona o arquivo em `home/` e roda o script |
| variável de ambiente e segredo | `env/manifest.yaml` + `bin/apply-env.py`; declara o alvo e roda o engine |
| escrita de arquivo | scripts no domínio do `$HOME` (`redemoinho theme`, `apply-env.py`) |
| snapshot de pacotes | `bin/pkg-snapshot.sh`; lê o banco do pacman e regrava `instance/dotfiles/pkg/pkglist*.txt` |
| persistência | `instance/dotfiles/secrets.enc.yaml` (sops + age); nenhum outro arquivo escreve nele |
| texto ao usuário | `docs/dotfiles/dotfiles.md` |
| i18n | não se aplica: pt-BR único; o texto mora em `docs/dotfiles/dotfiles.md` |

## Config e estado

| arquivo | dono do formato | escritores |
|---|---|---|
| `env/manifest.yaml` | `apply-env.py` | `apply-env.py` |
| `instance/dotfiles/secrets.enc.yaml` | sops + age | a pessoa; `tools/secrets/*` e `services/backup` |
| `instance/dotfiles/pkg/pkglist*.txt` (fora do público) | `bin/pkg-snapshot.sh` | `bin/pkg-snapshot.sh` |
| `pkg/arch-base.txt` | alvo curado do desktop | a pessoa |
| `docs/dotfiles/pkg/recommended-apps.md` | declaração do ambiente | a pessoa e a sessão |
| `home/.config/**` | o app que lê o arquivo | `redemoinho theme` quando o arquivo é gerado |

## Integração externa

Nenhuma chamada de rede. A camada consome o artefato de `brand/dist/` e entrega o ambiente que a
sessão de IA usa; a chave age mora fora do repo, em `~/.config/sops/age/keys.txt`.

## Caminhos-chave

| caminho | o que é |
|---|---|
| `home/` | material que espelha o `$HOME`; o destino é o caminho |
| `bin/link-configs.sh` | liga cada arquivo de `home/` ao `$HOME` |
| `bin/apply-env.py` | engine de variáveis e segredos |
| `bin/pkg-snapshot.sh` | snapshot dos pacotes instalados (`instance/dotfiles/pkg/pkglist*.txt`) |
| `env/manifest.yaml` | fonte declarativa das variáveis do ambiente; o manifesto pessoal vive em `instance/dotfiles/env/manifest.yaml` e é mesclado pelo `apply-env.py` |
| `instance/dotfiles/secrets.enc.yaml` | cofre cifrado (sops + age) |
| `pkg/arch-base.txt` | alvo de pacotes Arch do desktop |
| `docs/dotfiles/pkg/recommended-apps.md` | lista pública dos apps recomendados, por categoria e estado |
| `redemoinho theme` (`tools/redemoinho-cli/src/theme_cmd.py`) | tema aplicado; o dono fica fora da camada |
| `home/.local/bin/tests/` | suíte da camada |
| `docs/dotfiles/dotfiles.md` | contrato do ambiente e o passo a passo |
