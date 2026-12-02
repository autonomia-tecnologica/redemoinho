# Documentação do Redemoinho

> **Nada aqui é automático.**
>
> Este repositório é documentação e código de um ambiente; o `HARNESS.md` é texto para orientar a
> LLM, não uma política que a LLM aplica sozinha. Se você baixou o repo para estudar a LLM, trate o
> harness como ponto de partida: leia, escolha o que faz sentido e ajuste ao seu ambiente. O conteúdo
> foi gerado com IA e revisado por uma pessoa.

Este é o índice da documentação. Tudo que descreve uma camada, um host, um serviço ou uma ferramenta
mora em `docs/`; o código e os artefatos continuam na pasta da camada. A árvore abaixo é navegável
sem abrir arquivo por arquivo.

## Entrada do projeto

- [`README.md`](../README.md): o que é o Redemoinho, como rodar os testes e onde cada coisa mora.
- [`ARCH.md`](../ARCH.md): contrato de desenho do repo (camadas, direção de dependência, donos de efeito).
- [`development.md`](development.md): padrão por linguagem, `make lint` e a regra de adoção de linguagem nova.
- [`linux-ide.md`](linux-ide.md): o desktop como IDE no SO (Sway, Waybar, bandeja, navegador e terminal como superfície).
- [`SECURITY.md`](../SECURITY.md): modelo de ameaça, invariantes e o que o gerador recusa.
- [`a lista de pendencias`](../a lista de pendencias): o único backlog do ambiente (gitignored).

## Camadas

| camada | ficha de arquitetura | índice |
|---|---|---|
| `apps/` | [`docs/apps/ARCH.md`](apps/ARCH.md) | [`docs/apps/README.md`](apps/README.md) |
| `brand/` | [`docs/brand/ARCH.md`](brand/ARCH.md) | [`docs/brand/README.md`](brand/README.md) |
| `services/` | [`docs/services/ARCH.md`](services/ARCH.md) | [`docs/services/README.md`](services/README.md) |
| `hosts/` | [`docs/hosts/ARCH.md`](hosts/ARCH.md) | [`docs/hosts/README.md`](hosts/README.md) |
| `tools/` | [`docs/tools/ARCH.md`](tools/ARCH.md) | [`docs/tools/README.md`](tools/README.md) |
| `dotfiles/` | [`docs/dotfiles/ARCH.md`](dotfiles/ARCH.md) | [`docs/dotfiles/README.md`](dotfiles/README.md) |
| `workshop/` | [`docs/workshop/ARCH.md`](workshop/ARCH.md) | [`docs/workshop/README.md`](workshop/README.md) |
| `deps/` | (sem ficha) | [`docs/deps/README.md`](deps/README.md) |

### Detalhe por assunto

- **apps**: [`alertas`](apps/alertas/README.md), [`apps`](apps/apps/README.md),
  [`crossing`](apps/crossing/README.md), [`lauda`](apps/lauda/README.md),
  [`painel`](apps/painel/README.md).
- **brand**: [`DESIGN`](brand/DESIGN.md), [`RULES`](brand/RULES.md), [`ICONS`](brand/ICONS.md),
  [`AGENTS`](brand/AGENTS.md), [`android`](brand/android/README.md),
  [`desktop`](brand/desktop/README.md), [`herdr`](brand/herdr/README.md),
  [`services`](brand/services/README.md), [`tests/fuzz`](brand/tests/fuzz/README.md).
- **services**: [`adguard`](services/adguard/README.md), [`backup`](services/backup/README.md),
  [`beszel`](services/beszel/README.md), [`caddy`](services/caddy/README.md),
  [`cups`](services/cups/README.md), [`languagetool`](services/languagetool/README.md),
  [`netmap`](services/netmap/README.md), [`ntfy`](services/ntfy/README.md),
  [`radicale`](services/radicale/README.md), [`syncthing`](services/syncthing/README.md),
  [`uptime-kuma`](services/uptime-kuma/README.md), [`vaultwarden`](services/vaultwarden/README.md),
  [`vm-vpn`](services/vm-vpn/README.md), [`vm-vpn/guest`](../services/vm-vpn/guest/README.md).
- **hosts**: [`vps`](hosts/vps/README.md), [`desktop`](hosts/desktop/README.md),
  [`nas`](hosts/nas/README.md).
  - vps: [`host`](hosts/vps/host/README.md),
    [`host/apps`](hosts/vps/host/apps/README.md),
    [`host/painel`](hosts/vps/host/painel/README.md),
    [`scripts`](hosts/vps/scripts/README.md).
- **tools**: [`ai-workspace`](tools/ai-workspace/README.md), [`waydroid-helper`](tools/waydroid-helper/README.md),
  [`atchi`](tools/atchi/README.md), [`cli`](tools/cli/README.md),
  [`desktop-vm`](../tools/desktop-vm/README.md), [`painel-enroll`](tools/painel-enroll/README.md).
- **dotfiles**: [`ARCH`](dotfiles/ARCH.md), [`pkg/recommended-apps`](dotfiles/pkg/recommended-apps.md).
- **workshop**: [`electronics`](workshop/electronics.md), [`soldering`](workshop/soldering.md).

## Harness

O harness é texto e declaração. O motor determinístico (gate, settings, allowlist) mora em
`tools/ai-workspace/security/`.

- [`HARNESS.md`](harness/HARNESS.md): o texto de regra enxuto, canônico, que entra em toda sessão.
- [`README.md`](harness/README.md): índice da pasta e o gatilho de leitura de cada regra.
- [`arch-format.md`](harness/arch-format.md): o piso do `ARCH.md`.
- [`choke-point.md`](harness/choke-point.md): dono único por efeito.
- [`enforced.yaml`](harness/enforced.yaml): a lista declarativa do que vira bloqueio de hook ou `deny`.
- [`ORIGEM.md`](harness/ORIGEM.md): a origem de cada regra, decisão por decisão.
- [`regras/`](harness/regras/): detalhe do que o `HARNESS.md` resume; comece pelo
  [`glossary`](harness/regras/glossary.md).

## i18n

O texto ao usuário é separado da lógica. Hoje só pt-BR é gerado; as traduções entram depois, geradas
por IA, sem tocar a lógica.

- [`HELP.pt-BR.md`](tools/ai-workspace/i18n/HELP.pt-BR.md): ajuda do workspace.
- [`i18n/`](tools/ai-workspace/i18n/): pasta das traduções do workspace.

## Dependências

- [`deps/README.md`](deps/README.md): dependências por assunto (testes/CI, Python, APK Android e cofre/scan).
