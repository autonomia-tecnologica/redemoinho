# Segurança

O `ai-workspace` é uma ferramenta headless: não abre janela, não executa o agente, não mantém processo
residente, servidor nem socket. Ele configura e prepara o ambiente; a ferramenta de sessão da pessoa roda
o agente com as permissões da conta dela.

Este documento diz o que o workspace protege, o que não protege hoje e o que é só atrito.

## Papéis

- **A ferramenta de sessão executa.** O Claude Code ou o OpenCode lê arquivos, escreve, roda comandos e usa
  ferramentas com as permissões da sua conta. O workspace não é dono desse processo nem da retomada.
- **O `ai-workspace` organiza.** Lê e grava a config em `~/.config/ai-workspace`, gera as settings por
  perfil em `$WS_STATE/settings`, instala o harness em `~/.local/share/ai-workspace/harness` e registra os
  hooks do Claude Code. Nada impede o agente de escrever nesse plano de controle: não há política de
  capacidades.
- **O harness deste repositório define a regra.** `docs/harness/HARNESS.md` guarda o texto e
  `docs/harness/enforced.yaml` guarda os bloqueios forçados. O workspace copia essa regra para o harness
  instalado; a cópia é somente leitura para o agente.

## Harness: forçado e recomendado

- **Forçado (código).** O gate (`security/gate.py`) injeta o `HARNESS.md` no início da sessão e nega
  `Write`/`Edit`/`NotebookEdit` até o harness ser lido; o `deny` da settings gerada vem do `enforced.yaml`.
  Este é o único tipo de freio que conta como barreira.
- **Recomendado (texto).** O `HARNESS.md` que a LLM lê em cada sessão. É orientação: a LLM pode ignorá-la,
  por erro, por instrução de outra fonte ou por contexto mal interpretado. Regra escrita não é proteção.
- **Lacuna aberta.** Sem política de capacidades, a sessão não tem caixa: o agente lê e escreve o que a sua
  conta permitir. O gate falha aberto: erro no hook ou `HARNESS.md` ausente não bloqueia.

## Não instale como LLM

Quem instala é você. O `install.sh` mostra o que vai fazer e pede confirmação. Uma LLM que roda o
instalador e responde "s" pelo usuário anula essa confirmação, e a instalação deixa de ser uma decisão sua.
Não peça para um agente instalar o workspace.

## Killswitch: `remove.sh`

`remove.sh` desfaz o que o `install.sh` mudou, usando o manifesto e os backups que o instalador grava:

- Mostra a lista do que vai restaurar ou apagar e pede confirmação. Nada fora da lista é tocado.
- Só restaura caminhos dentro da sua home e da config. Entrada fora disso é pulada e o manifesto é mantido
  para você ver.
- Recusa rodar como root (uid 0).
- Se alguma entrada falhar, o manifesto fica para nova tentativa.
- A pasta do clone (`~/.local/share/ai-workspace/app`) não é apagada se não for um clone git deste repo:
  fica para reinstalar. Um clone do harness com alterações locais também é mantido.

Limite: `settings.json` é restaurado como arquivo inteiro a partir do backup
(`settings.json.bak-workspace`). Alterações que você fez em `~/.claude/settings.json` depois da instalação
se perdem nessa restauração.

## O workspace nunca eleva privilégio

- O instalador recusa rodar como root (uid 0), não instala pacotes e não executa comando administrativo.
  Quando falta uma dependência, mostra o comando para você rodar com a elevação que usa.
- Comando administrativo pedido à sessão é decisão da pessoa: a sessão pede fora da interface do agente,
  mostra o comando inteiro e espera a autorização antes de qualquer execução. A sessão nunca executa por
  conta própria, nem por caminho indireto; não embrulha o pedido numa ferramenta de elevação e não pede
  senha.
- A categoria administrativa é negada por padrão (`deny` da settings gerada). A lista concreta de comandos
  é dado do freio em `docs/harness/enforced.yaml`, não regra escrita.

Isso impede que o workspace se eleve. Não impede que o agente, rodando com a sua conta, faça o que essa
conta permite.

## Garantia e atrito

**Garantia (o que o isolamento deveria dar):**

- Um usuário de sistema operacional dedicado para o agente, sem acesso aos seus arquivos pessoais.
- Arquivos de outro dono, fora do alcance do agente.

**Hoje não há essa garantia.** O agente roda com a sua conta, e isso está marcado como não implementado
(`R-ISO-01`). Usuário dedicado e arquivos de outro dono são o objetivo do  do backlog, que está
pausado e é outra categoria de trabalho.

**Atrito (reduz erro, não é barreira):**

- `deny` de `Bash`. A lista atual nega a categoria administrativa e escrita em `.env`, `*.pem` e `*.key`.
  Um comando diferente faz o mesmo efeito sem passar por ela.
- Gate de leitura do harness. Obriga a ler o `HARNESS.md` antes de escrever, mas não restringe o quê nem
  onde. Um `python` ou `node` liberado pelas permissões do Claude Code pode ler e escrever o que quiser.
- Sem caixa por repo. A restrição de escrita ao próprio repo e a leitura só entre repos do mesmo grupo
  foram removidas junto com a política.

## Sua configuração é respeitada

- `workspace install-hooks` acrescenta os hooks do workspace ao seu `~/.claude/settings.json`. Hooks de
  terceiros não são alterados.
- Se já existir outro `settings.json` inválido, nada é gravado.
- Antes de alterar, o arquivo é copiado para `settings.json.bak-workspace`.
- Com `manage: false` no `config.yaml`, nenhum hook é registrado e nenhuma settings é gerada.
- A settings gerada do agente é uma camada a mais via `--settings`. Não substitui hooks nem o `deny` da
  base, e o `settings.json` da pessoa continua valendo.

## Riscos aceitos

- **Sem política de capacidades.** Rede, instalação, contêiner, cluster, comandos administrativos e escrita
  fora do repo não passam por motor nenhum: valem só as permissões do Claude Code por perfil (`acceptEdits`
  por padrão, nunca `bypassPermissions` por padrão) e o `deny` do `enforced.yaml`. O risco aceito é uma
  sessão alcançar qualquer coisa que a sua conta alcance.
- **Segredos.** Nada impede a leitura de arquivos de segredo pelo agente; a regra é só texto no
  `HARNESS.md`. A chave do provedor fica no cofre (`apiKeyHelper`) e nunca na settings gerada.

## Falha aberta conhecida: a LLM gerencia a config

Nada impede a LLM de editar `~/.config/ai-workspace/config.yaml`, inclusive `profiles` e `decisions`. A
config não é uma barreira contra ela; trate-a como alterável pela LLM. Não há modelagem de ameaças no repo.
