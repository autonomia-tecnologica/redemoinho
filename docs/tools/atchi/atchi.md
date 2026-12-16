# Atchi

**Proposta de assistente pessoal: um classificador escolhe a ação e o código executa.**

> Ainda não está pronto. É um resquício do antigo AT, mantido aqui para resolver depois.

## Para onde vai

- **Só assistente pessoal.** Não orquestra agentes de IA nem monta contexto para eles.
- **Sem LLM generativa.** O classificador (System One) escolhe entre ações pré-definidas.
- **Jev por padrão.** A frase vai a um serviço de terceiro; testar um modelo local pequeno vem depois.
- **Camadas.** Primeiro a categoria, depois a ação, para o envio não crescer com o número de funções.
- **Módulo separado**, usado pela CLI `redemoinho`, por um aplicativo (texto e voz) e pela web.
- **Servidor próprio** faz a transcrição e responde. O aplicativo exige biometria.
- **Modo aprendizado** guarda no servidor o que foi pedido e o resultado, para análise.
- **Primeira entrega:** por texto, dentro do aplicativo Redemoinho: lembrete, compromisso, aniversário e
  alarme que toca no aparelho.
- **Depois:** voz, modo aprendizado, CLI, web, obter arquivos, pesquisar na Wikipédia baixada e usar
  modelos locais.

## O que existe hoje

O Atchi fica entre uma pessoa e uma pasta de trabalho. Quem pede algo digita uma
frase; o Atchi lê a frase, mostra a proposta e só age depois de confirmar. A
leitura determinística é do próprio Atchi; o Jev é o único serviço externo, e é
opcional, sem chave, sem rede ou com o assist desligado, tudo continua
funcionando.

- `atchi`: a única superfície, a CLI.
- `Arquivos/`: os arquivos da pessoa (`list`, `find`, `read`, `write`, `move`,
  `copy`, `delete`, `mkdir`).
- `Tabelas/`: tabelas JSON com schema opcional (`list`, `view`, `create`,
  `edit`, `cancel`, `delete`).
- `App/`: o estado da instância (`settings.json`, `jev.key`, `services/`).
- Jev: leitura primária da frase, opcional; o matcher determinístico é o apoio.
- Escrita sempre confirma: `atchi ask --yes "..."` aplica o que foi proposto.

Não há web, atores, permissões, auditoria, cofre, extensões nem vigia: a CLI é a
dona, e o que não serve a ela não mora aqui.

O mapa do código está em [architecture.md](../../architecture.md).

## Estado

Em redução. O Atchi cresceu além do que devia e está sendo cortado até esse
núcleo. Espere mudanças que quebram.

## Desenvolvimento

O produto é biblioteca padrão e mais nada: não há dependência de runtime.

    PYTHONPATH=tools/desktop/atchi python3 -m unittest discover -s tests/tools/desktop/atchi

Com o `.venv` do repo:

    PYTHONPATH=tools/desktop/atchi tools/desktop/atchi/.venv/bin/python -m unittest discover -s tests/tools/desktop/atchi

O `ruff` e o `mypy` são opcionais (`.[dev]`); sem eles, `test_lint` pula com o
motivo.

## Licença

Código e arte sob a [MIT](../../../tools/desktop/atchi/LICENSE). O nome e a identidade visual não: veja
[trademark.md](trademark.md).
