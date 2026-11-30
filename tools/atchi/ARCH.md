# Arquitetura

Atchi, camada de produtividade para controle de LLMs. Um assistente (o Jev ou uma LLM) pede; o núcleo
interpreta, confere a permissão do ator, só então age e registra uma linha de `audit`. O Atchi não age
sozinho: sem agenda, relógio, jobs nem versionamento. O `HARNESS.md` vence em segurança. Documentos:
este, `DESIGN.md` (visual) e `README.md`. Se código e este arquivo discordarem, vale este: o código se
corrige ou a divergência vira dívida.

## Camadas

| camada | pasta/arquivos | responsabilidade | proibido |
|---|---|---|---|
| Base | `atchi/core/paths.py`, `files.py`, `clock.py` (só `now()`), `settings.py` | caminho da Pasta de Trabalho, escrita atômica, hora, `App/settings.json` | importar outro módulo de `atchi/` (salvo `i18n` local em `paths`) |
| Cofre | `atchi/encryption/`; `atchi/core/secrets.py`, `strongbox.py`, `vigia.py` | Chave Principal, chaves derivadas, hash de senha; tabela `secret`; `Cofre/` selado | `encryption` importar qualquer coisa fora de si; cifrar fora de `encryption` |
| Dados | `atchi/data/`, `atchi/prose/`, `atchi/i18n/`, `atchi/core/tables*.py`, `search.py` | esquema e tabelas `.jsonl`; arquivos não estruturados; texto por idioma; busca | importar política, assistente ou `ui` |
| Política | `atchi/core/actors.py`, `permissions*.py`, `audit.py`, `actions_audit.py` | quem é o ator, o que ele pode, a linha de `audit` de cada ação | importar assistente ou `ui` |
| Assistente | `atchi/nlu/`; `atchi/core/jev.py`, `assist.py` | frase → **proposta** de ação; o Jev como serviço HTTP opcional | escrever ou decidir permissão por conta própria |
| Extensões | `atchi/core/extensions.py` | manifesto, hash e estado das extensões (caminho: extensões de cli) | executar código de extensão; importar `ui` |
| Arranque | `atchi/core/boot.py`, `install*.py`, `licenses.py`, `atchi/vendor/` | criar a Pasta de Trabalho, instalar o artefato, licenças | apagar ou migrar dado de instância |
| Superfícies | `atchi/ui/cli/` (principal), `atchi/ui/webapp/` (só administração), `atchi/ui/ask*.py`, `words.py`, `atchi/__main__.py` | falar com o núcleo; o WebApp é HTTP puro com o login próprio do Atchi | resolver caminho; decidir permissão; escrever tabela por fora do núcleo; TLS ou proxy |
| Release | `release/` | build, SBOM, piso de versões; um artefato só: `atchi` | ser importado por `atchi/`; virar dependência de runtime |
| Freios | `atchi/tests/` | provas executáveis | ser importado por código de produção |

## Direção de dependência

`A → B` é "A pode importar B". De cima para baixo: Superfícies → Arranque, Extensões → Assistente →
Política → Cofre (`secrets`, `strongbox`) → Dados → Base; `encryption` é folha; `release` → `atchi` (só
`__version__`).
- Cada camada importa as de baixo e a própria; a de baixo não importa a de cima.
- `ui.cli` importa `ui.webapp` só localmente (`webapp`, `jsonout`, modo local), com o motivo no import.
- Proibido: `atchi/` importar `release` ou `tests`; ciclo entre camadas fora das dívidas abaixo; ciclo
  dentro de uma camada sem import local e motivo declarado.

## Dono único por efeito

