# Filosofia do ambiente de trabalho

> Texto de referência, escrito primariamente para ser lido por LLMs (agentes e subagentes), e legível por humanos. Cada tópico é uma regra ou premissa; em conflito, vale a precedência do tópico 15.

## Premissas

A ordem é a da pessoa; em conflito, vale a de cima. O detalhe de cada premissa está no tópico indicado.

1. **Segurança** — o padrão é o fechado; menos seguro é escolha informada, com o preço dito antes. Detalhe no tópico 4.
2. **Autonomia** — componente maduro antes de código próprio; declarativo antes de módulo; código bem-vindo quando necessário, com motivo. Detalhe no tópico 5.
3. **Identidade visual** — `brand/` é a fonte única; a tela principal é mínima; escuro é o padrão e monoespaçado é a voz. Detalhe no tópico 6.
4. **Automação** — o mesmo comando, rodado por pessoa ou CI, dá o mesmo resultado; Arch Linux base é o alvo e as dependências de sistema são declaradas. Detalhe no tópico 7.

## 1. O que é o ambiente

- Terminal e navegador são a casca: é por eles que se lê, escreve e age.
- Programas gráficos entram para ver: PDF, imagem, o que pede olho.
- O centro é o que a pessoa lê, escreve e entende; o resto é janela.
- Mora sob o guarda-chuva organizacao-anterior; este repo estrutura a parte do ambiente.

## 2. O que une o ambiente

- **checkout**: `~/Repos/redemoinho` é a pasta primária: código, regras, serviços e dotfiles num repo só.
- **dados da pessoa**: `~/Biblioteca` (base de conhecimento), `~/Apps` (APKs instaláveis) e `~/Scripts`
  (scripts e pastas soltas) moram fora do checkout.
- **ai-workspace**: onde se prepara a sessão: harness, config, hooks e a linha de comando do agente.
- Os três seguem este texto; cada um cita, nenhum repete.
- São dois planos: o de **uso** (o checkout e os dados que ele opera) e o de **construção**
  (ai-workspace, onde a LLM escreve código). A pasta primária é a ponte entre os dois.

## 3. Um dono por efeito

- Não há core nem webapp: o ambiente é o checkout, os dados e o harness; `atchi` é uma ferramenta de
  linha de comando, não um core.
- Cada efeito tem um dono único: a marca em `brand/`, os stacks em `services/`, as units em `hosts/`,
  o harness em `tools/ai-workspace/`.
- Interface não guarda uma segunda verdade: quem apresenta um dado lê do dono.
- Uma ação existe uma vez, no dono do efeito; cada interface só a apresenta.
- O ai-workspace prepara a sessão e lê o `a lista de pendencias`; não executa o agente nem guarda estado de sessão.
- O site compartilha identidade e filosofia, mas não é o ambiente.

## 4. Segurança

**Regra.** O padrão é o fechado; menos seguro é escolha informada, com o preço dito antes, e quem escolhe é a pessoa.

**Motivo.** Segurança é o viés principal do ambiente: sem ela, autonomia e automação viram risco. O checkout e o ai-workspace se propõem a ser o controlador da segurança do ambiente de trabalho — com ou sem IA, por tipo de arquivo, por comando do sistema operacional ou com o harness como ponte.

- Segurança é premissa, não opcional.
- Menor privilégio para pessoa, programa e agente; rastro de toda ação; segredo nunca em claro.
- Comando administrativo (root, instalação, alteração de sistema) nunca é executado por LLM por conta própria: o agente pede fora do painel dele, mostra o comando inteiro e espera a autorização explícita da pessoa. A pessoa autoriza e roda na máquina dela, de modo que saiba o que está autorizando; a sessão nunca executa, nem por caminho indireto.
- O que não se mede se declara, em vez de virar promessa.
- **Negado por padrão.** O ambiente declara os repositórios e as pastas de dados livres; o resto é fechado. Não existe permissão implícita.
- **Uma regra, os dois harnesses.** Claude e OpenCode usam a mesma política central e a mesma decisão. Só entra configuração que dê para centralizar; o que não centraliza não entra.
- **Regra explícita e autoral.** As regras de segurança ficam sempre explícitas no ambiente porque o autor é pessoa de segurança. Regras de outras disciplinas (design system, frontend, o que o autor não domina) só entram quando alguém as contribui e o autor as julga boas; o autor põe o que sente que pode contribuir.
- **Forma de uso, não comando.** A permissão é por capacidade — ler repo, editar repo, ler/escrever git, rodar teste, rede, instalar, administrar, `/tmp`, configuração — e os comandos ficam dentro dela. `git` e `python` soltos não são permissão.
- **Cada sessão na sua caixa.** A LLM roda com usuário próprio, separado da pessoa, quando a plataforma permitir; onde não permitir (Windows, ambiente corporativo), a caixa é a política do harness, declarada como atrito. A allowlist vale por pasta: sessão aberta num repo só altera aquele repo; a home pode alterar as outras; `/tmp` é a única área global liberada. Auto mode é permitido, mas dentro da caixa; configuração da máquina é da home, não da sessão de repo.
- **Conversa sim, execução não.** Sessões podem conversar; pedido de execução vindo de outra sessão não roda sem aprovação clara da pessoa, nos dois sentidos (home→repo e repo→home).
- **Rastro e degraus.** Toda ação deixa rastro; a modelagem de ameaças é contínua e pode ter ponta solta. Tarefa de segurança é implementada em ordem gradual, fechada aos poucos, para que o risco da própria mudança de segurança fique contido: cada degrau é reversível, testado e mantém a autonomia do agente.

## 5. Autonomia

**Regra.** Componente maduro antes de código próprio; declarativo antes de módulo; código bem-vindo quando necessário, com motivo. O alvo de sistema é Arch Linux base, com as dependências de sistema declaradas; derivados são compatibilidade, não dependência.

