# Estrutura de ícones da Redemoinho

Uma grade, quatro classes de ícone e um contrato por plataforma. A regra que resolve tudo:
**onde a plataforma sabe pintar (mudar só a cor), usamos o mecanismo nativo; onde não sabe,
entregamos o ícone colorido e não inventamos tinta.**

## As quatro classes

| classe | desenho | cor | tamanho | fonte |
|---|---|---|---|---|
| **próprio** | símbolo/glifo nosso (espiral, sino, visualizador) | navy/moon | 108, traço 7 | `brand/redemoinho.svg`, `brand/apps/`, `brand/services/own/` |
| **terceiro colorido** | logo oficial do app, vetorial | cor original | tela 108, placa navy, logo em caixa 72 | SVG oficial instalado (`hicolor`), `desktop/upstream/` ou `services/upstream/` |
| **chapado/tintável** | silhueta ou `-symbolic` | `currentColor` | 16/24/108, sem placa | `symbolic/` nosso, `-symbolic` oficial ou derive opt-in |
| **interface** | lupa, seta, link externo | `currentColor` | viewBox 24, traço 2, sem fill | `brand/ui/` |

O ícone colorido é o principal. O chapado é o modo secundário que a plataforma pinta (GTK, Android
themed icon, CSS mask).

## Por plataforma

| plataforma | ícone colorido | chapado/tinta | como |
|---|---|---|---|
| Sway / Waybar / menu do Sway | tema XDG `Redemoinho` | Waybar pinta glifo de fonte por `color`; Rofi/Fuzzel não pintam SVG | `make_icon_theme.py`; o menu do Sway é `desktop/app-menu.md` |
| GTK 3/4 | `scalable/apps` | `-symbolic` + `currentColor` | `symbolic/apps/<id>-symbolic.svg` |
| Android | ícone adaptativo 108 (fundo, frente, monochrome) | camada `monochrome` que o **Kvaesitso** pinta | `make_icons.py` para os apps; `make_android_iconpack.py` gera o pacote (Lawnicons para terceiros) |
| Web/PWA/portal | SVG estático | `mask-image` + `background: currentColor` | `brand/ui/` e CSS |
| Papel de parede | SVG da marca, glow/opacidade | não se aplica | `make_wallpaper.py` |

Onde não há mecanismo (Rofi/Fuzzel mostram o SVG colorido; um launcher Android sem tema mostra o
colorido), fica o colorido. Não se cria um "chapado" que o menu ou o launcher não aplica.

## Pacote Android (Kvaesitso)

O launcher da tela inicial é o **Kvaesitso** (). O pacote fica em
`brand/android/iconpack/` e é gerado por `brand/make_android_iconpack.py` no formato ADW:

- `appfilter.xml` mapeia o `ComponentInfo` dos três apps da suíte para o drawable;
- `drawable.xml` e `iconpack.xml` listam todos os ícones para a escolha manual;
- cada ícone é adaptativo: fundo navy, frente colorida e `<monochrome>` branca;
- o modo temático do Kvaesitso pinta a `monochrome` com a cor do sistema.

A fonte é a mesma: `brand/apps/`, `brand/services/own/` e `brand/redemoinho.svg`; o Lauda tem a
transcrição vetorial do próprio ícone em `brand/android/iconpack/sources/lauda.svg`. A frente
preserva o desenho; o detalhe navy que era vazado na placa não vira tinta no monocromático (é
negativo, não cor). O pacote cobre a suíte, o Visualizador e os dois placeholders pendentes; o
logo oficial de terceiro com gradiente/`use` não entra no conversor de VectorDrawable ().
O Lawnicons continua como pacote de terceiro para o que ele cobre.

## A grade

- Tela 108 × 108; placa navy `#10304b`, quadrada, sem canto arredondado (o sistema arredonda).
- Ícone nosso: traço 7, zona segura de raio 33 no centro (54, 54), máximo, não alvo; só
  navy/moon. No adaptativo o glifo usa o fator `72/108` em torno de (54, 54) para ocupar a mesma
  fração visível da tela de apps; o portal e a notificação continuam com o SVG inteiro.
- Terceiro colorido: logo dentro de 72 × 72, centralizado, sem recoloração; no adaptativo o logo
  recebe o mesmo fator `72/108` (a janela visível é 72 de 108). Exceção: o Lauda, cuja haste desce
  até a borda de propósito.
- Interface: viewBox 24, traço 2, `currentColor`, `fill="none"`, pontas/juntas redondas.
- PNG/ICO/mipmap saem sempre do SVG; nunca são fonte.

## Origem e procedência

- `desktop/icons.json` é o manifesto: id (= nome do ícone no `.desktop`), rótulo, tipo
  (`own`/`system`/`upstream`), licença, origem, modo `symbolic` e, quando houver,
  `symbolic_path`.
- `desktop/upstream/` guarda logo oficial versionado quando o pacote não instala o SVG; a entrada
  `upstream` exige `sha256` e o gerador recusa hash diferente.
- `desktop/symbolic/` guarda o símbolo chapado desenhado por nós para app sem `-symbolic` oficial.
- `manifest.json` (`services.items`) classifica os 17 serviços da casa: `own`, `upstream` (com
  `license`, `origin` e `sha256`) ou `pending` (sem logo oficial vetorial, com placeholder nosso).
- `desktop/NOTICE.md` resume marcas e licenças; a marca continua do dono.
- Nada de Papirus/Breeze como fonte: são restyle de terceiro. O oficial é o `hicolor` do pacote ou
  o arquivo versionado com origem.

## Comandos

```sh
make -C brand generate              # temas + ícones + pacote Android + papel de parede
make -C brand check                 # confere e roda os testes
make -C brand install-icons         # instala em ~/.local/share/icons (userland)
python3 brand/make_icon_theme.py --no-symbolic
python3 brand/make_icon_theme.py --only firefox
python3 brand/make_android_iconpack.py --check
python3 brand/make_android_iconpack.py --apk --sdk "$ANDROID_SDK_ROOT"
```

## O que não passa

- Raster como fonte, logo redesenhado, logo recolorido no colorido.
- Chapado derivado de logo cheio sem `"symbolic": "derive"` explícito.
- Ícone de app de terceiro copiado de tema de terceiro (Papirus/Breeze) no lugar do oficial.
- `sudo`, `/usr` ou `/etc` como destino; segredo; URL remota no SVG.
- Emoji no lugar de ícone.

## Onde isto está no backlog

- **191**: **Kvaesitso** escolhido; pacote em `brand/android/iconpack/` e APK separado
  (`make_android_iconpack.py`), com validação no aparelho pendente.
- **192**: os 17 serviços classificados; terceiro com logo oficial em `services/upstream/`
  (origem/licença/sha256 no `manifest.json`), próprio em `services/own/` e pendente com placeholder.
- **193**: emulador Windows/macOS (futuro).
- **194**: fuzzing/checksums do parser e dos logos.
- O menu do Sway (Rofi/Fuzzel) não é o launcher Android; ele já consome o tema XDG.
