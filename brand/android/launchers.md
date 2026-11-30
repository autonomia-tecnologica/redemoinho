# Launcher Android: a escolha ()

O launcher é o da **tela inicial do Android**, não o menu do Sway. A escolha está fechada: o
launcher oficial é o **Kvaesitso** (decisão do Fulano Exemplo, 30/11/2026; é o que ele usa no A17).

## Decisão

**Kvaesitso**, FOSS (GPL-3.0-or-later, F-Droid), instalado como app normal, sem root e sem
Shizuku. Ele lê o pacote ADW (`appfilter.xml`, `drawable.xml`) e aceita o filtro
`app.lawnchair.icons.THEMED_ICON`; com esse filtro o pacote declara suporte a ícones temáticos e
o launcher pinta a camada `monochrome` com a cor do sistema.

O Lawnicons continua como pacote de apoio para os apps de terceiro; o pacote Redemoinho
cobre os três apps da suíte e os serviços da casa. Não há fork do Lawnicons.

## Tela principal mínima

Contrato documentado, não configuração versionada do Kvaesitso:

- busca;
- favoritos com `apps`, `alertas` e `lauda`;
- app drawer para todo o resto;
- sem widget de terceiro, sem página cheia, sem grade fixa de ícones e sem dock.

O Kvaesitso já entrega a busca e o app drawer; os favoritos são o recurso **Favorites** do próprio
launcher. O relógio pode ficar no estilo vazio. A configuração fica no aparelho e não vira fonte de
token nem arquivo do repositório.

## Contrato

- app FOSS, sem root; instalação normal no aparelho (F-Droid/IzzyOnDroid/Obtainium).
- lê pacote de ícones no formato padrão (`appfilter.xml`, `drawable.xml`, `iconpack.xml`).
- suporta **ícone temático/monocromático** (o chapado que o sistema pinta) ou, no mínimo, ícone
  de pacote colorido.
- não exige launcher fechado, widget fechado, módulo Magisk ou escrita em `/system`.
- consome o papel de parede e o tema escuro da Redemoinho.
- a fonte de verdade continua em `brand/tokens.json` e `brand/ICONS.md`.

## Candidatos (histórico)

| launcher | licença/estado | ícone de pacote | temático/monochrome | situação |
|---|---|---|---|---|
| **Kvaesitso** | GPL-3.0-or-later (F-Droid) | sim | sim (Lawnicons/Arcticons) | **escolhido**; busca global e tela mínima |
| Lawnchair | FOSS | sim | sim, com Lawnicons | não escolhido |
| Neo Launcher | FOSS (confirmar licença) | sim | verificar | não escolhido |
| Shade Launcher | FOSS (confirmar licença) | verificar | verificar | não escolhido |
| Nova / Niagara / Smart | fechado | — | — | fora da regra FOSS |

O **Lawnicons** é um pacote de ícones Apache-2.0, monocromático e de marca, compatível com vários
launchers; ele cobre a maior parte dos apps de terceiro. O pacote Redemoinho entra só para o que
faltar e para os apps nossos.

## O que testar no aparelho

O pacote e o APK são gerados e conferidos headless; o que falta é a validação visual no A17:

1. aplicar o pacote Redemoinho (e o Lawnicons, se o launcher permitir mais de um) e ver os
   ícones coloridos no tema escuro;
2. ligar "ícones temáticos" e conferir que a cor segue o sistema;
3. abrir os três apps da suíte (`apps`, `alertas`, `lauda`) com o pacote Redemoinho por cima;
4. conferir o papel de parede 1080×2400 e a legibilidade no escuro;
5. deixar a tela principal com busca e Favorites, sem widget de terceiro;
6. desinstalar o launcher e voltar ao padrão sem resíduo.

## O que não fazer

- Usar fonte/ícone de pacote fechado.
- Pedir root ou Shizuku só para aplicar ícone.
- Chamar o menu do Sway de "launcher" neste contexto.
- Versionar a configuração da tela principal do Kvaesitso: ela é do aparelho.
