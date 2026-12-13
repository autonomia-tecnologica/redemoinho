# Formato de `docs/architecture.md`

`docs/architecture.md` é uma projeção de arquitetura do Redemoinho: pastas, direção das dependências e dono de cada
efeito. As decisões canônicas moram em `docs/decisions/data/*.jsonl`; este arquivo registra a estrutura esperada desta projeção.

## Arquivo

- `docs/architecture.md` versionado em `docs/`; decisões e regras duras continuam no JSONL.
- Escrito na língua do repo.
- A projeção declara a língua do código: inglês por padrão; outra língua só como exceção declarada,
  com o motivo.
- Onde código e documentação discordarem sobre uma decisão registrada, o JSONL diz o que vale; atualize
  a implementação e a documentação derivada. Divergência técnica ainda não decidida vira pergunta no
  registro JSONL, não uma regra criada pela projeção.
- Enxuto: pastas, direção, donos, dívidas. Não é documento de produto nem histórico.

## Seções mínimas

Os títulos são exatos e nesta ordem:

- `## Pastas`
- `## Direção de dependência`
- `## Dono único por efeito`
- `## Eventos`
- `## Ciclo de vida do agente`
- `## Adaptadores de agente`
- `## Integração externa`
- `## Config e estado`
- `## Idioma e contratos`
- `## Dívidas conhecidas`
- `## Manutenção`

Seções que o projeto não tem (por exemplo, `## Adaptadores de agente` num repo sem agentes) entram com
uma linha dizendo que não se aplicam, para o teste ver o título.

Os títulos novos são mínimos:

- `## Eventos`: evento → emissor → transporte → consumidor → dono; sinal só acorda, estado vem por
  releitura. Sem barramento nem processo residente, a seção diz isso e lista as leituras sob demanda.
- `## Ciclo de vida do agente`: quem executa o processo, quem prepara os arquivos, o que o workspace
  entrega e o que fica com a ferramenta externa (id, retomada, fim).
- `## Adaptadores de agente`: toda diferença de agente passa pelo adaptador; contrato e proibições.
- `## Integração externa`: a fronteira com o serviço externo, o único ponto de chamada e a proibição de
  socket, servidor ou API própria.
- `## Config e estado`: arquivo → dono do formato → escritores.

## Pastas

Uma tabela com uma linha por pasta e as colunas:

| nome | pasta/arquivos | responsabilidade | proibido |
|---|---|---|---|

- Toda pasta e todo módulo de código aparecem em uma pasta.
- "Responsabilidade" diz o que a pasta pode produzir; "proibido" diz o que ela não pode.
- Neste repo não há nível de desenho de tela: a interface é externa. Quem precisa de interface pede à
  ferramenta de sessão, não pinta nada.

## Direção de dependência

- A direção permitida, de cima para baixo, e a proibida, de baixo para cima.
- Deixe explícito que uma pasta só usa outra quando isso está declarado.
- Ciclo entre pastas diferentes é proibido. Ciclo dentro da mesma pasta só com import local e o
  motivo declarado.
- `redemoinho_cli/` não importa `tests/` nem a pasta do harness.

## Dono único por efeito

Todo efeito tem um dono no código; o resto pede a ele. A pergunta é "quem pode produzir este efeito?",
não "este código é igual?". Liste pelo menos:

- texto ao usuário;
- chamada a serviço externo (o adaptador é o único ponto);
- escrita de arquivo;
- formatação de caminho;
- persistência;
- i18n.

Para cada efeito: dono e como se pede a ele. Antes de criar um segundo lugar que produz o efeito, altere
o dono; cópia só como exceção declarada no próprio arquivo, com o motivo.

## Idioma e contratos

- A língua do código e a língua dos textos ao usuário.
- Texto ao usuário passa por i18n; não nasce no código.
- Contratos externos (chaves de config, rótulos de formato) ficam como strings e são nomeados aqui
  quando fogem da regra.
- Nome antigo só aparece como constante `LEGACY_*`, para leitura e migração.

## Dívidas conhecidas

Uma tabela com dívida, motivo e direção da correção:

| dívida | motivo | direção da correção |
|---|---|---|

- Dívida sem motivo e sem direção não é dívida: é código a corrigir.
- Cada linha aponta o freio que ainda falta ou a allowlist que ela ocupa.
- A lista só encolhe; exceção nova exige linha nova e justificativa.

## Manutenção

- Mudou pasta, dono ou dívida, `docs/architecture.md` muda no mesmo commit do código.
- A migração que fecha uma dívida tira a linha daqui e a linha da allowlist do teste no mesmo commit.
- Freio em teste quando der: `docs/architecture.md` ausente, uma seção mínima faltando ou um módulo não citado
  devem reprovar. Sem freio possível, a lacuna fica declarada aqui.
