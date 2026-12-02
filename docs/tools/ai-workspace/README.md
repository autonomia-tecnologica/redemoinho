# ai-workspace

Configuração e harness do ambiente de trabalho, sem janela: o comando `workspace` prepara a config, as
settings geradas, o harness instalado e a linha de comando dos agentes. Quem abre e executa a sessão é a
ferramenta externa da pessoa.

> **Sem garantia (no warranty).** Este software é fornecido "como está", sem garantia de qualquer tipo,
> expressa ou implícita, incluindo comercialização, adequação a um propósito específico e não violação.
> Os autores não respondem por qualquer dano, perda de dados ou prejuízo decorrente do uso ou da
> impossibilidade de usar este software. A licença completa está em [`LICENSE`](../../../tools/ai-workspace/LICENSE).
>
> O workspace executa um agente de IA com acesso ao seu sistema de arquivos, terminal e credenciais. Use
> por sua conta e risco: revise as permissões, mantenha backups e leia o código antes de confiar.

## O que é

- **Headless.** Não abre janela, não desenha interface, não mantém processo residente, servidor nem
  socket próprio. Cada comando roda, faz o seu trabalho e termina.
- **Prepara, não executa.** `workspace env [perfil]` imprime as variáveis e `workspace command [perfil]`
  imprime a linha do agente; o processo sobe pela ferramenta de sessão da pessoa.
- **Dois harnesses.** `claude` (Claude Code) e `opencode` (OpenCode) passam por adaptadores; toda
  diferença entre eles mora em `src/agents/`.
- **Herdr é a integração externa (alvo, /185/191/192).** O Herdr é a ferramenta de sessão; o
  workspace entrega o ambiente e a linha de comando, e o adaptador `src/herdr.py` fala com ele só no
  que um comando do workspace usa hoje: `open`, `restart` e `worktree new|list|remove`. Observação,
  espera e `notification show` não ganham wrapper: quando um plugin ou ação do Herdr precisa disso, ele
  chama `herdr` direto. O aviso de `done`/`blocked` é nativo do Herdr (toast/som); o workspace não faz
  polling, não mantém daemon nem guarda estado de sessão. Nada executa o agente, envia prompt, roda
  comando no terminal ou fecha o terminal. O workspace não expõe API de controle, socket nem servidor
  próprio. Sem o Herdr instalado, `install`, `config`, `update`, `env`, `command`, `backlog` e `worktree
  merge` continuam funcionando; `open`, `restart` e `worktree new|list|remove` falham curto, como o
  `open`. Mínimo de código: wrapper só com consumidor; `tests/test_herdr.py` reprova função pública do
  adaptador sem chamador em `src/` ou `herdr-plugin/`.
- **Núcleo pequeno.** Config, perfis, settings, instalação, atualização, `worktree merge` e leitura do
  `a lista de pendencias`.

## Instalação

De uma linha, sem clonar na mão:

```sh
curl -fsSL https://raw.githubusercontent.com/org-exemplo/ai-workspace/main/install.sh | sh
```

O script baixa o código para `~/.local/share/ai-workspace/app`, cria o comando `workspace` em
`~/.local/bin` e roda o instalador em texto: dependências, autocomplete, `config.yaml` inicial, harness e
hooks do Claude Code. Ele não executa comando administrativo; quando falta um pacote, mostra o comando
para você rodar com a elevação que usa. Requer Python >= 3.9, bash e git; Linux, macOS e WSL2 são
suportados.

Quem desenvolve roda `./install.sh` do próprio clone (modo dev): é o mesmo instalador, sem baixar nada.

Desfazer: `bash ~/.local/share/ai-workspace/app/remove.sh`. Ele restaura o que o instalador mudou, apaga o
clone e o link, e só remove a pasta se for um clone git deste repo, nunca um checkout de dev ou symlink.

Atualizar: `workspace update` mostra a versão instalada e a remota e o que muda; `workspace update
--apply` aplica e roda `config update --apply`. `workspace update --rollback` volta a revisão anterior.

## Configuração

Um único `~/.config/ai-workspace/config.yaml` (`AT_WS_CONFIG` troca o caminho). O modelo é
[`config/config.example.yaml`](../../../tools/ai-workspace/config/config.example.yaml). O alvo do config é:

