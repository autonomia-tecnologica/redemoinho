# pii-scan

Varre um ou mais repos git atrás de dado pessoal e relata `arquivo:linha` por categoria. Nunca imprime
o valor achado: a saída traz só o lugar (caminho e linha, ou commit), a categoria e o tipo.

| varredura | como | o que pega |
|---|---|---|
| árvore | `git grep` nos arquivos rastreados | texto atual de qualquer arquivo |
| histórico | `git log -p --all` | linha acrescentada em qualquer commit, mesmo já removida |
| metadados | `git log --all` | mensagem de commit e nome/e-mail de autor e committer |

## Os padrões ficam fora do código

O código não carrega nenhum valor real. Os padrões vêm de um JSON fora do git, na ordem:

1. `--config CAMINHO`;
2. a variável `PII_SCAN_CONFIG`;
3. `~/.config/pii-scan/patterns.json` (o mesmo padrão do `bitwarden-helper`).

Cada categoria é uma lista de entradas: texto (casamento literal, sem diferenciar maiúscula) ou
`{"regex": "..."}`. A regex deve valer em ERE (o `git grep -E`) e em Python: use `[0-9]`, não `\d`.
O modelo com valores fictícios é [`config.example.json`](../../../tools/pii-scan/config.example.json); copie para o caminho
acima e troque pelos seus valores. Não use o modelo como config real: os exemplos (domínio de teste,
nome) acusariam o próprio repo.

Categorias do modelo: `ip-tailnet`, `dominio`, `nome-email`, `uuid-disco` e `caminho-pessoal`. O
nome da categoria é livre; cada uma aparece no relatório com o seu nome.

## Exceções (`allow`)

Há valores que casam uma categoria sem serem dado pessoal: o DNS do Tailscale (`192.0.2.10`) casa a
regex de `ip-tailnet`. A chave `allow` do mesmo JSON lista, por categoria, literais ou `{"regex": ...}` a
ignorar. A exceção é tirada da linha antes do casamento e só vale para a categoria indicada: uma linha com
a exceção e outro IP continua acusada. Vale nas três varreduras (árvore, histórico e metadados).

```json
{"categories": {...}, "allow": {"ip-tailnet": ["192.0.2.10"]}}
```

Exceção malformada sai com código `2`, sem ecoar o valor.

## Uso

```
python3 tools/pii-scan/pii_scan.py ~/Repos/redemoinho ~/Repos/redemoinho/media ~/Repos/redemoinho/games
python3 tools/pii-scan/pii_scan.py . --no-history      # só a árvore, mais rápido
python3 tools/pii-scan/pii_scan.py . --config /caminho/patterns.json
```

Saída: uma linha por ocorrência (`arvore`, `historico`, `mensagem` ou `autor`, o lugar e a categoria)
e a contagem por categoria, por repo. Código de saída: `0` sem ocorrência, `1` com ocorrência, `2`
erro de uso ou de configuração (config ausente, inválida, ou pasta que não é repo git).

Limites: a árvore é só o que o `git grep` enxerga (arquivos rastreados, sem `instance/` nem os clones
ignorados); o nome de arquivo é impresso, então um caminho que contenha o dado aparece na saída, como
lugar. Subrepos (`media/`, `games/`) não entram na varredura do pai: rode o script em cada um.

Testes: `python3 -m unittest discover -s tools/pii-scan/tests`. Eles criam repos git temporários e
usam valores fictícios; não leem a config real.
