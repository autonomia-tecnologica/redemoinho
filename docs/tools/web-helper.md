# web-helper

Harness reutilizável para abrir uma página web num Chromium headless isolado. Serve para teste e
para agente: o Chromium pessoal da pessoa nunca é usado — nem o perfil, nem o cache, nem o chaveiro
do desktop. O comando é `redemoinho web-helper`; o script é
`tools/desktop/redemoinho-cli/web-helper/web_helper.py` e o `config.json` fica ao lado dele.

## O que é isolado

Cada execução cria um perfil temporário `redemoinho-web-helper-*` (ou usa `--profile DIR`) e aponta
`XDG_CONFIG_HOME`, `XDG_CACHE_HOME` e `XDG_DATA_HOME` para dentro dele. O `HOME` real é mantido, mas
o Chromium recebe `--password-store=basic`, então não abre o chaveiro do desktop. O perfil temporário
é apagado no fim, salvo `--keep-profile`.

Flags fixas incluem `--headless=new`, `--user-data-dir=<perfil>`, `--password-store=basic`,
`--ozone-platform=headless`, `--mute-audio` e `--disable-gpu`. `--no-sandbox` só entra quando pedido.

Som nunca sai na caixa de som. O `--mute-audio` é fixo: teste de som também roda headless e mudo, sem
tocar no áudio da pessoa (é o que permite o agente rodar o teste de um jogo web enquanto a pessoa
trabalha). Teste de página com som verifica o que o código pediu para tocar (estado, arquivo, flag),
não o que saiu do alto-falante.

## Uso

```sh
# DOM no stdout
redemoinho web-helper --url https://example.com --dump-dom -

# DOM em arquivo
redemoinho web-helper --url https://example.com --dump-dom /tmp/page.html

# Screenshot
redemoinho web-helper --url https://example.com --screenshot /tmp/page.png

# Só carregar, com perfil próprio mantido
redemoinho web-helper --url https://example.com --profile /tmp/meu-perfil

# Ver o comando sem executar
redemoinho web-helper --url https://example.com --dump-dom - --dry-run

# Outro binário
redemoinho web-helper --url https://example.com --chromium /usr/bin/chromium
```

`WEB_HELPER_CHROMIUM` define o binário e perde para `--chromium`; os dois vencem o `config.json`.
`--dump-dom` e `--screenshot` são mutuamente exclusivos, mas nenhum dos dois é obrigatório.

## config.json

| chave | padrão | o que é |
|---|---|---|
| `chromium` | `chromium` | binário do Chromium |
| `timeout` | `30` | segundos antes de matar a execução |
| `window_size` | `1280,720` | tamanho da janela (`WxH` ou `W,H`) |
| `virtual_time_budget` | `5000` | orçamento de tempo virtual em ms (`0` desliga) |
| `no_sandbox` | `false` | passa `--no-sandbox` |
| `extra_flags` | `[]` | flags extras, uma por item |

Opções de linha de comando vencem o arquivo.

## Códigos de saída

| código | significado |
|---|---|
| `0` | sucesso |
| `2` | uso inválido, configuração inválida ou binário ausente |
| `124` | timeout (o filho é morto) |
| outro | código de saída do Chromium |

Se o binário não existir, a mensagem lembra de instalar `chromium` (a lista da máquina
fica em `dotfiles/pkg/pkglist.txt`) ou passar `--chromium`. A suíte de testes usa um binário falso, então o
Chromium real não é dependência de `make test`/CI.

## Testes

Os testes não abrem Chromium real: um executável falso registra argv e ambiente, imprime DOM falso,
dorme e escolhe o código de saída.

```sh
make test-tools/desktop/redemoinho-cli/web-helper
# ou
python3 -m unittest discover -s tests/tools/desktop/redemoinho-cli/web-helper -p 'test_*.py'
```
