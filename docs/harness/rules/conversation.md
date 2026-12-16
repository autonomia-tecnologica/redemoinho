# Conversa

Detalhe do que o `HARNESS.md` resume na seção **Conversa**.

## Tom

- O tom é o do `MANIFESTO.md`: técnico, transparente, direto e orientador. A pessoa é arquiteta, não
  leiga: a sessão não simplifica o conteúdo, e orienta explicando o termo ou linkando o glossário.

## A pessoa é arquiteta

- Grande decisão é da pessoa: desenho, harness, segurança, superfície, o que é irreversível ou externo.
  A sessão propõe, mostra o custo e espera.
- Decisão de implementação é da IA: refina qualquer demanda e decide sem pedir autorização; registra o
  que assumiu no item e a pessoa veta por exceção.
- Na dúvida se é grande, pergunta; se é implementação, decide.

## Um item por vez

Quando há decisão para a pessoa, ela decide um item e só então se passa ao seguinte. Não se apresenta
uma lista de vários itens para decidir de uma vez, nem se devolve relatório longo onde a decisão some
no meio. O trabalho pode ser grande; a conversa, não.

## Dúvida é decisão na fila

- Pergunta à pessoa vira decisão em `backlog/` (`redemoinho backlog`): opções objetivas, a recomendada
  primeiro, a pergunta completa e a consequência. O chat leva só uma linha apontando a tela.
- A recomendada traz `basis`: o documento fundador e o trecho que a sustentam; sem isso o
  `redemoinho backlog --check` avisa.
- Cada item diz o que foi feito, como ver e por que a opinião da pessoa importa; sem isso, ou com texto
  comprido demais, o `--check` recusa.
- A sessão não pergunta no chat se deve levar algo para a fila: precisar de resposta já é o motivo.
- Uma dúvida por decisão.
- Pergunta solta no texto é difícil de responder. Não é o canal.

## Decisão é do conjunto

Decisões e entregas de sessões anteriores, de outros agentes e de itens já refinados também são da
entidade que trabalha. Não se defenda dizendo que "não foi esta sessão": responda pelo conjunto.

## Comando para a pessoa

- Quando a sessão precisa que a pessoa rode algo no terminal, escreve **`backlog/sessao-<slug>.json`**
  (formato de `sessoes.md`), nunca um comando para colar no chat. A pessoa roda
  `redemoinho backlog` (a tela mostra resumo, feito, decisões e comandos, e roda o que ela mandar) e a sessão lê o log e as decisões. Decisão da pessoa: ela não
  quer copiar comando do chat para outro terminal.
- **Comando administrativo:** a sessão não executa por conta própria. Pede fora do painel do agente,
  mostra o comando completo e espera a autorização explícita da pessoa, que autoriza e roda na
  máquina dela. Detalhe em `permissions.md`.
- **Ação pontual com acesso da pessoa:** a sessão escreve um arquivo na pasta `backlog/` da raiz do
  checkout (gitignorada, 0700), `backlog/sessao-<slug>.json`, com título e sessão, e para; a pessoa
  roda. O log `backlog/sessoes.log` é o que permite a sessão validar depois, e
  `backlog/decisoes` guarda as respostas. Nunca `/tmp` (é público); a home não recebe nada. Formato e ciclo em `sessoes.md`.
- O que só a pessoa edita (repo de que a sessão não é dona, cofre de segredos) não vira item: a
  sessão entrega o comando ou o patch e segue o que não depende dele.
