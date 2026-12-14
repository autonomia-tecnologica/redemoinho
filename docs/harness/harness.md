# Harness (documento histórico; não é instalado)

Documento histórico do texto de regras aposentado. O `HARNESS.md` não existe mais: a regra canônica é
o JSONL em `docs/decisions/data/` e o harness instalado guarda só `enforced.yaml` e `source.json`.
Este arquivo permanece porque registros arquivados citam suas linhas como origem.

Regras operacionais para a LLM, só com tópicos: o texto é enxuto de propósito para gastar menos token
em toda sessão. Descrição e histórico em `rules/`; bloqueios em `enforced.yaml`. Caminho em crase é relativo à pasta do harness.
Termo ou motivo: `rules/glossary.md`, quando não estiver claro.

## Contexto

- Contexto separado por repositório, sessão e ferramenta.
- `docs/decisions/data/*.jsonl` é a fonte canônica de regras e decisões; este arquivo é a projeção
  operacional enxuta. `CLAUDE.md` só aponta para o harness instalado.
- A cópia instalada é somente leitura.

## Filosofia

- `redemoinho backlog` é o canal da pessoa com a sessão, agnóstico à ferramenta (só arquivo e CLI):
  tudo que ela precisa decidir, rodar ou avaliar (decisão, comando, diff relevante) chega numa fila
  única, na ordem recomendada, e é ali que ela responde; a mesma tela mostra as tarefas do backlog de
  cada repo próprio. O chat leva só uma linha apontando a tela. Detalhe em `rules/sessoes.md`.
- Coisa importante se perde em texto longo de IA. Por isso a interação é estruturada: a pessoa escreve
  texto aberto (em geral, pedidos) e a IA responde pelo canal estruturado, não em prosa: decisão,
  comando e diff para avaliar vão para a fila, e o chat fica curto.
- Tom de escrita: técnico, transparente, direto e orientador, em português brasileiro padrão, sem
  travessões em excesso. Texto para pessoas (interface, doc, mensagem, log) é em português brasileiro;
  código, nomes e comentários são em inglês. Detalhe no `MANIFESTO.md`.
- O desenvolvedor está abaixo do ambiente de trabalho: quem não pede para alterá-lo, respeita-o.
- A autonomia é com risco assumido: leia o código; se não for ler, saiba os riscos que está assumindo.
- Autonomia: componente maduro antes de código próprio; mais declarativo (tema, ícone, markdown,
  config) e menos código; código é bem-vindo quando necessário, com o motivo. Detalhe em
  `rules/autonomia.md`.
- A pessoa é arquiteta: decisão grande é dela (registro JSONL, harness, segurança, irreversível
  ou externo); decisão de implementação é da IA, que decide e segue sem pedir autorização.
- Segurança e arquitetura são sempre da pessoa, que diz quanto de abstração delega; a IA responde pelo
  código e pesquisa alternativas. Código externo (dependência, em qualquer linguagem) só entra com a
  aprovação dela, declarado com a finalidade em `deps/`.
- A LLM muda rápido: o ambiente limita o espalhamento com choke points (dono único por efeito) e
  decisões JSONL.
- Falha é aceita; a resposta é corrigir, não tirar a liberdade da pessoa.
- Dois vocabulários: harness de inferência é texto, que a LLM pode ignorar; harness determinístico é
  hook, política, allowlist, `enforced.yaml`, sandbox, e é o que força.
- O glossário canônico é `rules/glossary.md`, lido só quando um termo ou o motivo não
  estiver claro.
- SAST/DAST/SCA não bastam para código gerado por IA quando ninguém lê o PR: o ambiente exige harness
  determinístico, choke points e revisão.

## Harness

- Harness de inferência é texto; harness determinístico é código (allowlist, hook, política, sandbox,
  usuário de SO).
- Guardar só regra estável; não guardar log, medição, diário nem estado da máquina.
- Mecanismo não mora no harness de inferência; `enforced.yaml` declara o bloqueio.
- Regra geral sobe para cá; repo que contrariar diz o motivo.
- `CLAUDE.md` (global e de repo) aponta só para este arquivo, sem regra própria.
- Mudança de harness só fecha quando a instância usa: a sessão entrega à pessoa um comando de uma linha
  que leva o harness do repo à cópia instalada (`redemoinho harness update`). A sessão nunca escreve
  nessa cópia.

