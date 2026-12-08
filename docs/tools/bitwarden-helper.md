# bitwarden-helper

Dois scripts para arrumar um cofre Bitwarden pela CLI `bw`, sem nunca imprimir nem gravar senha.

| script | o que faz |
|---|---|
| `bw_duplicates.py` | lê `bw list items` na entrada padrão e agrupa senha repetida, usuário repetido e nome repetido |
| `bw_normalize.py` | funde duplicatas, apaga contas mortas, deixa o nome como nome de serviço, a URL só com o domínio e o CPF no formato canônico |

Seco por padrão: sem `--apply` só imprime o plano. Item apagado vai para a lixeira do Bitwarden.

## Dados pessoais ficam fora do repo

O código não carrega e-mail, CPF nem nome de serviço. Quem decide é você, em dois arquivos:

- `rules.json` (modelo em `rules.example.json`): `merge`, `delete_users`, `delete_users_conditional`,
  `cpf_digits` e `revert`.
- `names.tsv` (modelo em `names.example.tsv`): o nome curado por domínio registrável.

Padrão: `~/.config/bitwarden-helper/` (ou a pasta de `BW_HELPER_CONFIG`). Para apontar para outro
lugar: `--rules CAMINHO --names CAMINHO`. Sem `rules.json` o script só normaliza nome e URL.

## Uso

```
bw unlock                              # você, no terminal
export BW_SESSION="..."                # o valor que o unlock imprime (convenção da CLI `bw`)
bw list items | python3 bw_duplicates.py
python3 bw_normalize.py                # o plano
python3 bw_normalize.py --apply        # executa
```

Não redirecione `bw list items` para arquivo: seria o cofre inteiro em claro.

Testes: `python3 -m unittest discover -s tests/tools/desktop/bitwarden-helper`.
