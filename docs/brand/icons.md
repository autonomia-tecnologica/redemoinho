# Estrutura de ícones da Redemoinho

Uma grade, quatro classes de ícone e um contrato por plataforma. A regra que resolve tudo:
**onde a plataforma sabe pintar (mudar só a cor), usamos o mecanismo nativo; onde não sabe,
entregamos o ícone colorido e não inventamos tinta.**

## As quatro classes

| classe | desenho | cor | tamanho | fonte |
|---|---|---|---|---|
| **próprio** | símbolo/glifo nosso (espiral, sino) | navy/moon | 108, traço 7 | `brand/redemoinho.svg`, `apps/brand-generator/apps/`, `brand/services/own/` |
| **terceiro colorido** | logo oficial do app, vetorial | cor original | tela 108, placa navy, logo em caixa 72 | SVG oficial instalado (`hicolor`), `brand/desktop/upstream/` ou `brand/services/upstream/` |
| **chapado/tintável** | silhueta ou `-symbolic` | `currentColor` | 16/24/108, sem placa | `symbolic/` nosso, `-symbolic` oficial ou derive opt-in |
| **interface** | lupa, seta, link externo | `currentColor` | viewBox 24, traço 2, sem fill | `brand/ui/` |

O ícone colorido é o principal. O chapado é o modo secundário que a plataforma pinta (GTK, Android
themed icon, CSS mask).

## Por plataforma

| plataforma | ícone colorido | chapado/tinta | como |
|---|---|---|---|
| Sway / Waybar / menu do Sway | tema XDG `Redemoinho` | Waybar pinta glifo de fonte por `color`; nwg-menu não pinta SVG | `apps/brand-generator/desktop/make_icon_theme.py`; o menu do Sway é `docs/brand/desktop/app-menu.md` |
| GTK 3/4 | `scalable/apps` | `-symbolic` + `currentColor` | `symbolic/apps/<id>-symbolic.svg` |
| Android | ícone adaptativo 108 (fundo, frente) | não se aplica | `apps/brand-generator/apps/make_icons.py` para os apps |
| Web/PWA/portal | SVG estático | `mask-image` + `background: currentColor` | `brand/ui/` e CSS |
| Papel de parede | SVG da marca, glow/opacidade | não se aplica | `apps/brand-generator/desktop/make_wallpaper.py` |

Onde não há mecanismo (nwg-menu mostra o SVG colorido), fica o colorido. Não se cria um "chapado"
que o menu não aplica.

## A grade

- Tela 108 × 108; placa navy `#10304b`, quadrada, sem canto arredondado (o sistema arredonda).
- Ícone nosso: traço 7, zona segura de raio 33 no centro (54, 54), máximo, não alvo; só
  navy/moon. No adaptativo o glifo usa o fator `72/108` em torno de (54, 54) para ocupar a mesma
  fração visível da tela de apps; o portal e a notificação continuam com o SVG inteiro.
- Terceiro colorido: logo dentro de 72 × 72, centralizado, sem recoloração; no adaptativo o logo
  recebe o mesmo fator `72/108` (a janela visível é 72 de 108).
- Interface: viewBox 24, traço 2, `currentColor`, `fill="none"`, pontas/juntas redondas.
- PNG/ICO/mipmap saem sempre do SVG; nunca são fonte.

## Origem e procedência

- `brand/desktop/icons.json` é o manifesto: id (= nome do ícone no `.desktop`), rótulo, tipo
  (`own`/`system`/`upstream`), licença, origem, modo `symbolic` e, quando houver,
  `symbolic_path`.
- `brand/desktop/upstream/` guarda logo oficial versionado quando o pacote não instala o SVG; a entrada
  `upstream` exige `sha256` e o gerador recusa hash diferente.
- `desktop/symbolic/` guarda o símbolo chapado desenhado por nós para app sem `-symbolic` oficial.
- `manifest.json` (`services.items`) classifica os 8 serviços do núcleo: `own`, `upstream` (com
  `license`, `origin` e `sha256`) ou `pending` (sem logo oficial vetorial, com placeholder nosso).
- `desktop/NOTICE.md` resume marcas e licenças; a marca continua do dono.
- Nada de Papirus/Breeze como fonte: são restyle de terceiro. O oficial é o `hicolor` do pacote ou
  o arquivo versionado com origem.

## Comandos

```sh
make -C apps/brand-generator generate              # temas + ícones + pacote Android + papel de parede
make -C apps/brand-generator check                 # confere e roda os testes
make -C apps/brand-generator install-icons         # instala em ~/.local/share/icons (userland)
python3 apps/brand-generator/desktop/make_icon_theme.py --no-symbolic
python3 apps/brand-generator/desktop/make_icon_theme.py --only firefox
```

## O que não passa

- Raster como fonte, logo redesenhado, logo recolorido no colorido.
- Chapado derivado de logo cheio sem `"symbolic": "derive"` explícito.
- Ícone de app de terceiro copiado de tema de terceiro (Papirus/Breeze) no lugar do oficial.
- `sudo`, `/usr` ou `/etc` como destino; segredo; URL remota no SVG.
- Emoji no lugar de ícone.

## Itens abertos

- **192**: os 8 serviços do núcleo classificados; terceiro com logo oficial em `brand/services/upstream/`
  (origem/licença/sha256 no `manifest.json`), próprio em `brand/services/own/` e pendente com placeholder.
- **193**: emulador Windows/macOS (futuro).
- **194**: fuzzing/checksums do parser e dos logos.
- O menu do Sway (nwg-menu) não é o launcher Android; ele já consome o tema XDG.