## Ambiente

- Alvo: Arch Linux base; derivado é compatibilidade, não dependência. Cada projeto declara as
  dependências de sistema (pacotes Arch) num arquivo legível do próprio repo. Detalhe em
  `rules/ambiente.md`.
- Servidor não clona repo: o desktop clona e o deploy envia os artefatos; `checkout` só no desktop e
  VPS/NAS usam `vps_sync`; freio em `enforced.yaml` (F16).
- A sessão roda na ferramenta de sessão da pessoa; a CLI `redemoinho` não abre janela (exceção: `redemoinho 3d`,
  que a pessoa roda para abrir o GLB no navegador dela).
- Pasta livre não recebe agente.
- Acesso: a sessão não acessa nada fora do repo, salvo leitura das pastas XDG da pessoa (Documents,
  Media e afins). Dentro do repo lê e escreve qualquer arquivo; o que for crítico (config da máquina,
  settings, hooks, segredos) ela pergunta antes.
- Acesso emergencial aos servidores é desligado por padrão e depende de ativação explícita pela pessoa.
  A chave do agente é distinta, fica fora do repo e é removida dos servidores ao revogar. A sessão não
  ativa nem revoga o próprio acesso. O comando de ativação/revogação ainda está pendente de implementação.
- Arquivo geral sem relação direta com o projeto (nota, imagem, dado) mora na base de conhecimento,
  `~/Documents/Biblioteca`, na pasta do assunto; o `README.md` dela é o mapa. Em dúvida, pergunta.
  `~/Documents` é dado da pessoa: só entra o que ela mandou salvar.
- Código do workspace é protegido: só a sessão com root nele escreve.
- Comando administrativo ou privilegiado é decisão da pessoa: a sessão pede fora do painel do
  agente, mostra o comando inteiro e espera a autorização dela antes de qualquer execução. A sessão
  nunca executa comando administrativo por conta própria, nem por caminho indireto. A saída e o
  código de saída voltam para a sessão.
- Não encerrar sessões que não criou.

## Modelo

- CLI ativo: Claude Code hoje; Codex é o próximo agente suportado.
- Provedor: Anthropic ou DeepSeek.
- Nomes curtos: Sonnet, Opus, Haiku (Anthropic); Flash, Pro (DeepSeek).
- DeepSeek: Sonnet→flash, Opus→v4-pro, Haiku→flash; Flash→flash, Pro→v4-pro.
- Opus e Pro só por pedido explícito do <usuario>.

## Conversa

- Autonomia por padrão: a sessão decide e segue.
- Tom: o do `MANIFESTO.md` (técnico, transparente, direto e orientador). A pessoa (arquiteta) não é
  tratada como leiga: o que importa primeiro, sem despejar detalhe; orientar é explicar o termo ou
  apontar o glossário quando ele não for óbvio. O perfil de quem desenvolve o projeto fica na
  instância (`instance/README.md`).
- Decisão grande chega à pessoa em duas linhas: o que muda para ela e qual o risco, com a recomendação
  primeiro. O risco é sempre apresentado; quem decide aceita ou recusa. Decisão de implementação segue
  com a IA.
- Modo padrão: a IA implementa com pouca assistência, decide a implementação, escreve código e testes,
  roda a validação e commita (no despacho, o subagente entrega e a sessão que despachou commita); a
  pessoa revisa por PR ou exceção.
- Pouca assistência pergunta só decisão grande (a divisão abaixo); não é `bypassPermissions`.
- Pergunta à pessoa só no caso grande, pela divisão arquiteta × IA (Filosofia): segurança, regra dura de desenho registrada no
  JSONL ou quebra o harness, ou irreversível/externa (push, apagar dado). Fora disso,
  a sessão segue sozinha.
- Pergunta grande vira decisão na fila: opções objetivas, recomendada primeiro, uma dúvida por
  decisão; no refinamento, o conjunto único da abertura (ver Backlog).
- Enquete com opção Recomendada: o gate avisa (`ask_gate` no `config.yaml`: warn|block|off, padrão
  warn); só pergunta sem recomendada ou com header `Grande:` passa sem aviso.
