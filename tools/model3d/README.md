# model3d

Objetos 3D gerados por IA e vistos no navegador. Guia completo: [`docs/tools/model3d.md`](../../docs/tools/model3d.md).

| caminho | o que é |
|---|---|
| `viewer/` | a página do `redemoinho 3d <arquivo.glb>`: `index.html`, `viewer.js`, `viewer.css`, `i18n/pt-BR.json` e `vendor/three/` (three.js r170 pinado, MIT; `three.module.js`, `GLTFLoader`, `OrbitControls`, `BufferGeometryUtils`, `RoomEnvironment`); o servidor é `tools/redemoinho-cli/src/view3d_cmd.py` |
| `check.py` | o spec como teste: tamanhos, distâncias, interferência e faces coplanares (z-fighting); `export_glb(..., spec=...)` chama antes de gravar; testes em `tests/` (pulam sem build123d) |
| `export.py` | `named(shape, "nome", rgba, material="...", description="...")` (material obrigatório; o viewer mostra nome, material e descrição) e `export_glb(parts, "saida.glb")`: o que o script build123d da IA chama para gravar o GLB (build123d vem de `deps/cad.txt`, por pip) |

Atualizar o three.js: trocar a versão nos seis arquivos de `viewer/vendor/three/` pelos do mesmo
release em `three@<versão>` (build/three.module.js, examples/jsm/loaders/GLTFLoader.js,
controls/OrbitControls.js, utils/BufferGeometryUtils.js, environments/RoomEnvironment.js e LICENSE) e registrar a versão aqui e em
`docs/tools/model3d.md`.
