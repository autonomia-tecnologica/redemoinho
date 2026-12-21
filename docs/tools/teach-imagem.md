# Preset de imagem da câmera (render final)

Contrato válido para qualquer LLM ou pessoa. O preset é aplicado **sempre** no `post/render_final.py`, só às
peças da câmera (vinheta, animações e cartões não passam por ele). Não mexe no OBS: a gravação sai crua.

## Fonte da verdade

`tools/desktop/redemoinho-cli/teach/assets/grade-preset.json`: os números do painel Lumetri do Premiere que a
pessoa ajustou em cima do render (gravação com luz baixa e câmera fixa):

| Básico | Valor | Criação | Valor |
|---|---|---|---|
| Temperatura | −27,3 | Intensidade | 94,8 |
| Tonalidade | +20,5 | Filme desbotado | 0 |
| Saturação | 96,9 | Nitidez | 34 |
| Exposição | +1,3 | Vibração | +10,6 |
| Contraste | +40,3 | Saturação | 98,7 |
| Realces | −32,5 | Equilíbrio de tons | −17,4 (sem cores nas rodas: sem efeito) |
| Sombras | +0,8 | | |
| Brancos | +67,3 | | |
| Pretos | +2,3 | | |

## Como vira ffmpeg (`post/grade.py`)

O Lumetri não publica a conta, então o preset é **medido**, não traduzido. É uma **LUT 3D** 33³
(`assets/grade-camera.cube`) ajustada em pares de quadros alinhados do render sem ajuste e da exportação do
Premiere, decodificados em BT.709, por mínimos quadrados com penalidade de curvatura, para não fazer degrau.
Curvas R/G/B separadas não servem: marcam uma faixa clara no fundo escuro.

Cadeia: `zscale` (709) → `format=gbrp16le` → `lut3d` tetraédrica → volta a `yuv420p` com difusão de erro →
`unsharp=5:5:0.35`. Tudo em 16 bits para o fundo escuro não virar faixas.

## Conferido

Erro médio contra a exportação do Premiere, em quadros fora do ajuste: **0,4 a 0,7 de 255** (as curvas
por canal dão 1,1 a 1,5); percentil 99 de 2,6 contra 6,5.

## Uso

Padrão ligado. `render_final.py ... --no-grade` desliga. Para recalibrar (luz, câmera ou distância novas):
refaça a medição acima com um novo par (render sem ajuste × exportação ajustada), troque o arquivo `.cube` (campo `lut` do JSON) e
compare quadros fora da amostra antes de renderizar o vídeo todo.

## Armadilhas

- Traduzir slider por slider erra: meça contra uma exportação real.
- A exportação do Premiere pode não declarar o padrão de cor; o ffmpeg assume BT.601. Force BT.709 ao medir.
- Curva por canal não reproduz o Lumetri e faz degrau no fundo escuro.