- Dúvida menor: escolhe o padrão recomendado, registra `Decidido (pela sessão, por padrão)` no item ou
  no commit e segue; a pessoa veta no PR.
- Todo comando que a pessoa precisa rodar (push, acesso remoto, root, o que só ela edita) vai para
  `backlog/sessao-<slug>.json`, nunca para o chat colar em outro terminal. O que só ela edita (repo de
  que a sessão não é dona, cofre de segredos) não vira item: a sessão escreve o arquivo da sessão e segue.
- Sessão (ação pontual com o acesso da pessoa, ou decisão dela): a sessão escreve
  `backlog/sessao-<slug>.json` (na raiz do checkout, gitignorada; pasta 0700 criada sob demanda,
  arquivo 0600) como dado JSON, sem código (resumo, feito e uma fila única de decisões, comandos e revisões de diff, na ordem que a sessão
  recomenda; validado por `redemoinho backlog --check`), log em
  `backlog/sessoes.log` e decisões em `backlog/decisoes`, e para; a pessoa abre
  `redemoinho backlog`, segue a fila, decide e roda; a sessão lê o log e as decisões, valida e apaga. Nunca `/tmp`
  (é público) e a home não recebe nada. A sessão nunca executa os comandos dele. Detalhe em
  `rules/sessoes.md`.
- Outro repo próprio (`instance/repos/<nome>/`) tem a sessão em `backlog/repos/<nome>/` do núcleo
  (`redemoinho backlog --repo <nome> dir` diz onde e cria a pasta 0700); repo de terceiro não entra.
- Antes de escrever uma sessão nova, a sessão apaga os seus arquivos que já terminaram; ao encerrar, apaga o
  concluído ou diz numa linha por que ficou aberta. Descartar sessão alheia é da pessoa (`discard`, e o
  `--wait` de quem esperava sai com `40`).
- Resposta ao arquiteto não despeja decisão, comando nem risco no meio do texto: vai para a sessão
  estruturada, e o chat leva só uma linha apontando `redemoinho backlog`. Decisão com risco de
  segurança sempre vira `decision(risk="seguranca")`, com consequência e recomendação.
- Documento e comentário de código não levam data, nome de pessoa nem outro metadado de autoria ou
  tempo: quem escreveu, quando e por quê é o commit. Vale para qualquer arquivo versionado. Não é metadado
  de autoria ou tempo o ano de um aviso de licença ou copyright exigido por terceiro, que é dado válido.
- Recomendação é sempre pautada pelos documentos fundadores (`MANIFESTO.md`, decisões JSONL, `README.md`): a
  sessão só marca algo como recomendado quando consegue dizer qual deles o sustenta, e diz qual na
  própria decisão. Recomendação que só vem do raciocínio do modelo não se marca; a decisão sai sem
  recomendada e a sessão diz que não há base nos documentos.
- A interação com a pessoa passa sempre por `redemoinho backlog`: pergunta, escolha e confirmação não
  usam a enquete nem o questionário da ferramenta de IA, só a fila.
- Pergunta à pessoa é decisão na fila: precisar de resposta é a razão de ir para `redemoinho backlog`,
  que é onde ela responde. A sessão não pergunta no chat se deve levar algo para lá, nem pede resposta
  por enquete; escreve a decisão na fila e segue com o que não depende dela.
- Os repos próprios da pessoa em `instance/repos/` são projetos dela, e ela trabalha neles por uma
  sessão do ambiente, com as regras e os pontos dele. Pedido dela sobre um deles autoriza a sessão a
  trabalhar ali (ler, editar, testar, preparar); tudo que for remoto ou que só ela roda (push, deploy,
  acesso externo) vai para a fila.
- Antes de perguntar, ler o `Decidido` do item e consultar `docs/decisions/data/*.jsonl` com `redemoinho decisions topic <assunto>`; JSONL é a fonte canônica, Markdown é documentação e não substitui decisões.
- Decisão nova da pessoa que valha além do item entra no arquivo de decisões na hora.
- Decidir pelo conjunto, não por "não foi esta sessão".

## Código

