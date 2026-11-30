# Dono único por efeito (choke point)

Regra deste projeto para quem cria ou move código. Vale junto com o `HARNESS.md` instalado, que vence
em segurança, isolamento e no que ele já declara.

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

## Por que não é DRY

DRY fala de forma do código ("não copie linhas"). A LLM sempre consegue argumentar que o caso dela é
"parecido, não igual": é uma regra não falsificável. "Quem pode produzir este efeito?" se confere por
grep e vira freio em código.

## Efeitos deste repo

| efeito | dono | como pedir |
|---|---|---|
| texto ao usuário | `src/i18n.py` + `i18n/pt-BR.json` | `t("chave", ...)` |
| caminho de config, estado e cópia instalada | `src/paths.py` | `paths.config_path()`, `paths.state_dir()`, `paths.install_dir()` |
| escrita do `config.yaml` | `src/lib.py` | `lib.write_config_text` (com backup) |
| settings geradas | `src/lib.py` + `src/agents/*` | o adaptador chama `prepare`; o núcleo grava |
| linha do agente | `src/agents/` | `agents.adapter_for(perfil).launch()`; imprime, não executa |
| chamada ao Herdr | `src/herdr.py` (alvo, ) | só este módulo fala com o Herdr |
| obra de worktree | `src/worktrees.py` | funções do módulo |
| manifesto e backup | `src/installer.py` | instalador e `remove.sh` pedem a ele |
| parser do `a lista de pendencias` | `src/backlog.py` | funções do módulo |

## Integração externa: Herdr

- O Herdr é a ferramenta de sessão externa. A fronteira é `src/herdr.py` (novo, ): ele traduz
  "abrir repo" e "subir agente" no comando que o Herdr publica.
- Nenhum outro módulo chama o Herdr. Nenhum módulo abre socket, servidor ou API de controle própria.
- Sem o Herdr instalado, `env`, `command`, `install`, `config`, `update`, `worktree` e `backlog` continuam
  funcionando; só o comando que depende dele falha com mensagem curta e o comando de instalação.
- A API concreta do Herdr é do ; aqui fica só a fronteira.

## O freio

`tests/test_architecture.py` varre `src/` e reprova:

- efeito de terminal (tela cheia, cursor, alt-screen, import de terminal no nível do módulo e handler de
  redimensionamento que desenha), porque o alvo não tem camada de desenho;
- chamada de processo que execute o multiplexador externo, porque a sessão é da ferramenta externa;
- import de camada de cima no nível do módulo;
- nome antigo nos documentos headless.

As allowlists são vazias (`EXPECTED_ALLOWED`, `EXPECTED_IMPORT_ALLOWED`, `EXPECTED_TMUX_ALLOWED`) e o
teste fixa o conjunto: exceção nova exige edição explícita no teste e linha em
`ARCH.md` → `## Dívidas conhecidas`. Cada migração que fecha uma dívida tira a linha dos dois no mesmo
commit.
