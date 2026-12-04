# Autonomia

Detalhe do que o `HARNESS.md` resume na seção **Filosofia**.

## Motivo

- Segurança vem antes da autonomia, porque autonomia sem segurança é só exposição. Autonomia é a
  pessoa entender o risco, escolher o que delegar (inclusive à IA) e conseguir retroceder: ela usa o
  que entende e controla, sem depender de código que só a IA sabe manter. A ordem de prioridade do
  trabalho são os quatro pilares (`backlog.md`); o porquê está no `MANIFESTO.md`.
- Menos código próprio é menos manutenção, menos superfície e mais tempo para o que a pessoa quer
  desenvolver.

## Componente maduro antes

- Antes de escrever código, procurar o componente maduro que já resolve: biblioteca, plugin, tema ou
  comando do sistema.
- Preferir o declarativo ao código: tema, ícone, markdown e config resolvem o caso comum.
- Componente entra pinado, com licença e procedência; maduro não dispensa a conferência.

## Código é bem-vindo

- Código é bem-vindo quando o componente não cobre, quando adaptar custa mais que escrever, ou quando
  a dependência custa autonomia. O motivo fica dito no item, no commit ou no código.
- Código novo nasce pequeno, no dono do efeito, com teste e validação como qualquer fatia.
- Não reescrever a roda por hábito: reescrever vale quando a roda de fora custa autonomia.

## Linha de responsabilidade

Leitura operacional dos itens 4 e 5 do `MANIFESTO.md`.

- A pessoa decide segurança e arquitetura, sempre, e diz quanto de abstração aceita deixar para a IA.
- A IA responde pelo código: implementa, testa, pesquisa bibliotecas e alternativas e propõe; a
  pessoa decide se usa.
- Código externo é bem-vindo em qualquer linguagem e contexto, mas só entra com a aprovação da pessoa.
  A sessão propõe a dependência (o que é, para que serve, licença, procedência e a alternativa sem
  ela) como decisão na pendência e não a instala antes da resposta.
- Toda dependência aprovada fica declarada em `deps/` com a finalidade ao lado (uma linha de
  comentário por pacote ou por grupo); dependência sem finalidade escrita é dívida.
