# android: a porta, e o launcher de verdade

Android é uma **porta** da identidade, não o desktop de referência. O desktop suportado é Sway +
Arch Linux; aqui ficam os apps da suíte e o **launcher da tela inicial** — que é o "launcher" do
pedido, e não o Rofi/Fuzzel do Sway (esse é só o menu de apps, em `../desktop/app-menu.md`).

## O que é o tema de launcher Android

- Launcher FOSS instalado como app normal, sem root.
- Pacote de ícones no formato que o launcher lê: `appfilter.xml` (mapa
  `ComponentInfo{pacote/classe}` → drawable), `drawable.xml` (índice), `iconpack.xml`
  (metadados) e, quando o launcher suporta, o filtro de ícone temático
  `app.lawnchair.icons.THEMED_ICON`.
- Ícone adaptativo 108: fundo, frente e camada `monochrome`; a camada monocromática é o que o
  sistema/launcher pinta (o "chapado que muda só a cor").
- Papel de parede `brand/dist/wallpapers/redemoinho-1080x2400.png`; tema escuro.

## Usar o que já existe

O **Lawnicons** é um pacote de ícones FOSS (Apache-2.0) de ícones monocromáticos de marca, feito
pelo time do Lawnchair e compatível com vários launchers; é exatamente o mecanismo "chapado que
muda só a cor, suportando logo". A regra:

1. se o app está no Lawnicons, usar o Lawnicons;
2. se não está, ou é app nosso, entra no **pacote Redemoinho** (nosso `appfilter.xml` +
   drawables), sem redesenhar logo de terceiro: usa o oficial e a silhueta quando o launcher
   permite tinta;
3. se o launcher não pinta, fica o ícone colorido oficial.

Isso evita manter centenas de ícones à mão e segue a regra de usar o mecanismo nativo onde ele
existe.

## Estado

- **Ainda não há gerador de pacote Android** nesta fatia; o launcher ainda não foi escolhido
  ().
- A grade, a placa e o `currentColor` são os mesmos de `../ICONS.md`; o Android muda a caixa segura
  e a camada `monochrome`.
- Os três apps da suíte (`apps`, `alertas`, `lauda`) já têm ícone adaptativo próprio.

## O que não entra

- Launcher fechado (Nova, Niagara, Smart Launcher) ou pacote de ícones fechado.
- Root, Shizuku obrigatório, módulo Magisk ou tema de sistema que exija escrever em `/system`.
- KWGT/KLWP ou qualquer widget fechado.
- Recolorir o logo oficial no ícone colorido; a tinta é só na camada `monochrome`.
- Confundir o launcher Android com o menu de apps do Sway.