```yaml
manage: true
harness_managed: true
ask_gate: warn
decisions: ~/.config/ai-workspace/decisions.md
profiles:
  claude: claude
  opencode:
    harness: opencode
    command: opencode
```

`manage: false` deixa o agente como está: nenhuma settings é gerada e nenhum hook é registrado.
`harness_managed: false` não copia o `HARNESS.md` nem aponta `~/.claude/CLAUDE.md` para ele.
`decisions` é o arquivo de decisões da pessoa, fora de qualquer repo.

`workspace config update` compara a config com o modelo e mostra o que falta; `--apply` acrescenta só o
que falta, com backup e sem alterar nem remover o que você tem.

## Comandos

```text
workspace --help | --version       esta ajuda; versão do checkout
workspace install [--text]         instala o workspace (instalador)
workspace install-hooks            registra o gate nos hooks do Claude Code
workspace update [--apply|--rollback]  mostra a atualização; --apply aplica; --rollback volta
workspace doctor [--warn]          confere o harness instalado
workspace config [update [--apply]]  mostra a config; update compara e acrescenta
workspace open <repo> [--agent claude|opencode] [--label nome] [--machine LABEL] [--session NOME] [--remote ALVO]  abre workspace e agente no Herdr
workspace restart [repo] [--server] [--machine LABEL] [--session NOME] [--remote ALVO]  reinicia o agente do espaço ou o servidor Herdr
workspace tasks [--json|--next]    lista o backlog do repositório atual, agrupado por categoria
workspace worktree new|list|remove <repo> ... [--machine LABEL] [--session NOME] [--remote ALVO]  cria, lista e remove pelo Herdr
workspace worktree merge <repo> <branch>       merge git no checkout principal
workspace backlog list|check|parallel  lista/valida as tarefas do a lista de pendencias
workspace env [perfil]             exports para a ferramenta de sessão externa
workspace command [perfil]         linha do agente (não executa)
workspace migrate                  cria a estrutura e migra o estado antigo
```

`workspace backlog` lê o `a lista de pendencias` local do ai-workspace quando ele existe (modo dev) e o da raiz
do monorepo quando não existe (clone limpo). `workspace tasks` lê o backlog do repositório atual.

Cada item do `a lista de pendencias` tem título no cabeçalho, `- Descrição: <uma linha>` e `- Categoria:`; os dois
campos são obrigatórios em item novo e `workspace backlog check` reprova a falta. Item antigo sem
`Descrição:` cai no fallback (`Pedido`, `Escopo`, `Contexto`, `Aceite` ou o título) sem quebrar. O
`workspace tasks` agrupa por categoria e mostra `#id prioridade status · título` com a descrição em
linha quebrada na largura do terminal (mínimo de 60 colunas). `--json` traz os mesmos itens, com
`category` e `description`.

`workspace open <repo>` mantém um workspace por repositório. Na criação, o agente principal sobe no
próprio espaço, no terminal central: `open` não abre terminal de shell nem divide terminal (os
subagentes você coloca depois, à direita). Se já existe workspace com um terminal no repo resolvido, o
comando foca esse workspace (preferindo o workspace de onde você chamou quando o cwd bate, para `open .`
não pular para outro espaço do mesmo repo) e republica o resumo do backlog, sem criar espaço, dividir
terminal ou subir agente. Um repo diferente (inclusive um checkout de worktree) abre o espaço próprio.
O nome do agente vem do nome da pasta do repo (minúsculo, com `-` no lugar do que não for `[a-z0-9_-]`),
com sufixo `-2`, `-3`… quando já existe agente vivo com essa base; o nome do perfil (`claude`/`opencode`)
não é usado cru. `--agent` e `--label` continuam valendo na criação.

`workspace restart [repo]` reinicia só o agente do espaço Herdr do repo (argumento ou cwd): fecha o
espaço e o recria com o mesmo harness do agente atual (o perfil configurado para ele) e as settings
geradas no momento; sem agente no espaço, usa o perfil padrão. O agente volta no terminal central e os
tokens das tarefas são republicados. As abas e painéis extras do espaço fechado se perdem; o desenho
continua um espaço e um agente por repo. `workspace restart --server` para o servidor Herdr inteiro e
sobe um servidor headless; reabra o cliente com `herdr` quando ele voltar. Sem o workspace do repo ou
sem o servidor rodando, o comando falha em uma linha, sem traceback e sem efeito.

