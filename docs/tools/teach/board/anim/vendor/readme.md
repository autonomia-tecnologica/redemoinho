# Three.js

- Versão: 0.187.0, build `three.module.js` + `three.core.js`.
- Origem: pacote npm `three@0.187.0`, `build/`.
- Licença: MIT, em `THREE-LICENSE.txt`.
- Uso: motor 3D das animações `anim:hand` e `anim:table`, servido localmente
  pelo teach-helper. Não é CDN, então a aula funciona sem rede.

## Addons

- Origem: mesmo pacote `three@0.187.0`, `examples/jsm/`.
- `addons/loaders/GLTFLoader.js` + `addons/utils/BufferGeometryUtils.js`.
- `addons/utils/SkeletonUtils.js` também é necessário: o `GLTFLoader` 0.187.0
  importa `clone` desse arquivo.
- Imports inalterados; `three` vem do import map do HTML
  (`{"imports":{"three":"./vendor/three.module.js"}}`).
