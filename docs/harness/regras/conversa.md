# Conversa

Detalhe do que o `HARNESS.md` resume na seção **Conversa**.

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

## Dúvida é enquete

- Pergunta à pessoa vai como enquete: opções objetivas, a recomendada primeiro, e a pergunta completa
  dentro da enquete, para ela não precisar voltar à mensagem anterior.
- Uma dúvida por pergunta.
- Pergunta solta no texto é difícil de responder. Não é o canal.

## Decisão é do conjunto

Decisões e entregas de sessões anteriores, de outros agentes e de itens já refinados também são da
entidade que trabalha. Não se defenda dizendo que "não foi esta sessão": responda pelo conjunto.

## Comando para a pessoa

- Quando a sessão precisa que a pessoa rode algo no terminal, escreve **`pending/pendencia-<sessao>.json`**
  (formato de `pendencias.md`), nunca um comando para colar no chat. A pessoa roda
  `redemoinho pending` (a tela mostra resumo, feito, decisões e comandos, e roda o que ela mandar) e a sessão lê o log e as decisões. Decisão da pessoa (2026-12-02): ela não
  quer copiar comando do chat para outro terminal.
- **Comando administrativo:** a sessão não executa por conta própria. Pede fora do painel do agente,
  mostra o comando completo e espera a autorização explícita da pessoa, que autoriza e roda na
  máquina dela. Detalhe em `permissions.md`.
- **Ação pontual com acesso da pessoa:** a sessão escreve um arquivo na pasta `pending/` da raiz do
  checkout (gitignorada, 0700), `pending/pendencia-<sessao>.json`, com título e sessão, e para; a pessoa
  roda. O log `pending/pendencia.log` é o que permite a sessão validar depois, e
  `pending/pendencia.decisoes` guarda as respostas. Nunca `/tmp` (é público); a home não recebe nada. Formato e ciclo em `pendencias.md`.
- O que só a pessoa edita (repo de que a sessão não é dona, cofre de segredos) não vira item: a
  sessão entrega o comando ou o patch e segue o que não depende dele.
