# Identidade visual das duas marcas

Esta pasta é a fonte única da identidade visual das duas marcas próprias do projeto:

- **Autonomia Tecnológica (AT)**, a teoria;
- **Redemoinho**, a prática da teoria.

O `brand/` inteiro continua sendo o dado montante das superfícies visuais. O tema de interface
(`tokens.json`, ícones e artefatos) mora na raiz de `brand/`; esta pasta guarda a **marca**: símbolo,
assinatura horizontal, favicon, paleta e tipografia. O código que gera tema, ícones e prévias mora em
`apps/brand-generator/`. Quem desenha uma peça nova parte daqui, e não do PDF da apresentação nem da
pasta de Downloads.

## Como as duas conversam

As marcas usam a mesma construção:

1. **Disco cheio** como base do símbolo.
2. **Fita branca contínua** dentro do disco (as letras A/T na AT; a espiral de dois braços no
   Redemoinho).
3. **Palavra geométrica arredondada** ao lado, na mesma cor do disco.
4. **Cor chapada**; o degradê da apresentação antiga da AT não entra na marca principal.

O que muda é o matiz e o desenho da fita. A saturação e a luminosidade são as mesmas, então a
leitura é de irmãs, não de duas marcas sem relação.

| marca | cor | cor no escuro | símbolo | palavra |
|---|---|---|---|---|
| Autonomia Tecnológica | `#7C3AED` roxo | `#C4B5FD` | A + T entrelaçados | Bilmond, contornada |
| Redemoinho | `#2563EB` azul | `#93C5FD` | espiral de dois braços | Quicksand 600, contornada |

A paleta legível por máquina está em [`palette.json`](palette.json).

## Estrutura

| caminho | o que é |
|---|---|
| `autonomia/` | símbolo e assinatura da AT, a partir do vetor oficial; `source/logo-official.svg` é a referência |
| `autonomia/applications.py` | arte de aplicação da AT (avatar quadrado e wordmark) derivada do vetor oficial |
| `redemoinho/` | símbolo e assinatura do Redemoinho, gerados pela fórmula em `symbol.py`; `wordmark.py` é a palavra contornada |
| `typography/` | Quicksand (OFL), licença e o gerador da palavra contornada |
| `palette.json` | as duas paletas de marca, com o contraste medido |
| `preview.html` | folha de conferência das duas marcas em claro e escuro |

Cada marca tem `svg/` com os arquivos prontos para uso:

- `logo-horizontal.svg`: disco e palavra na cor da marca, para fundo claro.
- `logo-horizontal-dark.svg`: disco na cor da marca e palavra no tom claro, para fundo escuro.
- `symbol.svg`: só o disco, para avatar, favicon e marca d'água.
- `favicon.svg`: o mesmo disco, no tamanho de favicon.
- `symbol-mono.svg` (Redemoinho): só a fita, sem disco, para uma cor.

O Redemoinho também tem `icon-square.svg`: a demonstração da fórmula na placa quadrada 108×108. O
ícone de app usado pelos geradores continua sendo `brand/redemoinho.svg`; os dois usam os mesmos
parâmetros.

## Tipografia

A AT foi desenhada em **Bilmond** (Regular, Medium e Bold). Os arquivos completos da Bilmond não
foram entregues e não são redistribuíveis; a palavra da AT é mantida em **contornos** no vetor
oficial, que é a fonte da verdade. Nada nesta pasta depende de instalar Bilmond.

A família reprodutível da marca é **Quicksand** (SIL Open Font License 1.1), a mesma dos títulos do
site. O Redemoinho usa Quicksand 600 e a palavra é contornada em `redemoinho/wordmark.py`; o arquivo
da fonte fica em `typography/quicksand-variable.woff2` com a licença ao lado.

A escolha é deliberada: Bilmond e Quicksand são geométricas, arredondadas e de espírito próximo;
Quicksand é FOSS, versionável e não amarra a marca a uma licença de fonte comercial. A diferença
entre as duas palavras é documentada em `autonomia/readme.md` e `typography/readme.md`.

## O que é e o que não é marca de terceiro

Esta pasta só guarda marca própria. Os logos de aplicativos e serviços de terceiros continuam em
`services/upstream/` e `desktop/upstream/`, com licença, origem e checksum no manifesto; eles não
são identidade da Redemoinho nem da AT.

No status bar do desktop, as únicas logos de terceiro autorizadas são **terminal, Firefox, e-mail e
pasta**. O **Herdr** saiu do projeto e da barra; um cliente de mídia saiu do catálogo de ícones e de
serviços.

## Comandos

```sh
# gerar ou conferir a assinatura do Redemoinho a partir da fórmula
python3 apps/brand-generator/identity/redemoinho/make_logo.py
python3 apps/brand-generator/identity/redemoinho/make_logo.py --check

# gerar ou conferir a assinatura da AT a partir do vetor oficial
python3 apps/brand-generator/identity/autonomia/make_logo.py
python3 apps/brand-generator/identity/autonomia/make_logo.py --check

# gerar ou conferir a arte de aplicação da AT (PNG em brand/dist)
python3 apps/brand-generator/identity/autonomia/make_applications.py
python3 apps/brand-generator/identity/autonomia/make_applications.py --check

# regerar a palavra contornada do Redemoinho (precisa de python-fonttools)
python3 apps/brand-generator/identity/typography/make_wordmark.py
python3 apps/brand-generator/identity/typography/make_wordmark.py --check

# testes da identidade (os dois contratos juntos)
python3 -m unittest discover -s tests/brand/identity -p 'test_*.py'
```

Os arquivos de `svg/` são **fonte**, não saída descartável: ficam no git e o `--check` prova que a
fórmula ou o vetor oficial ainda os reproduz. Saída de release (PNG, ZIP, favicon rasterizado) vai
para `brand/dist/` ou para o destino que a pessoa escolher, nunca para o git.

## Regras de uso

- Não girar, deformar, recolorir fora da paleta, pôr em degradê, sombra ou contorno.
- Respiro mínimo de 1/4 da altura do símbolo em volta da assinatura.
- Em fundo claro, use a assinatura na cor da marca. Em fundo escuro, use a variante `-dark`.
- Uma cor de marca por peça; não misture roxo e azul na mesma assinatura.
- A marca é reservada ao dono; o código é MIT e o conteúdo é CC BY 4.0, mas a marca não é coberta
  por essas licenças.
