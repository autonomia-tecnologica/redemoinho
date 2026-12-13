# Objetos 3D

Detalhe do que o `HARNESS.md` resume na seção **Objetos 3D**. O guia completo, com o exemplo de código,
está em [`docs/tools/model3d.md`](../../tools/model3d.md).

## Fluxo

- O ajudante de exportação é `tools/desktop/redemoinho-cli/3d/export.py` do repo (`named` e `export_glb`).

- A pessoa passa as medidas, no que o paquímetro der (polegada ou cm); a sessão converte e trabalha em mm
  no script e fala com ela só em cm.
- A sessão calcula o que a pessoa não mediu, diz o que supôs e marca como estimado no script e na resposta.
- Gera o GLB; a pessoa roda `redemoinho 3d <arquivo.glb>`, vê, e corrige ("o hub está do outro lado").
  A correção é mudar um número ou posição do bloco de medidas, regenerar e a tela recarrega.

## Nome, material, grupo e descrição

- Toda peça sai com nome em palavras da pessoa, material (obrigatório) e, se ajudar, uma descrição curta; o
  viewer mostra os três ao abrir o item. É para a pessoa nunca precisar perguntar "o que é esta peça?".
- Grupo é obrigatório e agrupa por função, não por forma: "Caixa", "Celular", "Hub e fio" e "Junções"
  (fita, parafuso, pino, adaptador). O que fixa uma coisa na outra é peça modelada, não detalhe suposto: a pessoa liga e
  desliga para ver como prende.
- Material em palavras simples ("Plástico ABS", "Metal", "Silicone"); o que a sessão supôs diz "(suposto)" no
  próprio material e na descrição, e vira pergunta para a pessoa na resposta.
- Nome sem ponto, barra, dois-pontos nem colchete: o carregador do GLB os remove.

## Acabamento

- Tinta, anodizado e adesivo são acabamentos por face (`Coat`), não peças nem cores soltas: "só por fora" é
  as faces na superfície do sólido antes de furar; "tudo" é todas as faces. A pessoa troca de uma opção para a
  outra pedindo; a sessão muda uma variável e regenera.
- Encosto sem folga (tampa rente à base, peça encaixada justa) é declarado em `allow_contact` no spec, com
  motivo; face contra face no mesmo sentido continua sendo z-fighting.

## Spec

- O spec JSON do objeto é o teste: tamanho de cada peça e do conjunto, região permitida, distâncias e
  folgas, e os pares que se penetram de propósito. Detalhe do esquema em `docs/tools/model3d.md`.
- Interferência e plano coplanar sempre reprovam. Peça que encosta face contra face pisca no
  visualizador (z-fighting): folga de pelo menos 0,1 mm, ou penetração declarada em `allow_overlap`.
- Medida nova da pessoa entra no spec primeiro; se o modelo reprova, a sessão conserta o modelo, não o spec.
- `source`: `measured` para o que a pessoa mediu, `estimated` para o que a sessão supôs.

## Por quê

- GLB é o contrato: qualquer visualizador abre, e o viewer do repo mostra peça por peça, com cor,
  wireframe, corte e medida, sem a pessoa aprender um programa de modelagem.
- Peça nomeada e colorida deixa a pessoa ligar e desligar cada parte do conjunto.
- A sessão não abre navegador no desktop da pessoa (regra de teste headless); quem abre é ela.
- O servidor do viewer é só da pessoa: `127.0.0.1`, somente leitura, um arquivo (exceção declarada no
  `ARCH.md` da CLI).
- build123d é pip, em ambiente isolado (`deps/python/cad.txt`): a regra de pacote oficial é de pacman, não de pip.
