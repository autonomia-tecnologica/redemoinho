# redemoinho

O código do Fulano Exemplo num repo só: apps, serviços da casa, máquinas, ferramentas e dotfiles. O checkout
mora em `~/Repos/redemoinho` e é a pasta primária do ambiente: não existe mais uma pasta de trabalho
separada do checkout. A home é organizada por destino: `~/Repos/` guarda os repositórios, `~/Scripts/`
os scripts e as pastas soltas, `~/Apps/` os APKs instaláveis e `~/Biblioteca/` os dados e a base de
conhecimento, nunca aqui.

| pasta | o que é |
|---|---|
| `apps/` | apps com tela: APKs (e o front que eles abrem). Um app por pasta. O APK sai em `~/Apps/`, que o Syncthing leva ao celular |
| `services/` | serviços da casa, um stack por pasta (`compose.yaml`, units, scripts, README) |
| `hosts/` | uma pasta por máquina: `desktop`, `nas`, `vps` (a VPS), `oracle` |
| `tools/` | ferramentas e scripts avulsos, um assunto por pasta (tabela em `tools/README.md`) |
| `dotfiles/` | o ambiente do desktop: `home/` espelha o `$HOME`, `bin/link-configs.sh` faz os links |
| `brand/` | a marca da rede: o símbolo (`redemoinho.svg`), a regra dos ícones (`README.md`) e o gerador dos PNG, favicon, ícone adaptativo e prévia (`make_icons.py`) |

## Documentos de base

- **`a lista de pendencias`** — o backlog do repo: identidade, apps, serviços, hosts, dotfiles, ferramentas
  e a infra da rede. A numeração de id é global e única; o próximo id está no topo do `a lista de pendencias`.
- **`SECURITY.md`** — **segurança é a prioridade**: modelo de ameaça, invariantes, o que o
  gerador recusa e como reportar uma falha sem abrir issue pública.
- **`SEPARATION.md`** — plano de separação do repo; a identidade (`brand/`) sai primeiro.
- **`brand/RULES.md`** — regras duras (vetor, logo oficial, escuro, mono, Sway+Arch Linux base, FOSS,
  userland, determinismo).
- **`brand/ICONS.md`** — a estrutura unificada de ícones: próprio, terceiro oficial, chapado e
  interface, por plataforma.
- **`brand/AGENTS.md`** — protocolo para uma LLM orquestrar a aplicação sem inventar valor.

## Premissas

As quatro premissas, em ordem: **1. Segurança**, **2. Autonomia**, **3. Identidade visual**,
**4. Automação**. O contrato de cada uma (o que vale, onde mora e como se prova) está em
[`tools/ai-workspace/docs/premises.md`](tools/ai-workspace/docs/premises.md); a filosofia do
ambiente, que detalha as mesmas premissas, em
[`tools/ai-workspace/docs/pt_BR/filosofia.md`](tools/ai-workspace/docs/pt_BR/filosofia.md).

## Regras

- Código em inglês (pastas, arquivos, identificadores, em todos os níveis). Texto para gente, comentário e
  README em pt-BR. Sem i18n: a interface é só pt-BR. Nome de app pode ser pt-BR ou inglês, caso a caso
  (`alertas`, `lauda`, `apps`).
- Código genérico: nada de caminho, título ou parâmetro da demanda fixo; entra por argumento ou `config.json`.
- Antes de escrever script novo, procure um que já faça isso ou quase.
- Pasta nova, renomeada ou removida atualiza a tabela do README dela no mesmo passo.
- Segredo nunca entra: `.env` em `~/.config/<stack>/.env`, passado por `--env-file`; o resto no
  `dotfiles/secrets.enc.yaml` (sops). `gitleaks git --redact .` antes de cada push.

## Desenvolvimento

Na raiz do repo, instale uma vez as dependências de sistema declaradas em
[`deps/arch.txt`](deps/arch.txt) (pacotes do Arch Linux base):

```sh
make deps
```

O alvo instala com `pacman` só se já for root; fora disso, imprime o comando e não eleva
privilégio. Depois, a mesma sequência que a CI roda:

```sh
make test      # todas as suítes (ou make test-<pasta>)
make check     # make secrets + make test
make secrets   # gitleaks no histórico, se o binário existir
```

`make -n test` mostra o que rodaria, sem executar.

## Sessões em paralelo

- Várias sessões podem trabalhar no repo ao mesmo tempo, desde que cada uma mexa em partes diferentes
  (caminhos disjuntos). Se duas precisarem do mesmo arquivo, uma combina com a outra em vez de sobrescrever.
- Separe o que é regra geral do que é implementação nativa. Regra geral — identidade visual (`brand/`),
  arquitetura e documentação — muda pouco e vale para todos. Implementação nativa — apps (`apps/`),
  ferramentas (`tools/`) e configurações (`dotfiles/`, `hosts/`, `services/`) — muda por app ou máquina e
  não deve arrastar a regra junto.

## Serviços

- No NAS, cada serviço no seu container; sem imagem oficial, `Dockerfile` no stack com versão fixa.
- Imagem sempre com tag exata, nunca `latest` nem só o major; digest só além da tag.
- Login: o Authelia é prioridade máxima na rede doméstica; login local do app só quando o Authelia não funcionar
  com ele (e o motivo vai no `note` do `services.yaml`). Entre o Caddy e o app, credencial interna aleatória
  (gerada no servidor, fora do repo, injetada pelo Caddy); nenhuma conta humana no app.
- Ingress: só a VPS é pública (Headscale, Authelia, Caddy); os serviços da casa atendem pelo Caddy do NAS
  na tailnet (gerado por `hosts/desktop/`). Sem `tailscale serve`/`funnel`.

## Git, remote e deploy

- Remote `nas`: repo bare em `nas:/home/fulano/Apps/git/redemoinho.git`, por ssh na tailnet. Privado, sem GitHub.
- O hook `post-receive` do remote atualiza o clone que o NAS roda, `/srv/redemoinho` (as units e os composes
  do NAS apontam para lá). Deploy no NAS: `git push nas`, e depois o `docker compose ... up -d` do stack.
  Nunca editar `/srv/redemoinho` à mão: o hook só avança (`--ff-only`) e para se houver mudança local.
- Backup: o NAS copia `/home/fulano/Apps/git` para o HD (`services/backup/bin/backup-git.sh`), que sobe ao B2.
- Conferir o NAS: `bash hosts/nas/test-espelho.sh` (arquivos instalados em `/etc` e o commit do clone).
