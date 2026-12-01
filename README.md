# redemoinho

O código do Fulano Exemplo num repo só: apps, serviços da casa, máquinas, ferramentas, dotfiles e a marca. O
checkout mora em `~/Repos/redemoinho` e é a pasta primária do ambiente; não existe pasta de trabalho
separada. A home é organizada por destino: `~/Repos/` guarda os repositórios, `~/Scripts/` os scripts
e as pastas soltas e `~/Biblioteca/` os dados e a base de conhecimento, nunca aqui. Os APKs
instaláveis saem em `dist/` do próprio repo (gitignored, pasta do Syncthing), não em `~/Apps/`.

## Camadas

O detalhe de cada camada (responsabilidade, proibições, donos de efeito e caminhos-chave) mora no
`ARCH.md` da própria pasta. O contrato do repo (direção de dependência, eventos, decisões do
arquiteto) fica no [`ARCH.md`](ARCH.md).

| camada | doc | o que é |
|---|---|---|
| `apps/` | [`apps/ARCH.md`](apps/ARCH.md) · [`README`](apps/README.md) | apps com tela: um APK por pasta e o front que ele abre |
| `services/` | [`services/ARCH.md`](services/ARCH.md) | serviços da casa, um stack por pasta (`compose.yaml`, units, scripts, README) |
| `hosts/` | [`hosts/ARCH.md`](hosts/ARCH.md) | uma pasta por máquina: `desktop`, `nas`, `vps` (a VPS); a `oracle/` está aposentada e sai do repo |
| `tools/` | [`tools/ARCH.md`](tools/ARCH.md) · [`README`](tools/README.md) | ferramentas e scripts avulsos, um assunto por pasta |
| `dotfiles/` | [`dotfiles/ARCH.md`](dotfiles/ARCH.md) · [`README`](dotfiles/README.md) | o ambiente do desktop; `home/` espelha o `$HOME` |
| `brand/` | [`brand/ARCH.md`](brand/ARCH.md) · [`README`](brand/README.md) | a marca: símbolo, ícones e os geradores de tema |
| `deps/` | [`deps/README.md`](deps/README.md) | dependências por assunto: testes/CI, Python, APK Android e cofre/scan |

## Documentos de base

- [`a lista de pendencias`](a lista de pendencias): o único backlog do ambiente: identidade, apps, serviços, hosts,
  dotfiles, ferramentas e infra. Id global; o próximo está no topo.
- [`SECURITY.md`](SECURITY.md): modelo de ameaça, invariantes e o que o gerador recusa; segurança é
  a prioridade.
- [`SEPARATION.md`](SEPARATION.md): plano de separação do repo; a identidade (`brand/`) sai primeiro.
- [`ARCH.md`](ARCH.md): contrato de desenho do repo.
- [`brand/RULES.md`](brand/RULES.md), [`brand/ICONS.md`](brand/ICONS.md) e
  [`brand/DESIGN.md`](brand/DESIGN.md): regras duras, estrutura dos ícones e sistema de design.

## Segurança

- Segredo nunca entra: `.env` em `~/.config/<stack>/.env`, passado por `--env-file`; o resto no
  `dotfiles/secrets.enc.yaml` (sops). `gitleaks git --redact .` antes de cada push.
- A sessão não eleva privilégio; comando administrativo é da pessoa, que recebe o comando inteiro
  numa linha e aplica.
- Serviço novo segue o `SECURITY.md`: login pelo Authelia quando ele atende o app, credencial interna
  entre Caddy e app, porta fora da rede só com o que a política exige.

## Git, remote e deploy

- Remote principal: `nas`, repo bare em `nas:/home/fulano/Apps/git/redemoinho.git`, por ssh na tailnet.
- A CI roda em GitHub Actions, com o workflow versionado em `.github/workflows/ci.yml`: a mesma
  sequência do `make test`, numa matriz por suíte, mais o `gitleaks`.
- O hook `post-receive` do remote atualiza o clone que o NAS roda, `/srv/redemoinho` (as units e os
  composes do NAS apontam para lá). Deploy no NAS: `git push nas`, e depois o `docker compose ... up
  -d` do stack. Nunca editar `/srv/redemoinho` à mão: o hook só avança (`--ff-only`) e para se houver
  mudança local.
- Backup: o NAS copia `/home/fulano/Apps/git` para o HD (`services/backup/bin/backup-git.sh`), que sobe
  ao B2.
- Conferir o NAS: `bash hosts/nas/test-espelho.sh` (arquivos instalados em `/etc` e o commit do
  clone).

## Desenvolvimento

Na raiz do repo, instale uma vez as dependências de sistema de [`deps/arch.txt`](deps/arch.txt)
(pacotes do Arch Linux base; os demais assuntos estão em [`deps/README.md`](deps/README.md)):

```sh
make deps
```

O alvo instala com `pacman` só se já for root; fora disso, imprime o comando e não eleva privilégio.
Depois, a mesma sequência que a CI roda:

```sh
make test      # todas as suítes (ou make test-<pasta>)
make check     # make secrets + make test
make secrets   # gitleaks no histórico, se o binário existir
make apks      # os APKs da suíte + iconpack em dist/ (SDK e chaves em $HOME)
```

`make -n test` mostra o que rodaria, sem executar. Várias sessões podem trabalhar no repo ao mesmo
tempo desde que mexam em caminhos disjuntos; se duas precisarem do mesmo arquivo, uma combina com a
outra em vez de sobrescrever.
