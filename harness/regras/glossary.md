# Glossário e racional

Termos usados no `HARNESS.md` e o motivo das regras. Consulte o verbete quando o termo ou o motivo
não estiver claro; não leia a pasta.

> Este é o glossário canônico do ambiente. É lido só quando a tarefa pede e não se sobrepõe ao
> `HARNESS.md` em segurança, isolamento e no que ele já declara.

## Racional

- Contextos separados por repositório, sessão e ferramenta: fronteira clara reduz custo (menos token e
  retrabalho), mantém regra e permissão no lugar certo e preserva o foco.
- O freio é código porque a LLM pode ignorar texto, intencional ou não; a garantia vem do mecanismo
  determinístico, não da recomendação.
- O `HARNESS.md` é enxuto porque entra em toda sessão e custa token; o detalhe fica em `regras/` e só
  é lido quando o gatilho pede.
- O desenvolvedor está abaixo do ambiente de trabalho: o ambiente é a base estável que a pessoa usa;
  quem não pede para alterá-lo o respeita. A autonomia é com risco assumido: ler o código é a
  contrapartida; quem não lê assume o risco de propósito.
- A LLM muda coisas rápido; sem limite, uma mudança local se espalha. Choke point (dono único por
  efeito) mantém o efeito no lugar, e o `ARCH.md` dá o mapa das camadas para revisar.
- Falha é aceita: o ambiente não tira a liberdade da pessoa para evitar erro; o erro se corrige com
  rastro, revisão e uma regra melhor.
- Dois vocabulários, um ambiente: o harness de inferência é texto e pode ser ignorado; o harness
  determinístico é código e força. Tratar recomendação como garantia é o erro que o glossário separa.
- SAST/DAST/SCA não bastam para código gerado por IA quando ninguém lê o PR: a ferramenta acha padrão
  conhecido, não confirma o que a mudança faz. No lugar, o ambiente exige harness determinístico,
  choke points e revisão.

## Termos

- **Ambiente de trabalho** — o conjunto que a pessoa usa: repositórios, pastas livres, a home, o
  workspace, o `HARNESS.md` e as features de segurança.
- **Workspace** — a instância do `ai-workspace` que organiza o ambiente: repositórios, sessões e o
  código instalado.
- **Repositório** — pasta de código versionada, aberta numa janela e numa sessão.
- **Grupo** — os repos listados na mesma entrada de `groups` no `config.yaml`; repos do mesmo grupo se
  leem (só leitura), e grupo é a única relação entre repos. A relação é declarada, nunca inferida.
  **Repositório irmão** é o mesmo vínculo visto de um repo: o outro membro do grupo. Irmão não é
  permissão de escrita; cada sessão edita o próprio repo e pede a edição ao irmão.
- **Pasta livre** — pasta que não é repositório; entra na navegação, mas não vira repo.
- **Pasta de Trabalho** — a pasta principal da pessoa.
- **Sessão** — instância de agente com papel e raiz, relativa a um repositório ou à home.
- **Home** — a sessão principal, cliente do workspace.
- **Caixa** — área em que a sessão pode agir, imposta pelo SO. Hoje não há caixa: a política de
  capacidades foi removida e o agente roda com a conta da pessoa.
- **Comando administrativo** — o que muda a máquina fora da caixa da sessão: sistema, pacotes,
  serviços, usuários, montagens, kernel, rede e afins. A decisão é da pessoa; a sessão pede fora do
  painel do agente, mostra o comando inteiro e espera a autorização antes de qualquer execução, e
  nunca executa por conta própria nem por caminho indireto. Detalhe em `permissions.md`.
- **Harness (de inferência)** — a camada de texto que orienta o agente; não é garantia. A LLM pode
  ignorar, intencional ou não.
- **Harness determinístico** — o freio em código: hook, allowlist, `forcado.yaml`, sandbox
  (e usuário de SO quando houver). Faz a regra valer; o adversário é a própria LLM.
- **Freio** — o harness determinístico; o mecanismo em código que faz a regra valer.
- **Choke point** — o dono único por efeito: o único ponto que desenha, chama `tmux`, escreve arquivo
  ou formata caminho; o resto pede a ele. Limita o espalhamento da mudança. Detalhe em
  `choke-point.md`.
- **Harness adicional** — o harness próprio do repo (por convenção, `harness/`), inclusive o harness
  pessoal de repo. É permitido; vale como regra daquele repo, lido só sob demanda, sem se sobrepor ao
  `HARNESS.md` em segurança, isolamento e no que ele já declara.
- **Allowlist** — a lista de exceções fixada por teste (`EXPECTED_ALLOWED` em
  `tests/test_architecture.py`); só encolhe.
- **Rastro** — o registro do que foi feito.
- **Conferência** — conversa entre o repo da janela e os repos do grupo, cada um respondendo pelo próprio
  repo.
- **Fatia** — uma entrega de backlog.
- **Refinada** — item com escopo, caminhos, aceite e validação fechados.
- **Fio da meada** — o que já foi decidido e o que falta, guardados no item.
- **Dono único** — quem pode produzir um efeito no código; o resto pede a ele.
- **Backlog** — o arquivo de tarefas abertas de cada repo.
- **Entry point** — arquivo que existe por causa de uma ferramenta (`CLAUDE.md`, configuração do
  OpenCode) e só aponta para o `HARNESS.md`; não carrega regra.
- **Harness da home** — o harness específico da home; nesta fase só aponta ou detalha, nunca se
  sobrepõe ao `HARNESS.md`.
- **Política** — a política central de capacidades: um motor, dois adaptadores (Claude e OpenCode);
  negado por padrão; permissão por forma de uso; a mesma decisão nos dois.
- **Forma de uso** — a capacidade (ler repo, editar repo, ler/escrever git, rodar teste, rodar build,
  rede, instalar, administrar, configuração, `/tmp`), nunca o comando solto. Cada forma tem a própria
  allowlist; `git` ou `python` soltos não são permissão.
- **Adversário** — a própria LLM, intencional ou não. É contra ela que o freio determinístico vale; o
  harness é texto e não a contém.
- **Contexto** — o que a sessão sabe e carrega: regras, arquivos lidos, histórico. Separar contextos
  por repo e por sessão evita confusão, custo e perda de segurança.
- **Participante** — cada repo/sessão que responde numa conferência.
- **Ganho de integração** — quando ler o código instalado ou usar um recurso do ambiente compensa
  para a tarefa; não é leitura padrão.
