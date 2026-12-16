# Ambiente de IA: exceções do sandbox e permissões

Toda limitação de uma ferramenta de IA é regra do redemoinho. A pessoa não edita a configuração da
ferramenta à mão, e o redemoinho não depende de uma ferramenta só. Por isso as regras moram num lugar
só, versionado, e a configuração de cada ferramenta é gerada dele.

## Fonte única

`docs/harness/environment.json` guarda as regras aprovadas do repositório. Cada regra tem `id`, `kind`,
`pattern`, `category`, `owner` (a área que responde por ela, nunca o nome de uma pessoa), `reason`,
`decisions` e `approved` (`by: person`). O esquema é validado em `redemoinho_cli/core/ai_env/rules.py` e
conferido por `tests/tools/desktop/redemoinho-cli/test_ai_env.py`.

A instância pode acrescentar regras próprias em `instance/harness/environment.json`, com o mesmo
esquema e aprovação `by: person`. As duas fontes somam para a instância: os ids são únicos no conjunto
(um id repetido é recusado, nunca sobrescreve a regra do repo), a regra da instância nunca altera a do
repo e as duas são lidas na geração dos trechos, nas settings geradas e no `harness update`.

| `kind` | vira, no Claude Code |
|---|---|
| `sandbox_exclude` | `sandbox.excludedCommands` |
| `allow` | `permissions.allow` |
| `deny` | `permissions.deny` |
| `credential_read` | `sandbox.filesystem.allowRead` |

O padrão é uma forma de uso de um comando concreto (`git push origin *`), nunca um guarda-chuva
(`python3 *`) nem um comando composto. Pendências ficam em `instance/harness/environment-pending.json`
e não valem nada até a pessoa aprovar.

## Comandos

```
redemoinho harness list [--tool T]                  efetivo, pendentes e o que a permissão anula
redemoinho harness propose <kind> <padrão> --category C --owner O --reason T [--decision ID]
redemoinho harness approve <id> [--instance]        só a pessoa, num terminal, digitando o id; --instance grava em instance/harness/environment.json
redemoinho harness reject <id>
redemoinho harness render [--tool T] [--print]      trecho de cada ferramenta, para conferir
redemoinho harness explain "<comando>"              o que bloqueia e o próximo passo (publish no push)
```

`approve` grava a fonte (do repo ou, com `--instance`, a da instância), gera os trechos em
`instance/harness/generated/` e oferece rodar `redemoinho harness update`, que aplica nas settings do
Claude Code as regras das duas fontes. `settings.local.json` não é lido nem escrito pelo redemoinho. A
sessão de IA não aprova: sem terminal o comando recusa, e `harness approve`, `harness reject`, a
edição de `environment.json` (`BUILTIN_DENY` em `redemoinho_cli/core/ai_env/render.py`) e a escrita em
`docs/harness/environment.json` ou `instance/harness/environment*.json` são negadas ao agente também
pelo gate determinístico (`security/gate_security.py`).

## Outra ferramenta (opencode)

Cada ferramenta é uma função que recebe as regras aprovadas e devolve o seu trecho:
`ai_env_render.register("opencode", funcao)`. A fonte não muda; uma regra pode se limitar a algumas
ferramentas com `tools`. Ainda não há gerador do opencode.

## O que cada campo do Claude Code exige

Conferido nas páginas de sandbox, settings e permissions da documentação do Claude Code.

- `excludedCommands`: vale em qualquer escopo e as listas se somam. **Só tira o comando do sandbox; não
  concede permissão.** Comando excluído segue o fluxo normal: sem regra `allow`, pede confirmação.
- `filesystem.allowRead`: a documentação manda pôr o caminho nas settings de usuário.
- `permissions.allow`: vale em qualquer escopo; a de projeto só depois de confiar na pasta.
- `permissions.deny`: vale na hora; deny vence ask, que vence allow, em todos os escopos. Por isso uma
  exceção de sandbox para `git push` não adianta enquanto `Bash(git push:*)` está em deny.
- `credentials.preset` só vale em settings de usuário ou gerenciadas.
- Onde a regra chega: `--settings` da sessão (gerado por perfil) e `~/.claude/settings.json`
  (`harness update`, que só soma entradas e nunca remove: revogar exige limpar a settings do usuário).
- Reiniciar: a documentação diz que o Claude Code recarrega as settings sem reiniciar, mas não afirma
  isso para as chaves de `sandbox`. Se a exceção não pegar na sessão aberta, abra uma nova.

## O que se observou na prática

- Uma exceção só vale para o comando **sozinho**: `cd x && cmd`, pipe, `;` e redirecionamento devolvem a
  chamada ao sandbox. Padrão sem `*` (`gh pr create`) só casa o comando sem argumentos; use `gh pr create *`.
- O sandbox esconde `~/.config/gh`: `gh auth status` falha com "não autenticado", enquanto `gh repo view`
  (excluído) enxerga a credencial. A exclusão vale para a credencial; a causa provável do `gh pr create`
  que falhou foi o padrão sem `*`, que não casava com os argumentos (não reproduzido: abrir PR tem efeito).
- `git push` é negado pela **permissão** (`deny`), não pelo sandbox. O hook do gate e o
  `harness explain` apontam o `redemoinho publish`, que a sessão roda sozinha (har-187).

## Memória própria

O forced-harness força a memória própria da ferramenta desligada (`autoMemoryEnabled` e `autoDreamEnabled`
falsos no Claude Code, mapa em `redemoinho_cli/core/config/tool_memory.py`), inclusive sobre o que o
perfil tente ligar, conforme har-202. Ferramenta nova em `profiles.HARNESSES` sem entrada nesse mapa
reprova no teste de política de segurança.

## Limites

- Revogar uma regra regenera o `--settings` da sessão, mas não limpa o `~/.claude/settings.json`.
