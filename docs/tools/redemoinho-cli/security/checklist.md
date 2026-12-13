# Checklist de segurança de uma fatia nova

Leia antes de fechar a fatia. Cada item aponta a regra que já existe e a prova que a sustenta; o
checklist não cria política. A regra canônica está no [`HARNESS.md`](../../../harness/harness.md), os
bloqueios no [`enforced.yaml`](../../../harness/enforced.yaml) e os limites no
[`SECURITY.md`](../../../../SECURITY.md). O índice do freio está em [`security.md`](security.md).

- [ ] **1. Segredo fora do argv, do ambiente e do chat.**
  - Conferir: nenhum valor de chave, token ou senha em comando, variável de ambiente, mensagem de chat
    ou arquivo claro; a chave fica no cofre e a settings só aponta para ele.
  - Prova: [`enforced.yaml`](../../../harness/enforced.yaml) F08 (valor literal de chave reprovado),
    [`docs/harness/rules/secrets.md`](../../../harness/rules/secrets.md) e
    [`tests/test_settings.py`](../../../../tests/tools/desktop/redemoinho-cli/test_settings.py)
    (`test_literal_env_key_is_refused_and_nothing_is_written`,
    `test_literal_key_in_the_profile_command_is_refused`,
    `test_generated_settings_has_no_literal_key_and_is_private`).

- [ ] **2. Comando administrativo é decisão da pessoa.**
  - Conferir: a fatia não executa nem embrulha comando administrativo; quando precisa, entrega o
    comando inteiro para a pessoa rodar fora da sessão e espera a autorização dela.
  - Prova: [`enforced.yaml`](../../../harness/enforced.yaml) F03 (`status: decidida`, categoria `@admin`,
    `falha: fechar`), `permissions.deny` em [`settings.json`](../../../../tools/desktop/redemoinho-cli/security/settings.json) e
    [`tests/test_admin_rule.py`](../../../../tests/tools/desktop/redemoinho-cli/test_admin_rule.py). Detalhe da regra em
    [`docs/harness/rules/permissions.md`](../../../harness/rules/permissions.md).

- [ ] **3. Negado por padrão; o `deny` vale em todo modo.**
  - Conferir: a fatia não abre exceção de permissão nem remove entrada de `deny`; o padrão continua
    negado.
  - Prova: `permissions.deny` em [`settings.json`](../../../../tools/desktop/redemoinho-cli/security/settings.json),
    `test_committed_settings_keep_the_admin_deny` em
    [`tests/test_admin_rule.py`](../../../../tests/tools/desktop/redemoinho-cli/test_admin_rule.py),
    `test_render_registers_hooks_and_every_deny` e
    `test_repository_settings_is_the_rendered_production_harness` em
    [`tests/test_harness.py`](../../../../tests/tools/desktop/redemoinho-cli/test_harness.py).

- [ ] **4. Teste headless.**
  - Conferir: o teste roda sem janela, diálogo, som, notificação nem navegador visível; quando toca
    config, estado ou harness, usa `HOME`, `WS_STATE`, `AT_WS_CONFIG`, `AT_HARNESS_DIR` ou
    `AT_HARNESS_STATE` temporários.
  - Prova: [`HARNESS.md`](../../../harness/harness.md), seção Código;
    `python3 -m unittest discover -s tests/tools/desktop/redemoinho-cli -p 'test_architecture*.py'`; o `setUp` de
    [`tests/test_harness.py`](../../../../tests/tools/desktop/redemoinho-cli/test_harness.py) e de
    [`tests/test_settings.py`](../../../../tests/tools/desktop/redemoinho-cli/test_settings.py) aponta para um diretório temporário.

- [ ] **5. Scan de segredo antes do commit.**
  - Conferir: o scan rodou no diff e não achou segredo; se achou, o relato diz onde, nunca o valor.
  - Prova: [`HARNESS.md`](../../../harness/harness.md), seção Commits,
    [`docs/harness/rules/commits.md`](../../../harness/rules/commits.md) e
    [`enforced.yaml`](../../../harness/enforced.yaml) F01 (`tipo: hook`; a implementação do hook ainda é
    proposta, então hoje a prova é a leitura do diff).

- [ ] **6. O freio de leitura do harness é atrito, não barreira.**
  - Conferir: a fatia não trata o gate de leitura como garantia; ele nega escrita até o harness ser
    lido e falha aberto.
  - Prova: [`enforced.yaml`](../../../harness/enforced.yaml) F07 (`tipo: lembrete`, `falha: abrir`) e
    `test_write_is_denied_before_reading_the_harness` em
    [`tests/test_harness.py`](../../../../tests/tools/desktop/redemoinho-cli/test_harness.py); limite em
    [`SECURITY.md`](../../../../SECURITY.md), seção "Harness: forçado e recomendado".

- [ ] **7. Dono único e pastas.**
  - Conferir: a fatia não criou um segundo dono de efeito nem importou pasta não declarada; `redemoinho_cli/` não
    importa `security/`, `tests/` nem `docs/harness/`.
  - Prova: `python3 -m unittest discover -s tests/tools/desktop/redemoinho-cli -p 'test_architecture*.py'`;
    [`architecture.md`](../../../architecture.md) (Pastas e Direção de dependência),
    [`docs/harness/choke-point.md`](../../../harness/choke-point.md) e F09 em
    [`enforced.yaml`](../../../harness/enforced.yaml).

## Registro

Pendência de freio em código vira item de `Segurança` no backlog, como o
[`HARNESS.md`](../../../harness/harness.md) já determina. O checklist não é um segundo freio: ele só reúne
a prova que a fatia precisa deixar.
