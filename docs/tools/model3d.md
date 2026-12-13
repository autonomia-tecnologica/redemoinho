# redemoinho 3d: objetos 3D gerados pela IA, vistos no navegador

A pessoa passa as medidas; a IA escreve o modelo em Python (build123d), exporta um GLB e a pessoa abre
com `redemoinho 3d <arquivo.glb>`. O visualizador sobe em `127.0.0.1`, abre o navegador padrão e
recarrega sozinho quando o arquivo muda: a IA regenera, a pessoa vê. Contrato e exceção da CLI: [`ARCH.md`](redemoinho-cli/redemoinho-cli.md)
(visualizador 3D) e a decisão no [`architecture.md`](../architecture.md) da raiz.

## O que a pessoa vê

- Lista em **grupos** (camadas): a caixa do grupo liga ou desliga todas as peças dele, clicar no nome recolhe, duplo clique isola o grupo.
  Dentro do grupo, cada peça tem a sua caixa; clique abre o item e mostra **material, descrição e medidas**
  (fechado, a lista só tem o nome); clicar no objeto abre o item dele; duplo clique isola.
- Por peça: cor, opacidade e wireframe. As medidas (X, Y, Z em cm) ficam no item aberto; no topo, a caixa envolvente do conjunto.
- Em tudo: wireframe, arestas, grade, vistas (isométrica, frente, topo, lado) e corte por plano em X, Y ou Z.
- Textura que vier no GLB aparece; o build123d não gera textura (cor e transparência sim).
- Cores e fonte vêm de `brand/dist/web/tokens.css`; o viewer não tem valor de cor próprio.

## Como a IA gera o objeto

1. Medidas num bloco só, no topo do script, em **mm**; tudo que dá para calcular é derivado dali, nunca
   digitado de novo. Medida estimada ganha um comentário `# estimated`.
2. Eixos do CAD: X comprimento, Y largura, **Z para cima**. O exportador converte para o glTF (Y para cima,
   metros) e o viewer desfaz a conversão, então as medidas na tela são as do script, em cm.
3. Uma peça por objeto, com **nome, material, grupo e cor**, por `export.py`. O nome é palavra comum para a pessoa
   ("Caixa (base)", "Celular"; sem ponto nem barra) e o **material é obrigatório** (do que a peça é
   feita, em palavras simples: "Plástico ABS", "Metal", "Silicone"); a descrição é opcional e curta. O **grupo** é a pasta da lista, como camadas num programa de desenho ("Caixa",
   "Celular", "Hub e fio", "Junções"): fita, parafuso, pino e adaptador vão em "Junções". A pessoa
   vê os três ao abrir o item na lista do visualizador, então ela não precisa perguntar o que é cada peça:

```python
from export import named, export_glb      # tools/desktop/redemoinho-cli/3d/export.py

base = named(base_shape, "Caixa (base)", (0.91, 0.89, 0.84, 1), material="Plástico ABS",
             group="Caixa", description="Parte de baixo, furada para ventilar.")      # RGBA 0..1; alfa < 1 deixa ver dentro
phone = named(phone_shape, "Celular", (0.12, 0.13, 0.16, 1), material="Vidro e metal", group="Celular")
export_glb([base, phone], "out/box.glb")
```

   **Acabamento por face** (`Coat`): tinta, anodizado, adesivo. `coats=[Coat("Fora", rgba, on_surface_of(solido_antes_de_furar),
   material="Spray preto fosco")]` pinta só a superfície externa (furos e cortes ficam crus, como pintar antes de furar);
   `every_face` pinta tudo (furar e depois pintar). `rest="Dentro"` dá nome ao que nenhum acabamento pegou. Um
   acabamento que não pega nenhuma face é erro. A pessoa vê cada acabamento ao abrir o item. Trocar de "só por fora"
   para "tudo preto" é mudar uma variável no script.
4. `export_glb` recusa peça sem nome, nome repetido e sólido inválido (conserte o booleano ou o `fillet`).
   Com `spec="spec.json"`, recusa também o modelo que não cumpre o spec (próxima seção): sem spec que passa,
   não há GLB.
5. Raio, chanfro e furo são sólidos de verdade (`fillet`, cilindros subtraídos), não aproximação.
6. A IA confere sem navegador, pelo spec (próxima seção): é o teste do objeto. Quem abre o visualizador é a pessoa; a sessão não roda `redemoinho 3d` no desktop dela.
7. O que a pessoa corrige ("o hub está do outro lado") vira mudança de um número ou de uma posição no
   bloco de medidas; regenera o GLB e a tela atualiza.

Projeto pessoal (medidas de uma casa, de um móvel) mora em `instance/models/<projeto>/`; só o que serve a
qualquer projeto entra aqui.

## O spec é o teste

