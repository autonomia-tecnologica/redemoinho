# Documentação do Redemoinho

> **Nada aqui é automático.**
>
> Este repositório é documentação e código de um ambiente; o `HARNESS.md` é texto para orientar a
> LLM, não uma política que a LLM aplica sozinha. Se você baixou o repo para estudar a LLM, trate o
> harness como ponto de partida: leia, escolha o que faz sentido e ajuste ao seu ambiente. Quase todo
> o conteúdo é gerado por IA; segurança e arquitetura são decididas pela pessoa, e o resto ela revisa
> por exceção.

Este é o índice da documentação. Tudo que descreve uma camada, um host, um serviço ou uma ferramenta
mora em `docs/`; o código e os artefatos continuam na pasta da camada. A árvore abaixo é navegável
sem abrir arquivo por arquivo.

## Entrada do projeto

- `MANIFESTO.md` (na raiz, só o dono edita): a pedra fundamental de onde derivam o `ARCH.md`, o
  `README.md` e o resto de `docs/`; em dúvida sobre o porquê de uma regra, ele é a referência.
- [`README.md`](../README.md): o que é o Redemoinho, como rodar os testes e onde cada coisa mora.
- [`ARCH.md`](../ARCH.md): contrato de desenho do repo (camadas, direção de dependência, donos de efeito).
- [`development.md`](development.md): padrão por linguagem, `make lint` e a regra de adoção de linguagem nova.
- [`linux-ide.md`](linux-ide.md): o desktop como IDE no SO (Sway, Waybar, bandeja, navegador e terminal como superfície).
- [`SECURITY.md`](../SECURITY.md): modelo de ameaça, invariantes e o que o gerador recusa.
- [`glossario.md`](glossario.md): glossário em linguagem simples de tudo que o repo usa (ferramentas, máquinas, serviços e conceitos).

## Camadas

| camada | ficha de arquitetura | índice |
|---|---|---|
| `apps/` | [`docs/apps/ARCH.md`](apps/ARCH.md) | [`docs/apps/apps.md`](apps/apps.md) |
| `brand/` | [`docs/brand/ARCH.md`](brand/ARCH.md) | [`docs/brand/brand.md`](brand/brand.md) |
| `services/` | [`docs/services/ARCH.md`](services/ARCH.md) | [`docs/services/services.md`](services/services.md) |
| `hosts/` | [`docs/hosts/ARCH.md`](hosts/ARCH.md) | [`docs/hosts/hosts.md`](hosts/hosts.md) |
| `tools/` | [`docs/tools/ARCH.md`](tools/ARCH.md) | [`docs/tools/tools.md`](tools/tools.md) |
| `ansible/` | [`docs/ansible/ARCH.md`](ansible/ARCH.md) | [`docs/ansible/ansible.md`](ansible/ansible.md) |
| `dotfiles/` | [`docs/dotfiles/ARCH.md`](dotfiles/ARCH.md) | [`docs/dotfiles/dotfiles.md`](dotfiles/dotfiles.md) |
| `workshop/` | [`docs/workshop/ARCH.md`](workshop/ARCH.md) | [`docs/workshop/workshop.md`](workshop/workshop.md) |
| `deps/` | (sem ficha) | [`docs/deps.md`](deps.md) |

### Detalhe por assunto

- **apps**: [`alertas`](apps/alertas.md), [`apps`](apps/apps/apps.md),
  [`crossing`](apps/crossing.md), [`painel`](apps/painel.md).
- **brand**: [`DESIGN`](brand/DESIGN.md), [`RULES`](brand/RULES.md), [`ICONS`](brand/ICONS.md),
  [`AGENTS`](brand/AGENTS.md), [`android`](brand/android/android.md),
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
    [`host/painel`](hosts/vps/host/painel.md),
    [`scripts`](hosts/vps/scripts.md).
- **tools**: [`waydroid-helper`](tools/waydroid-helper.md),
  [`atchi`](tools/atchi/atchi.md), [`redemoinho-cli`](tools/redemoinho-cli/redemoinho-cli.md),
  [`desktop-vm`](tools/desktop-vm.md), [`painel-enroll`](tools/painel-enroll.md).
- **dotfiles**: [`ARCH`](dotfiles/ARCH.md), [`pkg/recommended-apps`](dotfiles/pkg/recommended-apps.md).
- **workshop**: [`electronics`](workshop/electronics.md), [`soldering`](workshop/soldering.md).

## Harness

O harness é texto e declaração. O motor determinístico (gate, settings, allowlist) mora em
`tools/redemoinho-cli/security/`.

- [`HARNESS.md`](harness/HARNESS.md): o texto de regra enxuto, canônico, que entra em toda sessão.
- [`harness.md`](harness/harness.md): índice da pasta e o gatilho de leitura de cada regra.
- [`arch-format.md`](harness/arch-format.md): o piso do `ARCH.md`.
- [`choke-point.md`](harness/choke-point.md): dono único por efeito.
- [`enforced.yaml`](harness/enforced.yaml): a lista declarativa do que vira bloqueio de hook ou `deny`.
- [`ORIGEM.md`](harness/ORIGEM.md): a origem de cada regra, decisão por decisão.
- [`regras/`](harness/regras/): detalhe do que o `HARNESS.md` resume; comece pelo
  [`glossary`](harness/regras/glossary.md).

## i18n

O texto ao usuário é separado da lógica. Hoje só pt-BR é gerado; as traduções entram depois, geradas
por IA, sem tocar a lógica.

- `tools/redemoinho-cli/i18n/pt-BR.json`: textos da CLI `redemoinho`; outro locale entra como arquivo novo.

## Dependências

- [`deps`](deps.md): dependências por assunto (testes/CI, Python, APK Android e cofre/scan).