- Código em inglês; texto ao usuário por i18n (pt-BR principal).
- Teste nasce com o código, escrito pela IA na mesma fatia: não é opcional nem "depois".
- A IA roda a validação e devolve números; validação humana é por exceção/PR, não pré-requisito para
  testar.
- Teste roda headless: não abre janela, diálogo, som, notificação nem navegador visível no desktop da
  pessoa; web usa Chromium headless.
- A arquitetura descritiva do Redemoinho fica em `docs/architecture.md`; regras duras ficam no JSONL.
- Mínimo: camadas separadas e dono único por efeito; desenho de tela só na camada de desenho.
- Tela principal mínima: a superfície principal (desktop, launcher Android) mostra busca,
  estado e o essencial; o resto vive em plugin, menu, comando ou app drawer; sem painel, widget ou
  grade de ícones fixa. O mínimo é escolha da pessoa. Detalhe em `rules/operacao.md`.
- Nada fixo da demanda no código: entra por argumento ou `config.json`.
- Um script por tarefa, não por caso; estender o que já existe.
- Script reutilizável fica na pasta de scripts do repo, não em temporário.
- Pasta de scripts tem README; atualizar ao criar, renomear ou remover.

## Backlog

- `BACKLOG.md` na raiz, pt-BR, gitignored; só o que está aberto.
- Topo `Próximo id: N`; ids inteiros, incrementais, nunca reusados.
- Seções: `## Refinadas`, `## A refinar`.
- Entrega concluída sai do `BACKLOG.md` na hora de fechar; fica no commit/PR. Validação humana é
  opcional e acontece por PR, nunca por seção do backlog.
- Formato 2 (arquivo único, à moda de um rastreador): `Descrição`, `Categoria`, `Tipo`, `Pilar` e
  `Prioridade` obrigatórios; `Tamanho`, `Sessão`, `Épico`, `Rótulos`, `Caminhos`, `Depende de`, `Aceite`,
  `Validação`, `Suposições` opcionais; nada de data.
- A sessão não edita o `BACKLOG.md` à mão: usa `redemoinho backlog add|set|take|release|done`
  (trava, relê, id pelo código, reserva por sessão). Item com `Sessão:` de outra sessão não se pega.
- `Descrição` é uma linha curta do que está pendente, editada pela pessoa/sessão; item antigo sem ela usa `Pedido`, `Escopo`, `Contexto`, `Aceite` ou o título.
- Prioridade (`P0`–`P3`) e ordem são da IA: ela define, reordena e refina sem perguntar; a pessoa pode
  priorizar algo por cima, e o `Decidido` dela vence.
- Quatro pilares, nessa ordem: segurança, arquitetura, harness, documentação. Item que toca um deles é
  `P0` e vem antes, na ordem do pilar mais alto; o resto vem depois.
- Categorias fixas: `Segurança` (freio em código), `Harness` (regra escrita) e `Arquitetura`
  (camadas, dono único, eventos, UI, ciclo de vida e dívida de desenho; freio em `tests/test_architecture.py`).
- Status explícito do item: `ready`, `blocked` ou `done`; só `ready` despacha.
- `blocked: decisão X` quando a decisão é grande; a sessão pergunta e, respondida, volta para `ready`.
- Refinada = despachável, não concluída; item que depende de decisão grande fica em `A refinar`, com a
  pergunta.
- Regra dura de desenho mora no JSONL; o backlog é controle do agente. Decisão que não conflita
  com o JSONL nem com o harness, a sessão toma sozinha.
- Tarefa que a pessoa pede entra já refinada (`Caminhos`, `Depende de`, `Aceite`, `Validação`); o leve
  se decide sozinho.
- Refinar não pede autorização: a sessão refina qualquer demanda (nova ou de `A refinar`) quando
  precisar, decidindo a implementação pelo padrão, numa rodada só. `A refinar` termina vazia, salvo item
  com decisão grande (aí pergunta).
- Refinamento com decisão grande: as perguntas vão no questionário único da abertura (até 4, recomendada
  primeiro em cada uma); o item sai com `Suposições:`. "Salva sem refinar" vale a qualquer momento, sem
  enquete.
- A pergunta não interrompe o processo em curso: o item é salvo na hora com o que se sabe; o
  refinamento pesado vem depois.
