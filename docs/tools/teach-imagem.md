# Preset de imagem da câmera (render final)

Contrato válido para qualquer LLM ou pessoa. O preset é aplicado **sempre** no `post/render_final.py`, só às
peças da câmera (vinheta, animações e cartões não passam por ele). Não mexe no OBS: a gravação sai crua.

## Fonte da verdade

`tools/desktop/redemoinho-cli/teach/assets/grade-preset.json`: os números do painel Lumetri do Premiere que a
pessoa ajustou em cima do render de 18/12/2026 (gravação com luz baixa e câmera fixa):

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

A primeira versão traduzia os sliders à mão e **não ficou parecida**: o Lumetri não publica a conta. Por isso o
preset agora é **medido**, não traduzido: comparei 15 quadros do render sem ajuste (`renders/2026-12-18 final.mp4`)
com os mesmos instantes da exportação do Premiere (`~/Downloads/vídeo rafa_IA e segurança.mp4`, mesma duração,
982,6 s) e tirei a mediana do valor de saída para cada valor de entrada, em R, G e B separados. O resultado são
as curvas do campo `curvas` do JSON.

Cadeia: `format=gbrp` → `curves` (r, g, b, `interp=pchip`) → `format=yuv420p` → `unsharp=5:5:0.35` (a borda do
Premiere é um pouco mais nítida; sem isso fica 28 contra 32).

O que as curvas mostram, em termos do Lumetri: pretos levantados (0 → ~9), meios-tons bem mais claros
(40 → 60 em R/G e 75 em B), azul bem mais forte que vermelho e verde (pele mais quente/rosada, sombras azuladas),
altas luzes comprimidas (R satura perto de 190 de entrada).

## Conferido

Erro médio absoluto contra a exportação do Premiere, em quadros fora da amostra de ajuste (30, 125, 350, 650 e
925 s): **2,4 de 255** com o preset, contra 15 sem. Resta uma diferença de ~2 níveis (o meu fica um pouco mais
escuro) e a nitidez (29,4 contra 32,2).

## Uso

Padrão ligado. `render_final.py ... --no-grade` desliga. Para recalibrar (luz, câmera ou distância novas):
refaça a medição acima com um novo par (render sem ajuste × exportação ajustada), troque `curvas` no JSON e
compare quadros fora da amostra antes de renderizar o vídeo todo.

## Armadilhas

- Traduzir slider por slider erra: meça contra uma exportação real.
- `curves` por canal só vale em RGB: converta para `gbrp` antes, senão R/G/B viram Y/U/V.
- O ffmpeg exige x estritamente crescente nos pontos da curva.
- A amostra de ajuste não pode ficar só com quadros sem animação por cima, senão a mediana sai contaminada.
