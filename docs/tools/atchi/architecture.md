# Arquitetura

> Descreve o código de hoje. A direção (módulo separado, aplicativo, web e voz) está em
> [atchi.md](atchi.md) e ainda não foi implementada.

Atchi é um assistente de linha de comando: uma frase vira uma proposta, a
proposta é conferida e o motor determinístico executa. A CLI é a única
superfície; o Jev é o único serviço externo, e é opcional. O produto não tem
web, atores, permissões, auditoria, cofre, extensões nem vigia. Se código e este
arquivo discordarem, vale este: o código se corrige ou a divergência vira
dívida.

## Camadas

| camada | pasta/arquivos | responsabilidade | proibido |
|---|---|---|---|
| Base | `atchi/core/paths.py`, `io.py`, `clock.py`, `settings.py`, `credentials.py` | caminho da Pasta de Trabalho, escrita atômica, hora, `App/settings.json`, credencial do Jev | importar outra camada de `atchi/` |
| Dados | `atchi/data/` (`schema`, `store`, `payload`), `atchi/i18n/`, `atchi/nlu/vocabulary.py`, `atchi/core/tables*.py` | schema e tabelas `.jsonl`, texto ao usuário, vocabulário, motor das tabelas | importar assistente ou `ui` |
| Arquivos | `atchi/files/` (`root`, `listing`, `ops`) | os oito atos sobre `Arquivos/`, sempre sobre `core/io` | resolver caminho fora de `core/paths`; seguir symlink |
| Assistente | `atchi/nlu/`, `atchi/core/jev.py`, `assist.py` | frase → proposta; Jev como leitura primária opcional; matcher determinístico como apoio | escrever ou decidir sozinho |
| Arranque | `atchi/core/boot.py`, `install*.py`, `licenses.py`, `atchi/vendor/` | criar a Pasta de Trabalho, instalar o artefato, licenças | apagar ou migrar dado de instância |
| Superfícies | `atchi/ui/cli/`, `atchi/ui/ask*.py`, `words.py`, `atchi/__main__.py` | falar com o núcleo; imprimir o que ele respondeu | resolver caminho; escrever tabela por fora do núcleo |
| Release | `release/`, `atchi.spec` | build, SBOM, piso de glibc; um artefato só: `atchi` | ser importado por `atchi/`; virar dependência de runtime |
| Freios | `tests/tools/desktop/atchi/` | provas executáveis | ser importado por código de produção |

## Direção de dependência

`A → B` é "A pode importar B". De cima para baixo: Superfícies → Arranque,
Assistente → Dados → Base; `files` → Base; `release` → `atchi` (só
`__version__`).

- Cada camada importa as de baixo e a própria; a de baixo não importa a de cima.
- Proibido: `atchi/` importar `release` ou `tests`; ciclo entre camadas fora das
  dívidas abaixo; ciclo dentro de uma camada sem import local e motivo declarado.
- `atchi/core/io.py` é a porta de escrita; nenhum módulo abre arquivo para
  escrever fora dela, salvo as exceções nomeadas em Dívidas.

## Dono único por efeito

| efeito | dono | como pedir |
|---|---|---|
| caminho da Pasta de Trabalho | `atchi/core/paths.py` | `paths.*`; ninguém monta caminho |
| escrita de arquivo | `atchi/core/io.py` (`atomic_write_*`) | chamar a porta |
| persistência de tabela | `atchi/data/store.py` e `schema.py` | chamar a porta; ninguém abre o `.jsonl` |
| texto ao usuário | `atchi/i18n` | `tr("chave", ...)` |
| vocabulário e tolerância | `atchi/nlu/vocabulary.py` e `normalizer.py` | `nlu.canonical` |
| credencial do Jev | `atchi/core/credentials.py` | `ATCHI_JEV_API_KEY` > `App/jev.key` (0600) |
| chamada ao Jev | `atchi/core/jev.py` | só `assist` pergunta; o resto não fala com a rede |
| leitura da frase | `atchi/nlu/` | `nlu.propose`, `nlu.resolve`, `nlu.canonical` |
| escrita em `Arquivos/` | `atchi/files/ops.py` | os oito comandos da CLI |
| arranque da pasta | `atchi/core/boot.py` | `ensure_working_folder` na primeira escrita |
| versão e licença | `atchi/__init__.py` e `atchi/vendor/licenses/manifest.json` | `atchi version`, `atchi license` |
| desenho de tela | `atchi/ui/cli` | o núcleo devolve dado; a CLI pinta |

