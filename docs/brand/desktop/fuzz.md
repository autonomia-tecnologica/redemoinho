# Fuzzer do validador de SVG

`fuzz_svg.py` exercita `check_vector` do `apps/brand-generator/desktop/make_icon_theme.py` a partir do
corpus pequeno em `corpus/`. Roda 300 iterações por padrão, com semente 194, e
serve tanto ao `make -C apps/brand-generator check` (via `tests/brand/desktop/test_fuzz.py`, 120
iterações) quanto a uma rodada maior na mão:

```sh
python3 tests/brand/desktop/fuzz/fuzz_svg.py --iterations 1000 --seed 194
make -C apps/brand-generator fuzz FUZZ_ITERATIONS=5000
```

O contrato é falhar fechado: cada token hostil injetado precisa ser recusado com
`ValueError`, e qualquer outra exceção conta como crash. Corpus vazio, veredito
instável ou token hostil aceito derrubam a rodada com saída 1. Mesma semente,
corpus e N dão o mesmo resultado; nada é escrito em disco.

O corpus é só um ponto de partida: ele guarda SVG limpo e variedade de
estrutura, não payload malicioso. Os payloads hostis ficam em `HOSTILE`, dentro
do `fuzz_svg.py`, para o fuzzer injetá-los nas posições sorteadas.
