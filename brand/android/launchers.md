# Launcher Android: a escolha ()

O launcher é o da **tela inicial do Android**, não o menu do Sway. A escolha está em aberto; este
documento fixa o contrato e os candidatos FOSS.

## Contrato

- app FOSS, sem root; instalação normal no aparelho (ou Obtainium/IzzyOnDroid/F-Droid).
- lê pacote de ícones no formato padrão (`appfilter.xml`, `drawable.xml`, `iconpack.xml`).
- suporta **ícone temático/monocromático** (o chapado que o sistema pinta) ou, no mínimo, ícone
  de pacote colorido.
- não exige launcher fechado, widget fechado, módulo Magisk ou escrita em `/system`.
- consome o papel de parede e o tema escuro da Redemoinho.
- a fonte de verdade continua em `brand/tokens.json` e `brand/ICONS.md`.

## Candidatos

| launcher | licença/estado | ícone de pacote | temático/monochrome | observação |
|---|---|---|---|---|
| **Lawnchair** | FOSS (projeto aberto) | sim | sim, com Lawnicons | combina com o Lawnicons; é o candidato mais direto para "chapado que muda só a cor" |
| **Kvaesitso** | GPL-3.0-or-later (F-Droid) | sim | sim (Lawnicons/Arcticons) | busca global; documenta o filtro `app.lawnchair.icons.THEMED_ICON` |
| **Neo Launcher** | FOSS (confirmar licença) | sim | verificar | launcher de teclado/busca; suporta pacotes de terceiros |
| **Shade Launcher** | FOSS (confirmar licença) | verificar | verificar | simples; só entra se cobrir o contrato |
| Nova / Niagara / Smart | fechado | — | — | fora da regra FOSS |

O **Lawnicons** é um pacote de ícones Apache-2.0, monocromático e de marca, compatível com vários
launchers; ele cobre a maior parte dos apps e é a base natural. O pacote Redemoinho entra só para
o que faltar e para os apps nossos.

## Recomendação provisória

**Lawnchair + Lawnicons** (ou **Kvaesitso + Lawnicons**) — os dois leem o pacote e aceitam o modo
temático. A decisão é do Fulano Exemplo; o  fecha depois de testar no aparelho.

## O que testar antes de fechar

1. aplicar o Lawnicons e ver os ícones coloridos e os temáticos no tema escuro;
2. alternar o modo "ícones temáticos" e conferir que a cor segue o sistema;
3. abrir os três apps da suíte (`apps`, `alertas`, `lauda`) com o pacote Redemoinho por cima;
4. conferir o papel de parede 1080×2400 e a legibilidade no escuro;
5. desinstalar o launcher e voltar ao padrão sem resíduo.

## O que não fazer

- Criar um pacote Android antes de escolher o launcher; o formato e o suporte a monochrome variam.
- Usar fonte/ícone de pacote fechado.
- Pedir root ou Shizuku só para aplicar ícone.
- Chamar o menu do Sway de "launcher" neste contexto.