Todo objeto tem um `spec.json` ao lado do script, e `export_glb(..., spec=...)` roda o modelo contra ele
antes de gravar. Não existe padrão para isso (cada ferramenta de CAD tem o seu formato; o Loupe usa YAML
e o CADCLAW usa JSON), então o esquema é pequeno e do repo, em JSON, em mm, em `tools/desktop/redemoinho-cli/3d/check.py`:

- `overall` (um grupo ou uma lista de grupos de peças, como "tudo ligado") e `parts`: tamanho esperado da caixa envolvente, com `tol` e `source` (`measured` quando
  a pessoa mediu, `estimated` quando a sessão supôs; o relatório conta quantos são estimados); `null`
  num eixo é "tanto faz".
- `within`: a peça tem de ficar dentro de uma região (o interior da caixa, por exemplo).
- `distance`: menor distância entre duas peças, `equals` ou `min` (o comprimento do fio, as folgas).
- `align`: uma face da caixa envolvente da peça fica num valor (o hub rente à parede da boca, sem degrau).
- `allow_contact`: pares que se encostam de propósito, face contra face, sem folga (a tampa rente à base, o hub na boca); só vale quando as faces olham em sentidos opostos, nunca quando olham para o mesmo lado.
- `allow_overlap`: pares que se penetram de propósito (pilar no piso), com `max_volume` em mm³.
- **Sempre rodam**, sem precisar escrever: **interferência** (duas peças não dividem volume fora do
  `allow_overlap`) e **coplanar** (duas peças não têm faces planas no mesmo plano com área em comum).

Coplanar é o z-fighting: a tampa piscando no visualizador é uma colocação errada, e o conserto é na
geometria (folga de pelo menos 0,1 mm ou penetração declarada), nunca no visualizador. Peças que se
encostam face contra face não passam: ou têm folga, ou uma entra na outra (`allow_overlap`), ou o encosto é
declarado em `allow_contact`.
Medida nova da pessoa entra primeiro no spec e depois no modelo; o spec que falha diz qual regra e qual par.

## Ambiente

- Ver um GLB não precisa de nada além do Python do sistema.
- Gerar precisa do build123d, que é pacote de **pip**: [`deps/python/cad.txt`](../../deps/python/cad.txt), num ambiente
  isolado fora do repo (~1 GB, sem root):

```sh
python3 -m venv ~/.local/share/redemoinho/cad-env && ~/.local/share/redemoinho/cad-env/bin/pip install -r deps/python/cad.txt
```

## O que tem em `tools/desktop/redemoinho-cli/3d/`

| caminho | o que é |
|---|---|
| `redemoinho-extension.json` | a declaração da extensão: id `3d`, API 1, comando `3d` e as capacidades `loopback-server` e `opens-browser` |
| `view3d/command.py` | o comando `3d`: argumentos, i18n e abertura do navegador |
| `view3d/server.py` | o servidor somente leitura em `127.0.0.1` |
| `viewer/` | a página do `redemoinho 3d`: `index.html`, `viewer.js`, `viewer.css`, `i18n/pt-BR.json` e `vendor/three/` (three.js r170 pinado, MIT: `three.module.js`, `GLTFLoader`, `OrbitControls`, `BufferGeometryUtils`, `RoomEnvironment`) |
| `i18n/pt-BR.json` | os textos `view3d.*` da extensão |
| `check.py` | o spec como teste: tamanhos, distâncias, alinhamento, interferência e faces coplanares (z-fighting); `export_glb(..., spec=...)` chama antes de gravar |
| `export.py` | `named(shape, "nome", rgba, material="...", group="...", description="...")` e `export_glb(parts, "saida.glb")` |
| `tests/tools/desktop/redemoinho-cli/3d/` | testes do spec, do exportador, do servidor e dos textos do visualizador (pulam sem build123d) |

Atualizar o three.js: trocar os seis arquivos de `viewer/vendor/three/` pelos do mesmo release em `three@<versão>`
(build/three.module.js, examples/jsm/loaders/GLTFLoader.js, controls/OrbitControls.js, utils/BufferGeometryUtils.js,
environments/RoomEnvironment.js e LICENSE) e registrar a versão aqui.

## Segurança do servidor local

Escuta só em `127.0.0.1`, somente leitura; serve o viewer, os tokens e o único GLB nomeado (nenhum
outro arquivo, nenhuma listagem); recusa `Host` que não seja o loopback (DNS rebinding). Não executa o
modelo nem o script, só mostra o arquivo. O three.js está vendorizado e pinado (`tools/desktop/redemoinho-cli/3d/viewer/vendor/three`,
r170, licença MIT ao lado): a página não carrega nada de CDN. Testes: `tests/tools/desktop/redemoinho-cli/3d/test_view3d.py`.
