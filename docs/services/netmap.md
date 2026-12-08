# Mapa da rede (v1 textual)

. Página estática que lista os nós, os serviços e as portas do Redemoinho a partir dos três
YAMLs do repositório. Sem estado em tempo real e sem JavaScript. O desenho isométrico com estado por
nó (v2, com Kuma e Beszel) fica para depois.

- Acesso: `https://map.<dominio>`, só admin pela tailnet, atrás do Authelia
  (`forward_auth`) e do gate de IP admin do Caddy do NAS (`ansible/files/desktop/services.yaml`, host `map`).
- O stack roda no NAS: `compose.yaml` com `caddy:2.11.9-alpine` servindo `app/index.html` em
  `127.0.0.1:8094`. Nenhuma porta vai para fora do loopback.
- Fontes (somente leitura, por caminho, sem importar `ansible/`):
  - `ansible/files/desktop/services.yaml`: nós, IPs da tailnet, serviços, portas, exposição e login;
  - `ansible/files/vps/people.yaml`: `node_tags`, tags e grupos de cada nó;
  - `ansible/files/vps/vps.yaml`: IP da VPS, apps e a API do painel.

## Arquivos

| caminho | o que é |
|---|---|
| `build.py` | ponto de entrada: gera o HTML ou confere a versão com `--check` |
| `netmap/model.py` | modelo de nó e serviço, sem YAML e sem HTML |
| `netmap/load.py` | leitura e validação das três fontes |
| `netmap/render.py` | renderização do HTML estático |
| `app/index.html` | página versionada; é o artefato que o container serve |
| `compose.yaml` | container Caddy só de arquivo estático, no loopback do NAS |
| `tests/` | parsing, render e `--check`, com fixtures em memória |

## Gerar e conferir

    python3 services/netmap/build.py            # regrava app/index.html
    python3 services/netmap/build.py --check    # falha se o versionado divergir dos YAMLs

No NAS, o mapa lê o catálogo mesclado: passe `--extra-catalog <extras/media/services.yaml>` (pode
repetir) para incluir os serviços de mídia; domínio e nós continuam vindo do catálogo núcleo. Sem o
extras, o mapa mostra só o núcleo.

`--check` roda a validação inteira e compara byte a byte o `app/index.html` com o que os YAMLs
produzem hoje. Divergência imprime o diff e sai com 1. Entrada inválida sai com 2.

Testes (headless, com fixtures em memória e o catálogo real):

    make test-services/netmap
    pytest services/netmap/tests          # com o pytest do ambiente

A validação cruza as três fontes antes de renderizar:

- todo serviço aponta para um nó de `nodes`, e todo `host` e porta do catálogo é único;
- `people.yaml` não cita nó ausente do catálogo, todo nó com rota tem `node_tags` e toda tag usada
  existe em `tags`;
- `authelia.upstream` aponta para o `vps_tailnet_ip` do `vps.yaml`;
- app da VPS e API do painel não repetem nome nem host de serviço do catálogo;
- `bind` do painel é o IP da VPS, e o login fora do padrão (`authelia`) diz o motivo no `note`.

Alterou serviço, porta, nó ou tag? Rode `build.py` e versione o `app/index.html` junto com o YAML.

## Subir no NAS

O clone de produção é `/srv/redemoinho` (Syncthing); o diretório `app/` chega versionado. O
stack está declarado em `instance/hosts/nas/deploy.yaml`; o caminho normal é o `ansible/scripts/nas/deploy.py --apply` no
desktop. Para subir só este stack à mão:

    docker compose -f /srv/redemoinho/services/netmap/compose.yaml config -q
    docker compose -f /srv/redemoinho/services/netmap/compose.yaml up -d
    curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8094/     # no NAS: 200
    docker ps --filter name=netmap

A rota `map.` é gerada pelo `render.py` do Caddy do NAS a partir do catálogo; a entrada já existe em
`ansible/files/desktop/services.yaml`. Depois do deploy, a rodada do `caddy-sync --node nas` aplica o
`map.<dominio>`.

## Limites (v1)

- A página mostra a topologia declarada nos YAMLs, não o que está no ar.
- Sem checagem ao vivo, sem alerta e sem estado por nó.
- A v2 (isométrico e estado via Kuma/Beszel) é item futuro.

## Variáveis no NAS

Mapa textual da rede, servido no NAS em `127.0.0.1:8094`. A página
`app/index.html` é **artefato gerado** com dado real: fica fora do git (`.gitignore`) e
é gerada no NAS a partir da pasta de dados da instância.

## Gerar no NAS (deploy)

Uma vez, no `.env` do NAS (`~/.config/netmap/.env`), aponte a pasta de dados:

```sh
echo 'NETMAP_DATA=<pasta-da-instancia-com-os-yaml>' >> ~/.config/netmap/.env
```

A pasta precisa ter `services.yaml`, `people.yaml` e `vps.yaml`. Gerar e subir:

```sh
set -a; . ~/.config/netmap/.env; set +a
python3 /srv/redemoinho/services/netmap/build.py
docker compose -f /srv/redemoinho/services/netmap/compose.yaml up -d
```

Sem `NETMAP_DATA` (e sem `--data`), o gerador para com a mensagem
`sem dados: informe --data DIR ou $NETMAP_DATA`.

## Testes

Sem a instância, a suíte passa com fixture fictícia (`192.0.2.x`, `example.test`).
Os testes de dado real (`test_load.py`, `test_build.py`) rodam só com `NETMAP_DATA` definido.

```sh
UV_CACHE_DIR=$TMPDIR/uv uv run --no-project --with pytest --with pyyaml python -m pytest -q services/netmap
```