O comando visível só valida e agenda: rodar `restart` de dentro do próprio agente fecharia o espaço (e
mataria o comando) antes de recriá-lo. Um helper destacado recebe o pedido, espera o comando visível
sair e então fecha e recria o espaço, ou para e sobe o servidor. O log do helper fica em
`~/.config/ai-workspace/state/restart.log` (ou em `$WS_STATE/restart.log`), sem segredo.

`open`, `restart` e `worktree new|list|remove` aceitam o prefixo global do Herdr sem inventar host:
`--machine <label>` (máquina já salva no Herdr), `--session <nome>` e `--remote <alvo-ssh>`. O valor
vai como você digitou e na ordem `--machine`, `--session`, `--remote`, antes do subcomando do Herdr.
Sem as opções, o argv do Herdr continua igual. `env`, `command`, `backlog` e `tasks` não aceitam essas
opções. Uma falha de conexão ou um erro do Herdr volta em uma linha, sem repetição automática; o
workspace não abre evento ao vivo. `restart --server` é a exceção: pede ao Herdr para parar e subir o
servidor do alvo informado, sem servidor próprio; o cliente continua sendo aberto por você.

## Worktrees

`workspace worktree new|list|remove` é um wrapper mínimo de `herdr worktree create|list|remove`. O Herdr
é dono do checkout e do workspace; o workspace só resolve o nome do repo, valida a branch e imprime o que
o Herdr devolveu.

- `new <repo> <branch> [base]` chama `herdr worktree create --cwd <repo> --branch <branch> [--base
  <base>]`, abre o workspace e imprime o caminho do checkout.
- `list <repo>` chama `herdr worktree list --cwd <repo>` e imprime `branch<TAB>caminho`.
- `remove <repo> <branch> [--force]` localiza o workspace do worktree e chama `herdr worktree remove
  --workspace <id>`. Sem `--force`, um worktree sujo falha; `--force` só é passado quando você pede. A
  branch não é apagada; se quiser, remova com git depois.
- `merge <repo> <branch>` continua git (`git merge --no-ff`): o Herdr não mergeia, e as opções de
  máquina/sessão/remote não têm efeito nele.
- `--trust-repository` nunca é passado. Um repositório não confiável falha com a mensagem do Herdr;
  confie nele pelo Herdr só depois de verificar o repositório.
- O antigo preparo de `.workspace.yaml` (`include`, `shared` e `setup`) não é aplicado: o Herdr não o
  cobre. Copie `.env` e arquivos locais, instale dependências e rode o setup do repo por conta própria
  (ou deixe isso num script do próprio repositório).

Sem `herdr` no `PATH`, `new`, `list` e `remove` falham curto com o comando de instalação; `merge`
continua funcionando.

## Sidebar do Herdr

A sidebar é desenhada pelo Herdr; o workspace não tem interface nem tema próprio. `workspace open` e
`workspace tasks` publicam só o resumo do backlog como metadata de workspace (`--source
redemoinho.tasks`), e o Herdr mostra os tokens onde você mandar:

| token | valor |
|---|---|
| `$tasks` | itens abertos do `a lista de pendencias` |
| `$next` | id do próximo item (vazio quando não há) |
| `$task` | título do próximo item |
| `$desc` | descrição curta do próximo item (até 120 caracteres) |

`workspace`, `branch`, `git_status`, `agent`, `terminal_title` e `state_icon` já são campos do Herdr;
não vêm do workspace. Para ver os quatro tokens na linha de espaços, mescle no seu
`~/.config/herdr/config.toml`:

```toml
[ui.sidebar.spaces]
rows = [
  ["state_icon", "workspace"],
  ["branch", "git_status"],
  ["$tasks", "$next"],
  ["$task"],
  ["$desc"],
]
```

`rows` é a lista de linhas da sidebar; cada linha é uma lista de campos. Ajuste a ordem e junte os
tokens numa linha só se preferir (por exemplo `["$task", "$desc"]`).

