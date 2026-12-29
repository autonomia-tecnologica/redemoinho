# redemoinho

**Uma rede inteira em uma pasta.**

## Antes de usar

O redemoinho não é um repositório pronto para usar direto. É o repositório vivo do idealizador, um ponto
de partida, sem a pretensão de ser a melhor forma de fazer o que propõe.

Para ser o arquiteto do seu próprio ambiente, faça uma cópia sua (fork) e modifique como quiser. Ela pode
ser pública, desde que você tenha conferido que nenhum dado seu está sendo publicado: o `make secrets`
ajuda, mas não garante. No GitHub, o fork de um repositório público é sempre público; para ter uma cópia
privada, clone e envie para um repositório seu.

A sua cópia vai se afastar do redemoinho (drift), e as mudanças daqui não chegam sozinhas. Cada
atualização pede uma análise do que mudou, para você escolher o que trazer.

O redemoinho é a definição de estado de uma rede doméstica de pequeno porte: máquinas, serviços,
aplicativos, identidade visual e regras de segurança, tudo declarado neste repositório. A máquina é só
o recipiente: o Ansible aplica, a CLI `redemoinho` gerencia, e o que a pessoa mudar à mão pode se
perder na próxima aplicação.

É para quem administra as próprias máquinas e quer a rede em um lugar só, versionada e revisável.
Aplicar a definição muda máquinas e usa `sudo`, então quem não administra sistemas deve pedir a quem administra para explicar o que muda, em quais máquinas e como voltar. O
[`docs/glossary.md`](docs/glossary.md) traduz os termos.

A definição é versionada, inclusive o código que usa `sudo`; a proteção está na chave. O dado individual
mora em `instance/`, fora do git do repo de definição. O projeto pratica a teoria do Autonomia Tecnológica,
descrita no [`MANIFESTO.md`](MANIFESTO.md).

## Comece por

- [`MANIFESTO.md`](MANIFESTO.md): por que o projeto existe; só o idealizador edita.
- [`ARCH.md`](ARCH.md): arquitetura, segurança e validação.
- [`docs/architecture.md`](docs/architecture.md): mapa completo, pastas, donos e dívidas.

## Como a IA trabalha aqui

1. Leia este arquivo e o [`ARCH.md`](ARCH.md).
2. Faça o pedido até o fim, sem pedir confirmação: código, teste, commit, envio do branch e pull request
   com `redemoinho publish`.
3. Branch e worktree são responsabilidade da sessão.
4. Use a CLI sempre que houver comando: `redemoinho status`, `redemoinho logs`, `redemoinho deploy`.
   `ssh` e `ansible-playbook` direto são barrados nas sessões deste repositório (`.claude/settings.json`).
5. Com `redemoinho auth login` feito pela pessoa, o deploy e o acesso ao NAS são seus.
6. Só pare no que é da pessoa: merge, o login, `sudo` neste desktop e tudo na VPS (o login não a cobre).
7. Mudança em acesso, rede, segredo, backup, deploy ou aparelho atualiza o controle de segurança da
   instância (`instance/security/`, privado). Ele nunca vem para este repositório.

## Pastas

| pasta | doc | o que é |
|---|---|---|
| `apps/` | [`docs/apps/apps.md`](docs/apps/apps.md) | apps com tela: um app por pasta, plataforma em subpasta (`android/`, `linux/`) |
| `services/` | [`docs/services/services.md`](docs/services/services.md) | serviços da casa, `services/<local>/<stack>/` |
| `ansible/` | [`docs/ansible/ansible.md`](docs/ansible/ansible.md) | playbooks e roles; `files/` guarda a config das máquinas |
| `tools/` | [`docs/tools/tools.md`](docs/tools/tools.md) | ferramentas e scripts avulsos, um assunto por pasta |
| `dotfiles/` | [`docs/dotfiles/dotfiles.md`](docs/dotfiles/dotfiles.md) | o ambiente do desktop; `home/` espelha o `$HOME` |
| `brand/` | [`docs/brand/brand.md`](docs/brand/brand.md) | dado da marca: tokens, símbolo, ícones e markdown; o código gerador mora em `apps/brand-generator/` |
| `deps/` | [`docs/deps.md`](docs/deps.md) | dependências por ecossistema: Arch, Python e pins |

## Documentos de base

- [`SECURITY.md`](SECURITY.md): modelo de ameaça e invariantes em detalhe; o resumo está no `ARCH.md`.
- [`docs/glossary.md`](docs/glossary.md): glossário em linguagem simples.
- [`docs/development.md`](docs/development.md): padrão por linguagem, `make lint` e adoção de
  linguagem nova.
- [`docs/dotfiles/pkg/recommended-apps.md`](docs/dotfiles/pkg/recommended-apps.md): apps que compõem o
  desktop e o celular.
- [`brand/identity/readme.md`](brand/identity/readme.md): fonte única da marca própria.

## Git, remote e deploy

- O repo de definição é o estado da rede; o merge é da pessoa. A instância (`instance/`) é privada, tem repo
  próprio no NAS e guarda só o dado individual.
- O que é útil mas não é definição da rede mora em extensão declarada pela instância, com o clone em `extras/`.
- Deploy: `redemoinho deploy <host>` (`nas`, `vps`, `desktop`); `--check` mostra o que muda antes de
  aplicar. O desktop é a única máquina que clona repo.
- Remover tem dois sentidos: parar de usar (o código fica) ou apagar do repositório (sai do git e do
  histórico). A sessão pergunta qual antes de agir.

## Desenvolvimento

Na raiz do repo, instale uma vez as dependências de sistema de [`deps/arch/core.txt`](deps/arch/core.txt):

```sh
make deps
make deps-ansible
```

O `make deps` instala com `pacman` só se já for root; fora disso, imprime o comando e não eleva
privilégio. O `make deps-ansible` instala as coleções do Galaxy declaradas em
[`ansible/requirements.yml`](ansible/requirements.yml); sem elas o deploy para no role `secrets`.
Depois, a mesma sequência que a CI roda:

```sh
make lint      # ruff + shellcheck + mypy (pula ferramenta ausente)
make test      # todas as suítes (ou make test-<pasta>)
make check     # make secrets + make test
make secrets   # gitleaks no histórico + pii-scan no modo gate
make apks      # os APKs da suíte + iconpack em dist/
```

`make -n test` mostra o que rodaria, sem executar.

## Publicar pela sessão de IA

A sessão envia branch e abre PR por um binário de dono `root`, que ela não altera. Ele sai de uma release
montada pelo GitHub a partir da `main`; o merge e a tag são seus. Instale uma versão fixa (Linux x86_64):

```sh
VERSAO=publish-v1
curl -fsSL "https://raw.githubusercontent.com/autonomia-tecnologica/redemoinho/$VERSAO/tools/desktop/redemoinho-cli/publish/install.sh" -o install.sh
less install.sh
sh install.sh "$VERSAO"
```

Em uma linha, sem ler o script antes: `curl -fsSL <mesmo endereço> | sh -s -- "$VERSAO"`. O SHA256 pega
download corrompido ou binário trocado, mas não protege de quem controla o repositório, que trocaria os
dois. O script mostra a sua `instance/publish.yaml`, pede confirmação e usa `sudo` só para instalar.

## Licença

- Código: [MIT](LICENSE), copyright dos autores do redemoinho.
- Conteúdo (documentação e textos): [CC BY 4.0](LICENSE-CONTENT).
- A marca (símbolo, ícones e nome) é reservada; o uso por terceiro exige autorização.
- Aviso: quase todo o conteúdo é gerado por IA; a revisão é da pessoa, por exceção.