**Motivo.** A pessoa desenvolve o que quer, não o que já existe pronto. Menos código próprio é menos manutenção, menos superfície e mais tempo para o produto.

- **A autonomia é da pessoa.** Ela escolhe o que fica na tela, o que vira componente e o que sai. A sessão não troca componente maduro por código próprio sem motivo dito.
- Dependência nova entra pinada, com licença e procedência, e declara o que substitui de código nosso.
- O detalhe operacional fica em `harness/regras/autonomia.md` (componente maduro, declarativo e código) e `harness/regras/ambiente.md` (Arch base e dependências de sistema).

## 6. Identidade visual

**Regra.** `brand/` é a fonte única; a tela principal é mínima; escuro é o padrão e monoespaçado é a voz.

**Motivo.** Uma marca só permanece uma se ninguém redesenha valor, e a tela principal mínima deixa o foco no que a pessoa lê, escreve e entende.

- O resto do ambiente consome `brand/` por tema ou artefato; não redesenha valor nem inventa hex, tamanho ou fonte.
- A tela principal mostra o essencial; o resto vive em plugin, menu, comando ou app drawer. O mínimo é escolha da pessoa.
- Escuro é o padrão, monoespaçado é a voz; Sway + Arch é o alvo da interface.
- O detalhe operacional fica em `brand/RULES.md` (R6 e R16) e `harness/regras/operacao.md` (tela principal).

## 7. Automação

**Regra.** O mesmo comando, rodado por pessoa ou CI, dá o mesmo resultado — execução determinística. O alvo é Arch Linux base, com as dependências de sistema declaradas.

**Motivo.** O que roda todo dia precisa ser reprodutível: a pessoa confia no resultado sem reler cada passo, e a LLM escolhe o passo e interpreta o erro em vez de inventar valor.

- CI e `Makefile` são o lugar da prova; teste nasce com o código e roda headless.
- O pacote de sistema entra declarado (pacotes Arch), não como dependência implícita da máquina.
- O detalhe operacional fica em `harness/HARNESS.md` (Código e Ambiente) e `docs/premises.md` (Automação).

## 8. Dados da pessoa

- Os dados são da pessoa e moram numa pasta que ela escolhe.
- A cópia dessa pasta basta para tudo voltar.
- Repositório é produto: não carrega dado pessoal nem nomeia a instância de ninguém.

## 9. Determinístico e LLM

- **LLM na construção, determinístico na execução.**
- A LLM ajuda a escrever código, vocabulário e scripts; o que roda todo dia é código que faz sempre a mesma coisa.
- Modelo na execução é sempre opcional: sem ele o determinístico funciona inteiro; com ele, propõe e o motor executa; escrita pede confirmação.
- Modelo remoto (o Jev) é aceito nesses termos: opcional e desligável.

## 10. Este texto

- O público principal é a LLM: o texto é direto, em tópicos, e pode ser gerado ou revisado por LLM.
- Humanos podem ler, mas não são a medida de forma nem de estilo aqui.
- Quem gera ou altera este texto preserva as decisões do autor; na dúvida, pergunta.

## 11. A pessoa é arquiteta

- A pessoa é arquiteta: as grandes decisões são dela — desenho, harness, segurança, superfície, o que é irreversível ou externo.
- Decisão de implementação é da IA: ela refina qualquer demanda e decide sem pedir autorização; registra o que assumiu e a pessoa veta por exceção.
- Na decisão grande, a máquina propõe, mostra o custo e espera.
- Agente não aprova a si mesmo; sem ninguém para responder, nada grande se assume.
- Na dúvida se é grande, pergunta; se é implementação, decide.

## 12. Superfície mínima

- A superfície (rede, processo, porta, dependência, tela) é a mínima possível.
- A tela principal é mínima: o que não é do uso diário vive em plugin, menu, comando ou app drawer. Cada coisa nova pergunta se precisa estar nela.
- Superfície aceita conta como o mínimo possível: aceitar é decisão consciente, e dita.
- O que não foi aceito explicitamente não entra.
- Diminuir a superfície de ataque é contínuo: o que deixou de ser necessário sai. Isso inclui a limpeza, manual e automática, do que sobra do trabalho (worktrees, branches, processos, arquivos temporários, acessos e credenciais não usados).
- A limpeza respeita as regras do ambiente: antes de remover, olha o alvo; nada com trabalho não integrado ou não guardado é apagado sem a pessoa decidir.

## 13. Pouco e robusto

- Dependência é decisão com um porquê: pinada e verificável.
- Robustez e simplicidade antes da novidade; nada experimental.
- Reescrever a roda vale quando a roda de fora custa autonomia.

## 14. Para quem

- Para o autor primeiro: pensado para o uso dele, honesto sobre o que serve. Quem usa o ambiente é "a pessoa"; o autor é quem o criou.
- Aberto a quem não programa depois.
- pt-BR primeiro.

## 15. Precedência

- Na sessão, o `HARNESS.md` manda em segurança, isolamento e operação; este texto é a referência que ele cita, não um segundo harness.
- Entre documentos de projeto: Filosofia (este texto) > documento fundador do ambiente > `CLAUDE.md`.
- Em conflito, vale o de cima; o de baixo se corrige.

## 16. Como cada repo cita este texto

- O manifesto da organizacao-anterior mora no site (`site/i18n/pt_BR.json`, chave `pages.manifesto.points`), que é a fonte primária dele; este texto o cita e não o repete.
- Cada repo cita este texto numa linha (README ou documento fundador) e não o repete.
- Regra que nasce num repo e vale para os outros sobe para cá.
- Repo que precisa contrariar uma regra daqui diz a contradição e o porquê; nunca em silêncio.
