# ARCH.md: services

Ficha da camada `services/`. O contrato do repo (camadas, direção de dependência, decisões do
arquiteto) fica no [`ARCH.md`](../../ARCH.md) da raiz; esta ficha guarda o detalhe dos stacks.

`services/` é legado em dissolução (decisão de 2026-12-02): cada stack vira role genérico em
`ansible/`, e o valor real vai para a instância.

## Responsabilidade

- Um stack por pasta (`compose.yaml`, units, scripts; o doc em `docs/services/<stack>.md`), rodando na máquina declarada em
  `hosts/`.
- Ser a borda e o serviço da casa: notas, backup, alertas e o Caddy que os expõe;
  o login (Authelia) e o Headscale são da VPS, declarados em `hosts/vps/`.
- Estrutura fixa (freio `LayerShape`): a raiz de `services/` só tem pastas, um stack por pasta, nunca
  arquivo solto.
- Imagem sempre com tag exata; sem imagem oficial, `Dockerfile` no stack com versão fixa.
- Deploy no NAS pelo clone `/srv/redemoinho`, com `pull --ff-only`: o caminho principal é
  `redemoinho deploy nas`, e o `hosts/nas/deploy.py --apply` é legado até ser apagado; sem bare e
  sem hook `post-receive` no caminho.

## Proibido

- Expor porta fora da rede sem o que o [`SECURITY.md`](../../SECURITY.md) exige.
- Escrever em `dotfiles/` (pode ler segredos e `pkg/`); não conhecer nem importar `hosts/`.
- Usar `latest` ou só o major como tag; digest só além da tag.
- Login fora do Authelia sem motivo: o Authelia é o padrão de tudo que tem rota (`forward_auth`);
  a exceção (`oidc`, `app`, `none`) é explícita no `services.yaml` e diz o motivo no `note`.
- Conta humana dentro do app: entre Caddy e app, credencial interna aleatória, gerada no servidor e
  injetada pelo Caddy.

## Donos de efeito

| efeito | como se pede |
|---|---|
| chamada a serviço externo | o doc do stack (`docs/services/<stack>.md`) é o único ponto de chamada; nada de socket, servidor ou API própria fora dele |
| escrita de arquivo | scripts do stack, só no próprio domínio (`/mnt/...` do serviço) |
| configuração do stack | `services/<stack>/compose.yaml` e o doc do stack; o segredo fica fora do repo |
| segredo do stack | `.env` em `~/.config/<stack>/.env`, passado por `--env-file`; o cofre é `instance/dotfiles/secrets.enc.yaml` |
| texto ao usuário | `docs/services/<stack>.md` |
| i18n | não se aplica: pt-BR único; o texto mora em `docs/services/<stack>.md` |

## Config e estado

| arquivo | dono do formato | escritores |
|---|---|---|
| `services/<stack>/compose.yaml` | o stack | a pessoa |
| `services/<stack>/.env` (fora do repo, em `~/.config/<stack>/`) | o stack | a pessoa |
| `hosts/<máquina>/services.yaml` | o `render.py` do host | a pessoa (o stack só é referenciado) |

## Integração externa

A fronteira é o Caddy: a VPS é a única pública (Headscale, Authelia, Caddy) e os serviços da casa
atendem pelo Caddy do NAS na tailnet. Cada stack declara o endpoint e o dono no doc do stack; o tráfego de
serviço vai ponto a ponto entre o aparelho e o nó dono do host, sem passar pela VPS. Sem
`tailscale serve`/`funnel`.

## Caminhos-chave

| caminho | o que é |
|---|---|
| `services/<stack>/compose.yaml` | stack e tag exata da imagem |
| `docs/services/<stack>.md` | contrato, endpoint e como operar |
| `services/<stack>/systemd/`, `bin/` | units e scripts do stack |
| `services/caddy/` | borda: compose, Dockerfile e o Caddy da casa |
| `services/backup/` | backup diário do NAS, com subida ao B2 |
| `services/ntfy/`, `services/uptime-kuma/`, `services/beszel/` | alertas e monitoramento |
| `services/<stack>/tests/` | suíte do stack, quando existe |
