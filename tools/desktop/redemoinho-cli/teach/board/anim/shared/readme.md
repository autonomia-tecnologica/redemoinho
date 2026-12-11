# shared — assets glTF 2.0

Assets binários usados pelo player de animação (`anim:hand`, `anim:table`).

## `card.glb`

Carta padrão, glTF 2.0 binário, Y para cima, centrada na origem.

| eixo | medida | uso |
| --- | --- | --- |
| X | 0.63 | largura |
| Y | 0.035 | espessura |
| Z | 0.88 | altura |

- Nó raiz: `card`
- Malha: `card_mesh` (três primitives, uma por material)
- Materiais:
  - `card_face` — face +Y (topo); é a que recebe a `CanvasTexture` em runtime.
  - `card_back` — face −Y (fundo).
  - `card_edge` — as quatro laterais.
- UVs da `card_face`: 0..1 nos dois eixos; `u` acompanha +X e `v` acompanha +Z.
- Cores base claras (PBR metálico 0, glTF em linear): `card_face` `#EDE9FE`, `card_back` `#7C3AED`,
  `card_edge` `#DDD6FE`. O runtime sobrescreve cor/textura por material,
  localizando os materiais pelo nome acima.

## `clip-test.glb`

Carta pequena só para validar o modo `clip` do player.

- Nós: `clip_test_root` → `test_card` (malha `test_card_mesh`, material `test_card_face`).
- Clipe: `test_clip`, 2 s, duas tracks no nó `test_card`:
  - `translation`: (0,0,0) → (0,0.2,0) → (0,0,0)
  - `rotation`: identidade → 90° → 180° em Y
- Dimensões da caixa: 0.20 × 0.02 × 0.30 (X × Y × Z).

## Regenerar

Sem dependências além de Python 3; o script escreve o JSON glTF e o buffer binário
diretamente e empacota em GLB.

```sh
cd tools/desktop/redemoinho-cli/teach/board/anim
python3 shared/generate-assets.py
```

Validação:

```sh
assimp info shared/card.glb
assimp info shared/clip-test.glb
```

`card.glb` deve mostrar 1 nó, 3 materiais (`card_face`, `card_back`, `card_edge`) e
24 vértices; `clip-test.glb` deve mostrar `Animations: 1` e o clipe `test_clip`.

## Loader (vendor)

`vendor/addons/` contém os addons do Three.js 0.187.0 copiados de
`three@0.187.0/examples/jsm/`:

- `loaders/GLTFLoader.js`
- `utils/BufferGeometryUtils.js` (usado por `toTrianglesDrawMode`)
- `utils/SkeletonUtils.js` (necessário no 0.187.0 por causa do `clone` de nós)

Os imports continuam como no pacote original: `three` é resolvido pelo import map do
HTML (`{"imports":{"three":"./vendor/three.module.js"}}`) e as dependências internas
são relativas (`../utils/...`), então a árvore `vendor/addons/` deve ser preservada.
