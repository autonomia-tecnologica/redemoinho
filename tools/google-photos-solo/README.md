# google-photos-solo

Processa localmente uma exportação do Google Takeout para achar fotos onde
aparecem **pessoas sozinhas** (sem você e sem sua esposa), pra deletar em massa
depois de revisar. Roda 100% offline, sem GPU.

## Como funciona

1. **`indexer.py`** — varre as fotos, detecta rostos (insightface `buffalo_l`),
   guarda embedding + bbox + thumbnail. É o passo pesado, roda em paralelo e
   é retomável (fotos já indexadas são puladas).
2. **`cluster.py`** — agrupa os rostos parecidos em "pessoas" (clusters).
   É rápido e pode ser re-executado com outro limiar SEM redetectar nada.
   Nomes/marcações de execuções anteriores são preservados.
3. **`gui.py`** — interface pra:
   - Aba **Rostos**: navegar os clusters (aparecem como "Desconhecido #N"),
     dar nome, e marcar quem é **Eu** e quem é **Esposa**.
   - Aba **Triagem**: classificação automática. Fotos com Eu e/ou Esposa ficam
     **protegidas**. O resto vira "pessoas sozinhas" (por pessoa, com botão de
     deletar tudo daquele cluster) e "grupos sem Eu/Esposa" (grid com checkbox).

Nada é apagado de vez: tudo vai pra `/home/fulano/TEMP/google-photos-solo/lixeira_local/`.

## Setup (já feito)

Venv e dados ficam em `/home/fulano/TEMP/google-photos-solo/` (fora da raiz, que
está apertada). Para usar:

```bash
source /home/fulano/TEMP/google-photos-solo/venv/bin/activate
```

## Uso

```bash
# 1. extrair o Takeout (ou um script pronto: ./extract_takeout.sh)
tar -xf takeout-*.tgz -C /home/fulano/TEMP/takeout

# 2. indexar (passo pesado; --workers 0 já deixa 2 núcleos de folga)
python3 indexer.py --source /home/fulano/TEMP/takeout

# 3. clusterizar (rápido; ajuste --threshold e re-execute até gostar)
python3 cluster.py --threshold 0.5

# 4. abrir a interface
python3 gui.py
```

## Ajuste do `--threshold` (cluster.py)

É a distância cosseno máxima pra juntar dois rostos no mesmo cluster
(menor = mais estrito, mais clusters; maior = junta mais, arrisca misturar
pessoas). Comece em 0.5. Se virar gente misturada na mesma pessoa, baixe;
se a mesma pessoa virar vários clusters, suba. Re-executar `cluster.py` é
barato — não precisa refazer a indexação.

## Notas

- Fotos com 0 rostos são ignoradas; com 2+ rostos nunca entram em "sozinhas".
- Configurações em `DEFAULT_WORKDIR` dentro de cada script, se precisar mudar.
- Não roda na GPU (ROCm foi desinstalado por ocupar muito espaço na raiz).

## Por que a máquina não trava mais

A inferência prende a CPU, e esta máquina congela se os 8 núcleos enchem. O
`indexer.py` se limita sozinho pra nunca encher:

- usa no máximo `núcleos - 2` workers (dá pra forçar com `--workers N`, mas o
  teto é `núcleos - 1`: **nunca** prende o último núcleo);
- fixa a execução a esses núcleos com `sched_setaffinity` — os outros ficam
  livres pro sistema mesmo no pico;
- 1 thread de onnxruntime por worker, OpenCV em 1 thread, e
  `OMP/OPENBLAS/MKL/NUMEXPR_NUM_THREADS=1` (sem isso, cada worker abre uma
  thread por núcleo e a oversubscription trava tudo);
- roda com `nice 10`, cedendo a vez pro desktop.

Passo a passo do que já foi indexado é retomável: parar e rodar de novo pula as
fotos já feitas.