| efeito | dono | como pedir |
|---|---|---|
| caminho da Pasta de Trabalho | `atchi/core/paths.py` | `paths.*`; ninguém monta caminho |
| escrita de arquivo | `files.atomic_write_*`; tabelas por `atchi/data/store.py`; prosa por `atchi/prose/` | chamar a porta; escrita crua só nas dívidas |
| permissão | `atchi/core/permissions*` com o ator de `actors` | a superfície encaminha; não decide |
| auditoria | `atchi/core/audit.py` | toda ação que muda estado deixa uma linha |
| cifra e segredo | `atchi/encryption/` + `secrets` | Chave Principal e o que dela deriva, por uma porta |
| hora | `atchi/core/clock.py` | `clock.now()`; ninguém agenda nada |
| texto ao usuário | `atchi/i18n` | `tr("chave", ...)` |
| chamada ao Jev | `atchi/core/jev.py` | `assist` pergunta; o resto não fala com a rede |
| desenho de tela | `atchi/ui/cli` (terminal), `atchi/ui/webapp` (página) | o núcleo devolve dado, nunca texto pintado |

## Eventos

Mudança em pasta vigiada → `vigia` (varredura) → consumidor registrado (`strongbox` sela; a página relê
por `/api/events`). O sinal só acorda: o estado vem por releitura, nunca no evento.

## Estado vivo no tmux

Não se aplica: o Atchi não fala com o `tmux`.

## UI

A CLI é a superfície principal. O WebApp é só administração; foco e estilo seguem o `DESIGN.md`.

## Ciclo de vida de sessão

Sessão do WebApp é do login próprio do Atchi (`routes_auth`, `session.py`); a CLI não tem sessão.

## Adaptadores de agente

Não se aplica: o assistente pede pela frase; a diferença entre Jev e outra LLM fica em `assist`/`jev`.

## Config e estado

Cada arquivo tem um dono do formato, que é também o único escritor: `App/settings.json` → `settings`;
`App/extensions.json` → `extensions`; `App/i18n/active` → `i18n`; tabelas `.jsonl` e esquema →
`atchi/data` (`store`, `schema`), pedidos pelo núcleo.

Atualizar uma instância toca só `App/`. O código nunca apaga nem migra tabelas e pastas de dados: um
`.jsonl` antigo sem esquema é ignorado e mantido.

## Idioma e contratos

- Código em inglês. Texto ao usuário por `i18n`, pt_BR principal e `en_US` na trilha; este arquivo é
  em pt-BR. Rótulos de esquema e de permissão são chaves, nunca o texto final.
- Contratos externos são strings: nomes de tabela (singular), permissões `objeto:ação`, `tipo` do `actor`.

## Dívidas conhecidas

| dívida | motivo | direção da correção |
|---|---|---|
| `core` ↔ `nlu`: `assist`, `jev`, `actions_audit` importam `nlu`; `nlu/__init__.py` importa `core.assist` (local) | `assist` e `jev` nasceram no `core` e usam o interpretador | `nlu` só devolve proposta; o encontro (`assist`) vai para `nlu` ou para a superfície |
| `core` ↔ `data`/`prose`/`i18n`: os pacotes de baixo importam `core.paths`/`files` | `paths` e `files` moram no `core` por história | extrair `paths`, `files`, `clock` para um pacote base |
| `prose/payload.py` importa `core.permissions`/`tables`; `core/search.py` importa `prose.listing` | a busca lê a prosa e a prosa confere permissão | a prosa expõe só a listagem; a permissão é conferida acima |
| escrita crua fora de `files`: `boot.py:114`, `extensions.py:183`, `strongbox.py:146`, `install.py:161-162` (link), `i18n/__init__.py:94` | formato próprio (binário selado, link) ou atalho | passar por `files.atomic_*` ou declarar a exceção no código e no teste |
| `subprocess` em `ui/webapp/local.py` (Chromium do modo local) | abrir a janela do app | declarar como única costura de processo ou tirar o modo |
| nenhum freio de arquitetura | os limites deste arquivo valem só por revisão | `atchi/tests/test_architecture.py` (ver Manutenção) |

## Manutenção

- Mudou camada, dono ou dívida, este arquivo muda no mesmo commit; fechar uma dívida tira a linha
  daqui e a da allowlist do teste no mesmo commit.
- Falta o freio: `atchi/tests/test_architecture.py`, por AST, reprovando `ARCH.md` ausente, seção mínima
  faltando, módulo de `atchi/` não citado, import proibido e escrita ou `subprocess` fora das portas, com
  allowlist que espelha as dívidas. Até ele existir, a pendência fica declarada aqui.