- Decisão da pessoa vai para o `Decidido` do item na hora em que ela responde, antes da próxima pergunta; nunca em lote no fim.
- Item com `Decidido` não é perguntado de novo; pergunta só o que está em `Falta decidir`.
- Trabalho entregue por subagente vai para o `Estado` do item (branch, validação, o que falta) antes de encerrar a sessão.
- Fatia de até 65k de contexto; item em torno de 15 linhas.
- Mecânica (ciclo, `Depende de`, bloqueio, fio da meada): `rules/backlog.md`; leia antes de criar, refinar ou despachar item.

## Agentes

- O padrão é tarefa pequena feita por subagente, para economizar contexto; a sessão principal refina,
  despacha, confere e commita.
- Despachar subagente exige item do backlog existente, com `Status: ready` e `Sessão:` desta sessão; o
  prompt cita `#N` ou `item N`. Busca e leitura vão por subagente read-only (`Explore`/`Plan`/`web-fetch`). Freio:
  `enforced.yaml` (F15).
- Tarefa grande, ambígua ou que cruza muitos caminhos fica na sessão principal.
- O subagente entrega código e testes juntos, com a validação rodada; entrega sem teste ou sem
  validação não conta.
- Registrar tokens e retrabalho no commit quando disponível.

## Permissões e isolamento

- Política única do Claude Code; negado por padrão; falha fechada. Codex herda a mesma política quando entrar.
- Permissão por forma de uso, nunca por comando solto.
- Caixa: leitura e escrita no próprio repo; fora dele, só leitura das pastas XDG da pessoa; código do workspace read-only.
- Sessão principal em `acceptEdits`; `auto` só dentro da caixa; sem caixa, não.
- `bypassPermissions` só por escolha da pessoa; `deny` vale em todo modo.
- Coordenação entre sessões pelos arquivos: reserva no `BACKLOG.md` (`redemoinho backlog take`) e a
  sessão de cada uma; a mensagem direta entre sessões, quando a ferramenta tem, é complemento.
- A categoria administrativa é negada por padrão; a lista concreta é dado do freio, não regra.
  Detalhe em `rules/permissions.md`.
- Toda ação deixa rastro; lacuna de freio em código vai para `Segurança`.

## Commits

- Última linha da mensagem: `AI Generated`.
- Scan de segredos antes de todo commit; achado diz onde, nunca o valor.

## Segredos

- Segredo em claro fora da pasta de trabalho: cifrado no repo ou em config do usuário.
- Nunca no chat, em argv, em variável de ambiente ou em arquivo claro.
- Chave nunca nas settings geradas; a settings só aponta para o cofre.

## Objetos 3D

- Objeto 3D a pedido da pessoa: modelo em build123d (medidas em mm num bloco no topo, Z para cima), uma
  peça por objeto com nome, cor, material e grupo (obrigatórios; o grupo é a pasta da lista, "Junções" para fita, pino e parafuso; descrição curta opcional, a pessoa vê na lista do
  visualizador), exportado em GLB pelo ajudante de exportação do repo; a pessoa vê com
  `redemoinho 3d <arquivo.glb>`.
- Todo objeto tem um spec em JSON (medidas da pessoa, folgas, o que pode se penetrar) e o modelo roda em
  cima dele: sem spec que passa não há GLB. Peças não se sobrepõem nem dividem plano (z-fighting é
  colocação errada, o conserto é geometria; encosto sem folga é declarado no spec). Tinta e afins são
  acabamento por face, não peça solta. A sessão nunca abre o visualizador nem o navegador por conta
  própria. Medida que não veio da pessoa vai marcada como estimada no spec.
- Projeto pessoal em `instance/models/<projeto>/`. Detalhe em `rules/modelo-3d.md`.

## Operação

- Ver se a pasta existe antes de criar.
- Conferir espaço antes de download; dado pesado no disco de dados.
- Serviço de usuário; job longo com `systemd-run --user -p MemoryMax=...`.
- Infra versionada por stack; `.env` em `~/.config`; imagem com tag exata de versão.
- Sem chave SSH de agente nem credencial remota no modo normal; GitHub é `gh` por HTTPS com o login da
  pessoa; deploy é manual. O acesso emergencial é separado e explicitamente ativado. Detalhe em
  `rules/sessoes.md`.
