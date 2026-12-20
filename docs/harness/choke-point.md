# Dono único por efeito (choke point)

Regra operacional derivada das decisões do projeto. `decisions/data/*.jsonl` é a fonte canônica;
o harness instalado guarda só a política (`enforced.yaml` e `source.json`), sem texto de regras.

## Regra

- Todo efeito (texto ao usuário, chamada a serviço externo, escrita de arquivo, formatação de caminho)
  tem um dono no código; o resto pede a ele. A pergunta não é "este código é igual?", é "quem pode
  produzir este efeito?".
- Antes de implementar, rode o grep do efeito e diga qual é o dono. Se já existe, altere o dono, não crie
  um segundo. O grep vai colado na entrega e no retrabalho.
- Se importar o dono custa caro, o dono está no lugar errado: conserte o dono, não copie. Cópia só vale
  como exceção declarada no próprio arquivo, com o motivo.
- Quem prepara não executa: o adaptador devolve a linha de comando e o ambiente; quem sobe o agente é a
  ferramenta de sessão externa.

## Efeitos da IA sobre a pessoa

O choke point vale também para a IA. O que ela produz sobre a pessoa é efeito, e tem dono:

| efeito da IA | dono | como pedir |
|---|---|---|
| pergunta ou decisão para a pessoa | a Fila (`redemoinho backlog`) | decisão na fila, uma linha no chat apontando a tela |
| ação com a credencial da pessoa | a ferramenta do projeto, que registra cada ação (`sec-200`) | o comando do redemoinho liberado para a ação |
| pedido sem caminho pelo redemoinho | a triagem (`har-209`, `redemoinho triagem`) | `redemoinho triagem "<pedido>"` |
| autonomia dada à IA na ação | declarada no comando e mostrada pela triagem | campo `autonomy` em `commands.json` |

A IA conversa com a pessoa passando por esses donos, não por conta própria. O texto do chat não se
confere por grep, então o freio fica nas bordas que se conferem: a ferramenta que registra, o hook
que dispara a triagem quando um freio bloqueia, e o `backlog check` que recusa decisão solta.

## Por que não é DRY

DRY fala de forma do código ("não copie linhas"). A LLM sempre consegue argumentar que o caso dela é
"parecido, não igual": é uma regra não falsificável. "Quem pode produzir este efeito?" se confere por
grep e vira freio em código.

## Efeitos da CLI `redemoinho` (`tools/desktop/redemoinho-cli/`)

| efeito | dono | como pedir |
|---|---|---|
| texto ao usuário | `redemoinho_cli/base/i18n.py` + `i18n/pt-BR.json` | `t("chave", ...)` |
| caminho de config, estado e cópia instalada | `redemoinho_cli/base/paths.py` | `paths.config_path()`, `paths.state_dir()`, `paths.install_dir()` |
| escrita do `config.yaml` | `redemoinho_cli/core/config/store.py` | `store.write_config_text` (com backup) |
| settings geradas | `redemoinho_cli/core/config/settings.py` + `core/agents/*` | o adaptador chama `prepare`; o núcleo grava |
| linha do agente | `redemoinho_cli/core/agents/` | `agents.adapter_for(perfil).launch()`; imprime, não executa |
| tema do desktop | `theme/redemoinho_theme/` | `redemoinho theme` |
| manifesto e backup | `redemoinho_cli/features/harness/manifest.py` | `redemoinho harness install` e `harness remove` pedem a ele |
| parser do backlog | `redemoinho_cli/features/backlog/items.py` | funções do módulo |

## O freio

`tests/test_architecture.py` varre `redemoinho_cli/` e reprova:

- efeito de terminal (tela cheia, cursor, alt-screen, import de terminal no nível do módulo e handler de
  redimensionamento que desenha), porque o alvo não tem camada de desenho;
- chamada de processo que execute o multiplexador externo, porque a sessão é da ferramenta externa;
- import de camada de cima no nível do módulo;
- nome antigo nos documentos headless.

As allowlists são vazias (`EXPECTED_ALLOWED`, `EXPECTED_IMPORT_ALLOWED`, `EXPECTED_TMUX_ALLOWED`) e o
teste fixa o conjunto: exceção nova exige edição explícita no teste e linha em
`ARCH.md` → `## Dívidas conhecidas`. Cada migração que fecha uma dívida tira a linha dos dois no mesmo
commit.
