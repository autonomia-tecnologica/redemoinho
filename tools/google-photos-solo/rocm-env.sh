#!/usr/bin/env bash
# ROCm instalado FORA do root, num prefixo em /home/fulano (por causa do pouco
# espaço na raiz). O onnxruntime-rocm precisa achar essas libs em tempo de
# execução — por isso o LD_LIBRARY_PATH. Faça `source rocm-env.sh` ANTES de
# rodar o indexer.py na GPU.
#
# O driver de kernel (amdgpu) já vem no kernel e continua no lugar: aqui só
# entram as bibliotecas de user-space do ROCm.

export ROCM_PATH=/home/fulano/rocm/opt/rocm
export HIP_PATH="$ROCM_PATH"
export LD_LIBRARY_PATH="$ROCM_PATH/lib:$ROCM_PATH/lib64:/home/fulano/rocm/usr/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export PATH="$ROCM_PATH/bin:$PATH"

# Cache de compilação do MIGraphX. Sem isto o EP tenta salvar o modelo compilado
# num caminho vazio e a sessão falha na inicialização ("Failure opening file").
# Com o cache, a compilação (lenta) só acontece uma vez e é reaproveitada.
export ORT_MIGRAPHX_MODEL_CACHE_PATH=/home/fulano/TEMP/google-photos-solo/migcache
export ORT_MIGRAPHX_CACHE_PATH=/home/fulano/TEMP/google-photos-solo/migcache
