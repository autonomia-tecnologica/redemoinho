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

- **Arquiteto**: a pessoa dona do ambiente. Decide segurança e arquitetura, sempre, e diz em cada
  assunto quanto de abstração aceita deixar para a IA; a IA responde pelo código e propõe, e ela
  decide se usa (`MANIFESTO.md`, itens 4 e 5).
- **Ambiente de trabalho**: o conjunto que a pessoa usa: repositórios, pastas livres, o workspace, o
  `HARNESS.md` e as features de segurança.
- **Workspace**: a instância do ambiente (a CLI `redemoinho`) que organiza o ambiente: repositórios, sessões e o
  código instalado.
- **Repositório**: pasta de código versionada, aberta numa janela e numa sessão.
- **Pasta livre**: pasta que não é repositório; entra na navegação, mas não vira repo.
- **Pasta de Trabalho**: a pasta principal da pessoa.
- **Sessão**: instância de agente com papel e raiz, relativa a um repositório.
- **Caixa**: área em que a sessão pode agir, imposta pelo SO. Hoje não há caixa: a política de
  capacidades foi removida e o agente roda com a conta da pessoa.
- **Comando administrativo**: o que muda a máquina fora da caixa da sessão: sistema, pacotes,
  serviços, usuários, montagens, kernel, rede e afins. A decisão é da pessoa; a sessão pede fora do
  painel do agente, mostra o comando inteiro e espera a autorização antes de qualquer execução, e
  nunca executa por conta própria nem por caminho indireto. Detalhe em `permissions.md`.
- **Harness (de inferência)**: a camada de texto que orienta o agente; não é garantia. A LLM pode
  ignorar, intencional ou não.
- **Harness determinístico**: o freio em código: hook, allowlist, `enforced.yaml`, sandbox
  (e usuário de SO quando houver). Faz a regra valer; o adversário é a própria LLM.
- **Freio**: o harness determinístico; o mecanismo em código que faz a regra valer.
- **Choke point**: o dono único por efeito: o único ponto que desenha, chama `tmux`, escreve arquivo
  ou formata caminho; o resto pede a ele. Limita o espalhamento da mudança. Detalhe em
  `choke-point.md`.
- **Allowlist**: a lista de exceções fixada por teste (as allowlists de
  `tests/arch_rules.py` e `tests/layer_shape.py`); só encolhe.
- **Rastro**: o registro do que foi feito.
- **Fatia**: uma entrega de backlog.
- **Refinada**: item com escopo, caminhos, aceite e validação fechados.
- **Fio da meada**: o que já foi decidido e o que falta, guardados no item.
- **Dono único**: quem pode produzir um efeito no código; o resto pede a ele.
- **Backlog**: o arquivo de tarefas abertas de cada repo; muda só por `redemoinho backlog add|set|take|release|done`.
- **Espaço**: um repo próprio na tela `redemoinho backlog` (o núcleo ou `instance/repos/<nome>/`), com
  backlog e sessões dele.
- **Reserva**: o campo `Sessão:` de um item: a sessão que está com ele; outra não o pega.
- **Descartar sessão**: a pessoa apaga uma pendência que não faz mais sentido; log e decisões ficam.
- **Entry point**: arquivo que existe por causa de uma ferramenta (`CLAUDE.md`, configuração do
  OpenCode) e só aponta para o `HARNESS.md`; não carrega regra.
- **Política**: a política central de capacidades: um motor, dois adaptadores (Claude e OpenCode);
  negado por padrão; permissão por forma de uso; a mesma decisão nos dois.
- **Forma de uso**: a capacidade (ler repo, editar repo, ler/escrever git, rodar teste, rodar build,
  rede, instalar, administrar, configuração, `/tmp`), nunca o comando solto. Cada forma tem a própria
  allowlist; `git` ou `python` soltos não são permissão.
- **Adversário**: a própria LLM, intencional ou não. É contra ela que o freio determinístico vale; o
  harness é texto e não a contém.
- **Contexto**: o que a sessão sabe e carrega: regras, arquivos lidos, histórico. Separar contextos
  por repo e por sessão evita confusão, custo e perda de segurança.
- **Participante**: cada repo/sessão que responde numa conferência.
- **Ganho de integração**: quando ler o código instalado ou usar um recurso do ambiente compensa
  para a tarefa; não é leitura padrão.
