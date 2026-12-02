# Freio determinístico

`security/` é a camada de freio da CLI `redemoinho`: o motor instalado que transforma a regra declarada
em bloqueio. É código, não texto de regra. O texto que a LLM lê mora em `docs/harness/`; a política, as
garantias e os riscos aceitos estão em [`SECURITY.md`](../SECURITY.md).

Este arquivo é índice, não motor: descreve o que existe e aponta o dono de cada arquivo. Quando um
arquivo muda de dono, a linha correspondente muda junto.

## Índice

| caminho | o que é | dono | prova |
|---|---|---|---|
| [`gate.py`](../../../../tools/redemoinho-cli/security/gate.py) | Hook do Claude Code e renderizador das settings; também contém o ask gate. Lê `HARNESS.md` e `enforced.yaml`, usa só a biblioteca padrão e não importa `src/` nem `tests/`. | camada Freio (`security/`) | [`tests/test_harness.py`](../../../../tools/redemoinho-cli/tests/test_harness.py), [`tests/test_ask_gate.py`](../../../../tools/redemoinho-cli/tests/test_ask_gate.py), [`tests/test_admin_rule.py`](../../../../tools/redemoinho-cli/tests/test_admin_rule.py) |
| [`settings.json`](../../../../tools/redemoinho-cli/security/settings.json) | Settings renderizadas do `enforced.yaml`: hooks e `permissions.deny`. É o render versionado e o fallback quando o harness instalado não existe; a fonte é o `enforced.yaml`. | render de `gate.py` a partir de [`docs/harness/enforced.yaml`](../../../harness/enforced.yaml) | [`tests/test_harness.py`](../../../../tools/redemoinho-cli/tests/test_harness.py) (`test_repository_settings_is_the_rendered_production_harness`) |
| [`docs/harness/enforced.yaml`](../../../harness/enforced.yaml) | Lista declarativa dos bloqueios (`hook`, `deny`, `check`, `lembrete`) e das listas de dados; a categoria administrativa é a lista `@admin`. | camada Regra (`docs/harness/`) | [`tests/test_admin_rule.py`](../../../../tools/redemoinho-cli/tests/test_admin_rule.py), [`tests/test_harness.py`](../../../../tools/redemoinho-cli/tests/test_harness.py) |
| [`docs/harness/HARNESS.md`](../../../harness/HARNESS.md) | Texto de regra enxuto que o gate injeta na sessão; vence harness de home e de repo em segurança e isolamento. | camada Regra (`docs/harness/`) | [`tests/test_harness.py`](../../../../tools/redemoinho-cli/tests/test_harness.py) (`test_session_start_injects_installed_harness_texts`) |
| [`tests/test_architecture.py`](../../../../tools/redemoinho-cli/tests/test_architecture.py) | Freio de desenho: camadas, direção de dependência, dono único, ausência de efeito de terminal e de socket; allowlists vazias. | camada Freios (`tests/`) | `python3 -m unittest tests.test_architecture` |
| [`README.md`](security.md) | Este índice do freio; não acrescenta regra. | camada Freio (`security/`) | leitura; links conferidos |
| [`checklist.md`](checklist.md) | Checklist de uma fatia nova, item a item com a prova; não acrescenta regra. | camada Freio (`security/`) | leitura; links conferidos |

## O que o freio lê e onde ele entra

- O `gate.py` roda como hook do Claude Code nos eventos `SessionStart`, `UserPromptSubmit`,
  `PostToolUse` (leitura) e `PreToolUse` (escrita e pergunta).
- `gate.py render` traduz cada item `tipo: deny` do `enforced.yaml` em `permissions.deny` e registra os
  hooks fixos do gate; o  define o matcher de escrita. O `settings.json` desta pasta é o
  resultado versionado.
- A settings gerada do perfil usa o `enforced.yaml` instalado quando ele existe e cai no
  `settings.json` versionado quando não existe.
- Os hooks são registrados por `redemoinho hooks install`; a cópia instalada do harness é levada por
  `redemoinho harness update`. O freio instalado fica em
  `~/.local/share/ai-workspace/security/` e o harness em `~/.local/share/ai-workspace/harness/`.

## Limites declarados

O gate de leitura é atrito, não barreira: ele falha aberto e não cobre `Bash` nem toda forma de
escrita. A garantia e os riscos aceitos estão em [`SECURITY.md`](../SECURITY.md), seção "Harness:
forçado e recomendado". Este índice não promete mais do que o texto já declara.

## Antes de fechar uma fatia

Passe o [`checklist.md`](checklist.md). Ele lista o que conferir e a prova de cada item; a regra em si
continua no [`HARNESS.md`](../../../harness/HARNESS.md) e no [`enforced.yaml`](../../../harness/enforced.yaml).
