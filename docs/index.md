# Documentação do Redemoinho

Este índice reúne a documentação escrita para pessoas. As decisões canônicas ficam nos registros
JSONL em `decisions/data/`; o `ARCH.md` da raiz explica o formato e o fluxo desses registros.

Este é o índice da documentação. Tudo que descreve uma camada, um host, um serviço ou uma ferramenta
mora em `docs/`; o código e os artefatos continuam na pasta da camada. A árvore abaixo é navegável
sem abrir arquivo por arquivo.

## Entrada do projeto

- `MANIFESTO.md` (na raiz, só o dono edita): a pedra fundamental de onde derivam o `ARCH.md`, o
  `README.md` e o resto de `docs/`; em dúvida sobre o porquê de uma regra, ele é a referência.
- [`README.md`](../README.md): o que é o Redemoinho, como rodar os testes e onde cada coisa mora.
- [`ARCH.md`](../ARCH.md): formato e fluxo das decisões canônicas em JSONL.
- [`architecture.md`](architecture.md): mapa descritivo do repo.
- [`development.md`](development.md): padrão por linguagem, `make lint` e a regra de adoção de linguagem nova.
- [`linux-ide.md`](linux-ide.md): o desktop como IDE no SO (Sway, Waybar, bandeja, navegador e terminal como superfície).
- [`SECURITY.md`](../SECURITY.md): modelo de ameaça, invariantes e o que o gerador recusa.
- [`glossary.md`](glossary.md): glossário em linguagem simples de tudo que o repo usa (ferramentas, máquinas, serviços e conceitos).

## Camadas

| camada | documentação | índice |
|---|---|---|
| `apps/` | [`apps/apps.md`](apps/apps.md) | [`docs/apps/apps.md`](apps/apps.md) |
| `brand/` | [`brand/brand.md`](brand/brand.md) | [`docs/brand/brand.md`](brand/brand.md) |
| `services/` | [`services/services.md`](services/services.md) | [`docs/services/services.md`](services/services.md) |
| `hosts/` | [`hosts/hosts.md`](hosts/hosts.md) | [`docs/hosts/hosts.md`](hosts/hosts.md) |
| `tools/` | [`tools/tools.md`](tools/tools.md) | [`docs/tools/tools.md`](tools/tools.md) |
| `ansible/` | [`ansible/ansible.md`](ansible/ansible.md) | [`docs/ansible/ansible.md`](ansible/ansible.md) |
| `dotfiles/` | [`dotfiles/dotfiles.md`](dotfiles/dotfiles.md) | [`docs/dotfiles/dotfiles.md`](dotfiles/dotfiles.md) |
| `workshop/` | [`workshop/workshop.md`](workshop/workshop.md) | [`docs/workshop/workshop.md`](workshop/workshop.md) |
| `deps/` | (sem ficha) | [`docs/deps.md`](deps.md) |

### Detalhe por assunto

- **apps**: [`crossing`](apps/crossing.md), [`panel`](apps/panel.md).
- **brand**: [`design`](brand/design.md), [`rules`](brand/rules.md), [`icons`](brand/icons.md),
  [`desktop`](brand/desktop/desktop.md), [`herdr`](brand/herdr.md),
  [`services`](brand/services.md), [`desktop/fuzz`](brand/desktop/fuzz.md).
- **services**: [`adguard`](services/adguard.md), [`backup`](services/backup.md),
  [`beszel`](services/beszel.md), [`caddy`](services/caddy.md),
  [`cups`](services/cups.md), [`languagetool`](services/languagetool.md),
  [`netmap`](services/netmap.md), [`ntfy`](services/ntfy.md),
  [`radicale`](services/radicale.md), [`syncthing`](services/syncthing.md),
  [`uptime-kuma`](services/uptime-kuma.md), [`vaultwarden`](services/vaultwarden.md).
- **hosts**: [`vps`](hosts/vps.md), [`desktop`](hosts/desktop.md),
  [`nas`](hosts/nas.md).
  - vps: [`host`](hosts/vps/host.md),
    [`host/apps`](hosts/vps/host/apps.md),
    [`host/panel`](hosts/vps/host/panel.md),
    [`scripts`](hosts/vps/scripts.md).
- **tools**: [`waydroid-helper`](tools/waydroid-helper.md),
  [`atchi`](tools/atchi/atchi.md), [`redemoinho-cli`](tools/redemoinho-cli/redemoinho-cli.md),
  [`desktop-vm`](tools/desktop-vm.md), [`panel-enroll`](tools/panel-enroll.md).
- **dotfiles**: [`dotfiles`](dotfiles/dotfiles.md), [`pkg/recommended-apps`](dotfiles/pkg/recommended-apps.md).
- **workshop**: [`electronics`](workshop/electronics.md), [`soldering`](workshop/soldering.md).

## Harness

Os documentos do harness servem como material de referência para pessoas. As regras canônicas
estão nos registros JSONL; o mecanismo determinístico fica em `tools/redemoinho-cli/security/`.

- [`readme.md`](harness/readme.md): índice dessa documentação.
- [`arch-format.md`](harness/arch-format.md): formato do mapa descritivo em `architecture.md`.
- [`choke-point.md`](harness/choke-point.md): descrição de donos de efeitos.
- [`enforced.yaml`](harness/enforced.yaml): configuração de mecanismos de aplicação.
- [`origin.md`](harness/origin.md): contexto de origem dos registros.
- [`rules/`](harness/rules/): material de referência por assunto.

## i18n

O texto ao usuário é separado da lógica. Hoje só pt-BR é gerado; as traduções entram depois, geradas
por IA, sem tocar a lógica.

- `tools/redemoinho-cli/i18n/pt-BR.json`: textos da CLI `redemoinho`; outro locale entra como arquivo novo.

## Dependências

- [`deps`](deps.md): dependências por assunto (testes/CI, Python, APK Android e cofre/scan).