Em `[ui.sidebar.agents]` as linhas usam só os campos do Herdr, o workspace não publica pane
metadata. O formato abaixo é o padrão do Herdr; ajuste à vontade:

```toml
[ui.sidebar.agents]
rows = [["state_icon", "workspace", "tab"], ["agent"], ["terminal_title_stripped"]]
```

A sessão gerencia a config da máquina; o tema do Redemoinho (`brand/`) não escreve `[ui]`. Sem o
Herdr, `workspace tasks` continua listando o backlog; publicar o token é best effort e nunca quebra o
comando.

## Plugins do Herdr

Além de `redemoinho.tasks` (documentado em [`docs/harness/README.md`](../../harness/README.md)), o workspace traz
quatro popups linkáveis em subpastas de [`herdr-plugin/`](../../../tools/ai-workspace/herdr-plugin/). Todos usam
`placement = "popup"` (80% × 70%), leem `HERDR_PLUGIN_CONTEXT_JSON` e chamam `herdr`, `bin/workspace`,
`git` ou `gh` direto. Nenhum abre socket, servidor ou interface própria, e nenhum duplica o parser do
`a lista de pendencias` nem a lógica de `src/`.

| plugin | id | o que faz |
|---|---|---|
| `repos` | `redemoinho.repos` | lista os repos da config e abre o escolhido com `workspace open` |
| `diff` | `redemoinho.diff` | mostra status e diff do worktree com `git -C`, somente leitura |
| `github` | `redemoinho.github` | mostra PRs e checks com `gh`; commita e empurra por ação explícita |
| `sessions` | `redemoinho.sessions` | lista os agentes vivos do espaço atual com `herdr agent list` |

Linkar cada um (ação da pessoa; o Herdr não vem instalado):

```bash
herdr plugin link tools/ai-workspace/herdr-plugin/repos
herdr plugin link tools/ai-workspace/herdr-plugin/diff
herdr plugin link tools/ai-workspace/herdr-plugin/github
herdr plugin link tools/ai-workspace/herdr-plugin/sessions
```

Abrir o popup da janela atual:

```bash
herdr plugin pane open --plugin redemoinho.repos --entrypoint repos
herdr plugin pane open --plugin redemoinho.diff --entrypoint diff
herdr plugin pane open --plugin redemoinho.github --entrypoint github
herdr plugin pane open --plugin redemoinho.sessions --entrypoint sessions
```

Como no plugin de tarefas, a tecla aponta para o mesmo `plugin pane open`. No `repos`, `Enter` abre o
primeiro, um número ou nome abre o escolhido e `q` sai; `workspace open` é quem sobe o agente e o espaço,
nunca o plugin. `diff` só roda `git rev-parse`, `git status` e `git diff` (com `--no-optional-locks`);
`github` lista `gh pr list` e `gh pr checks`, avisa curto quando o `gh` não está no `PATH` e, nas ações
explícitas, commita e empurra com `git`; `sessions` só lê `herdr agent list` e filtra o espaço atual.
Fora das ações do `github`, nenhum deles executa agente, envia entrada, fecha pane/sessão, commita,
empurra ou cria/remove worktree. Nos popups de leitura, `Enter` ou `q` fecha.

### Commit e push pela sessão

O popup continua de leitura. Quem fecha a fatia chama as ações pela linha de comando, do diretório do
worktree:

```bash
redemoinho github commit -m "mensagem" [caminhos...]
redemoinho github push [remote]
```

Sem `caminhos`, o commit usa só o que já está em stage. Com caminhos, o plugin roda `git add -A --` neles
antes do commit. `-m` repetido vira parágrafo, então a mensagem pode fechar com `-m "AI Generated"`.
`push` empurra o branch atual para o mesmo nome no remote (padrão `origin`) e nunca usa `--force`.
`--dry-run` mostra o comando sem executar, e `--cwd DIR` escolhe o repositório quando o comando roda
fora dele.