## Eventos

Não há barramento, processo residente, agenda nem `vigia`. O que existe é
leitura sob demanda: uma invocação da CLI lê a pasta, propõe e, se for escrita,
pede confirmação. Sinal não acorda ninguém; estado vem por releitura.

## UI

A CLI é a única superfície. `atchi` sem argumento imprime a ajuda; não abre
navegador, janela, som nem notificação. O `--json` é global e devolve um objeto
por execução.

## Ciclo de vida de sessão

A CLI não tem sessão. **Uma invocação é uma frase**: uma pergunta que lista
linhas é respondida no mesmo pedido, pelo número ou identificador, e nunca por um
número solto numa invocação seguinte.

## Adaptadores de agente

O Jev é o adaptador externo, e ele mora inteiro em `atchi/core/jev.py`:
endpoint e modelo vêm de `settings`; a credencial vem de
`atchi/core/credentials.py`; o cache fica em `App/services/jev/cache.json`.
Nenhum outro módulo fala com a rede. A leitura determinística não depende dele.

## Config e estado

| arquivo | dono do formato | escritor |
|---|---|---|
| `App/settings.json` | `atchi/core/settings.py` | `settings.put` |
| `App/jev.key` | `atchi/core/credentials.py` | `credentials.store` |
| `App/services/jev/cache.json` | `atchi/core/assist.py` | `assist` |
| `Tabelas/*.jsonl` e `Tabelas/schema/*.json` | `atchi/data/` (`store`, `schema`) | o motor das tabelas |
| `Arquivos/` | `atchi/files/` | `ops` |

Atualizar uma instância toca só `App/`. O código nunca apaga nem migra tabelas
e pastas de dados: um `.jsonl` antigo sem esquema é ignorado e mantido.

## Idioma e contratos

- Código em inglês. Texto ao usuário em pt-BR, por `i18n`. Há **uma língua só**:
  não há `lang`, nem `App/i18n/active`, nem catálogo em outra língua.
- Rótulos de esquema e de tabela são chaves, nunca o texto final.
- Contratos externos são strings: nomes de tabela (singular), ações
  (`list`, `view`, `create`, `edit`, `cancel`, `delete`) e os campos do schema.
- Nome antigo de pasta só como leitura (`FORMER`/`LEGACY` em `paths.py`), nunca
  como escrita.

## Dívidas conhecidas

| dívida | motivo | direção da correção |
|---|---|---|
| `nlu/__init__.py` importa `core.assist` localmente | a inversão do Jev nasceu no `core`, e o `nlu` é quem lê a frase | mover `assist` para `nlu` |
| escrita crua em `boot.py` (nota de boas-vindas) e `credentials.py` (`App/jev.key` com 0600) | o arquivo precisa de modo próprio ou nasce antes de haver pasta | declarar a exceção no módulo e no freio |
| `release/` e `atchi/` compartilham `__version__` | o artefato precisa da versão sem importar o produto inteiro | manter a dependência mínima |

## Manutenção

- Mudou camada, dono ou dívida, este arquivo muda no mesmo commit; fechar uma
  dívida tira a linha daqui e da allowlist do freio no mesmo commit.
- O freio é `tests/tools/desktop/atchi/test_architecture.py`, por AST: reprova `ARCH.md` sem
  uma seção mínima, import proibido entre camadas, `urllib` fora de `jev.py` e
  escrita crua fora da allowlist.