A chave vem de `HERDR_GIT_SSH_KEY` ou, quando existe, de `~/.ssh/id_ed25519`. É a chave da pessoa ou
uma deploy key, autorizada no GitHub pela pessoa; para a sessão commitar sem passphrase, aponte
`HERDR_GIT_SSH_KEY` para uma chave sem passphrase. O plugin não lê, copia nem guarda o segredo. O git roda
com `GIT_TERMINAL_PROMPT=0` e o ssh com `BatchMode=yes` e `SSH_ASKPASS_REQUIRE=never`, então credencial
faltando falha com mensagem curta em vez de abrir prompt ou janela de passphrase. O remote precisa ser
SSH (`git@github.com:...`) ou usar um credential helper já configurado; remote HTTPS sem credencial
falha no mesmo caminho.

Sem plugin linkado, o workspace continua igual: nada em `src/` ou `bin/` depende dele.

## Notificação de done e blocked

O Herdr classifica o agente em `idle`, `working`, `blocked` e `done`. O aviso de `done` (terminou) e
`blocked` (pede aprovação) é do Herdr: quando o agente muda de estado num espaço em segundo plano, o
próprio Herdr mostra o toast e toca o som conforme a sua config. O workspace não observa o agente, não
faz polling, não mantém daemon, cron ou estado de sessão e não chama `notification show` sozinho.

Para ligar o toast e ajustar o som, mescle no seu `~/.config/herdr/config.toml`:

```toml
[ui.toast]
delivery = "system"   # off (padrão) | herdr | terminal | system
delay_seconds = 1

[ui.sound]
enabled = true
# path = "sounds/notification.mp3"        # som para todos os avisos
# done_path = "sounds/done.mp3"           # só término
# request_path = "sounds/request.mp3"     # só pedido de aprovação
```

O toast vem desligado (`delivery = "off"`) e o som vem ligado; ajuste os dois como preferir.

- `delivery` escolhe onde o popup aparece: `herdr` (toast interno), `terminal` (notificação do
  terminal externo) ou `system` (serviço do sistema); `off` desliga.
- `done_path` cobre `done` e `request_path` cobre o pedido de aprovação (`blocked`); `path` vale para
  todos. Caminhos de mp3 relativos são resolvidos a partir da pasta da config.
- Vale para espaço em segundo plano; o agente em foco você já está vendo.
- Para um aviso manual e pontual, com título e corpo curtos, chame o Herdr direto:
  `herdr notification show "<título>" --body "<corpo>" --sound done|request`. O workspace não embrulha
  esse comando.
- Depois de editar, `herdr config check` valida a config; um mp3 em falta é avisado e o Herdr usa o som
  padrão.

Sem o Herdr, nada disto existe e nada quebra: os demais comandos seguem sem notificação.

## Ciclo do agente

1. A pessoa escolhe um perfil da config e abre a ferramenta de sessão.
2. `workspace env` e `workspace command` entregam o ambiente e a linha.
3. Antes da linha, o adaptador do harness gera os arquivos que o agente lê (settings do Claude, config
   do OpenCode, apontamento do `HARNESS.md`).
4. A ferramenta externa sobe o processo e é dona do id, da retomada, da janela e do encerramento. O
   workspace não guarda id de sessão, não restaura aba e não mata processo que não criou.

Sem `herdr` no `PATH`, só o comando que depende dele falha, com mensagem curta e o comando de
instalação: `open`, `worktree new`, `worktree list` e `worktree remove`. `worktree merge` não depende.

## Segurança

O workspace não eleva privilégio, não executa comando administrativo e não instala pacote. Comando
administrativo pedido à sessão é decisão da pessoa: a sessão pede fora da interface do agente, mostra o
comando inteiro e espera a autorização antes de qualquer execução.

O gate do harness (`security/gate.py`) e o `deny` de `docs/harness/enforced.yaml` são o freio determinístico; o
`HARNESS.md` é a regra lida pela LLM. Detalhes, garantias e riscos aceitos em [`SECURITY.md`](SECURITY.md).

## Desenvolvimento

- Arquitetura e donos: [`ARCH.md`](ARCH.md).
- Formato do documento: [`docs/harness/arch-format.md`](../../harness/arch-format.md).
- Dono único por efeito: [`docs/harness/choke-point.md`](../../harness/choke-point.md).
- Prova das invariantes: `python3 -m unittest tests.test_architecture`.

O código é em inglês; o texto ao usuário passa por `i18n/` (pt-BR é o locale principal).
