#!/usr/bin/env python3
"""Varre uma pasta de fotos (extraída do Google Takeout) e extrai os rostos
com insightface (buffalo_l): bounding box, embedding e um thumbnail do rosto.

Este passo é o pesado e roda em paralelo (N processos). Ele NÃO clusteriza —
isso é feito depois em cluster.py, que é rápido e pode ser re-executado com
outro limiar sem precisar redetectar nada.

Pode ser interrompido e rodado de novo: fotos já indexadas são puladas.
"""
import argparse
import json
import multiprocessing
import os
import sys
import uuid
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

# Teto de threads das bibliotecas numéricas ANTES de importá-las. Sem isso, cada
# worker abre ~uma thread por núcleo (OpenBLAS/OMP), e vários workers prendem os
# 8 núcleos de uma vez — que é o que trava a máquina.
for _var in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
):
    os.environ.setdefault(_var, "1")

import cv2

import db

try:  # HEIC/HEIF: o cv2 não lê; o Pillow lê com este plugin registrado.
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:
    pass

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".heic", ".heif"}
DEFAULT_WORKDIR = Path("/home/fulano/TEMP/google-photos-solo")

_APP = None
_WORKDIR = None


def _limit_ort_threads(n_threads: int):
    """Força cada sessão onnxruntime a usar no máximo n_threads intra-op.
    Sem isso, cada worker abre ~uma thread por núcleo e, com vários workers,
    há oversubscription (48 threads em 8 núcleos = thrashing)."""
    import onnxruntime as ort

    original_is = ort.InferenceSession

    def patched_is(path, sess_options=None, **kw):
        so = sess_options or ort.SessionOptions()
        so.intra_op_num_threads = n_threads
        so.inter_op_num_threads = 1
        return original_is(path, so, **kw)

    ort.InferenceSession = patched_is

    # O reconhecedor usa a subclasse PickableInferenceSession, que guarda a
    # referência à classe-base antiga; patchamos o __init__ dela também.
    try:
        import insightface.model_zoo.model_zoo as mz

        original_init = mz.PickableInferenceSession.__init__

        def patched_init(self, model_path, **kw):
            so = kw.get("sess_options") or ort.SessionOptions()
            so.intra_op_num_threads = n_threads
            so.inter_op_num_threads = 1
            kw["sess_options"] = so
            original_init(self, model_path, **kw)

        mz.PickableInferenceSession.__init__ = patched_init
    except Exception:  # noqa: BLE001
        pass


def _init_worker(workdir: str, n_threads: int):
    global _APP, _WORKDIR
    import onnxruntime as ort

    # OpenCV não é limitado pelo onnxruntime: sem isto, cada worker abre uma
    # thread por núcleo e volta a oversubscription que trava a máquina.
    cv2.setNumThreads(1)

    # importar o insightface ANTES de patchear: PickableInferenceSession herda
    # de onnxruntime.InferenceSession em tempo de import.
    from insightface.app import FaceAnalysis

    _limit_ort_threads(n_threads)

    _WORKDIR = Path(workdir)
    # O insightface só conhece CoreML/CUDA/CPU — sem pedir na mão, ele ignora a
    # GPU AMD e cai na CPU (que é o que esquenta/derruba esta máquina). Na AMD o
    # caminho atual é o MIGraphX (o provider ROCm foi removido no ROCm 7.1+).
    # Se houver GPU, usa; senão, CPU, como antes.
    available = ort.get_available_providers()
    gpu = [
        p
        for p in ("MIGraphXExecutionProvider", "ROCMExecutionProvider", "CUDAExecutionProvider")
        if p in available
    ]
    providers = []
    for p in gpu:
        if p == "MIGraphXExecutionProvider":
            # Sem cache_dir o MIGraphX tenta salvar o modelo compilado num
            # caminho vazio e a sessão falha na inicialização.
            providers.append((p, {"migraphx_model_cache_dir": str(_WORKDIR / "migcache")}))
        else:
            providers.append(p)
    providers.append("CPUExecutionProvider")
    ctx_id = 0 if gpu else -1
    app = FaceAnalysis(name="buffalo_l", root=str(_WORKDIR / "models"), providers=providers)
    app.prepare(ctx_id=ctx_id, det_size=(640, 640))
    _APP = app


def _save_thumb(img, bbox, thumb_path: Path, size=160):
    x1, y1, x2, y2 = [int(v) for v in bbox]
    h, w = img.shape[:2]
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(w, x2), min(h, y2)
    crop = img[y1:y2, x1:x2]
    if crop.size == 0:
        return None
    crop = cv2.resize(crop, (size, size), interpolation=cv2.INTER_AREA)
    try:
        ok = cv2.imwrite(str(thumb_path), crop)
    except cv2.error:
        return None
    return str(thumb_path) if ok else None


def _read_image(path_str: str):
    """Lê a imagem como BGR.

    O cv2 não abre HEIC/HEIF, então esses caem no Pillow (o plugin
    pillow-heif é registrado no topo do módulo) — senão ficavam fora da
    pipeline. Qualquer outro formato é lido pelo cv2 normalmente."""
    img = cv2.imread(path_str)
    if img is not None:
        return img
    try:
        import numpy as np
        from PIL import Image

        rgb = Image.open(path_str).convert("RGB")
        return cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGR)
    except Exception:  # noqa: BLE001
        return None


def process_image(path_str: str):
    """Roda num worker: retorna (path, faces) ou (path, None) se ilegível."""
    assert _APP is not None
    img = _read_image(path_str)
    if img is None:
        return path_str, None

    faces = _APP.get(img)
    out = []
    for face in faces:
        thumb_path = _WORKDIR / "thumbs" / f"{uuid.uuid4().hex}.jpg"
        thumb_path.parent.mkdir(parents=True, exist_ok=True)
        saved = _save_thumb(img, face.bbox, thumb_path)
        out.append(
            {
                "bbox": json.dumps(face.bbox.tolist()),
                "embedding": db.emb_to_blob(face.normed_embedding),
                "thumb_path": saved,
            }
        )
    return path_str, out


# Subpastas de photos_final que NÃO entram na indexação: a triagem só olha os
# arquivos na RAIZ. Inclui as pastas de destino do classify.py — senão, depois
# de classificar, o re-index acharia tudo de novo (os caminhos mudaram) e
# reindexaria os 30k.
SKIP_DIRS = {
    "no_exif", "duplicate", "video", "gif", "final",
    "manter", "apreco", "avaliar_1", "avaliar_2", "paisagem",
}


def iter_images(source_dir: Path):
    for path in source_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in IMAGE_EXTS:
            continue
        if SKIP_DIRS.intersection(path.relative_to(source_dir).parts[:-1]):
            continue
        yield path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path, help="pasta com as fotos extraídas do Takeout")
    parser.add_argument("--workdir", type=Path, default=DEFAULT_WORKDIR)
    parser.add_argument(
        "--workers", type=int, default=0,
        help="nº de processos paralelos (0 = núcleos - 2, deixando folga pro sistema)",
    )
    parser.add_argument(
        "--threads", type=int, default=1,
        help="threads onnxruntime por worker (default 1)",
    )
    parser.add_argument(
        "--limit", type=int, default=0,
        help="indexa só N fotos, sorteadas ao acaso (0 = todas)",
    )
    args = parser.parse_args()

    cores = os.cpu_count() or 4
    # Deixa 2 núcleos de folga pro desktop/sistema. É a folga que impede a
    # máquina de travar: nunca prende todos os núcleos, e nunca deixa zero.
    workers = args.workers if args.workers > 0 else max(1, cores - 2)
    workers = min(workers, max(1, cores - 1))
    threads = max(1, args.threads)

    # Prende a execução aos primeiros `workers` núcleos. Os demais ficam livres
    # pro resto da máquina mesmo no pico da inferência — a máquina não congela.
    try:
        os.sched_setaffinity(0, set(range(workers)))
    except (AttributeError, OSError) as e:
        print(f"[aviso] não deu pra fixar a CPU: {e}", file=sys.stderr)
    os.nice(10)  # cede a vez pro resto do sistema

    if not args.source.is_dir():
        sys.exit(f"--source não é uma pasta: {args.source}")

    conn = db.connect(args.workdir / "faces.db")
    already = {row[0] for row in conn.execute("SELECT path FROM images")}
    all_images = [str(p) for p in iter_images(args.source) if str(p) not in already]
    if args.limit and len(all_images) > args.limit:
        import random

        random.shuffle(all_images)
        all_images = all_images[: args.limit]
    print(f"{len(already)} já indexada(s), {len(all_images)} nova(s). "
          f"Workers: {workers} × {threads} thread(s) em {workers} de {cores} núcleos.")

    if not all_images:
        print("Nada a fazer.")
        return

    pending = set()
    done = 0
    total = len(all_images)

    def write_result(path_str, faces):
        nonlocal done
        cur = conn.execute(
            "INSERT OR IGNORE INTO images (path, num_faces, mtime) VALUES (?, ?, 0)",
            (path_str, 0 if faces is None else len(faces)),
        )
        image_id = cur.lastrowid
        if image_id is None:  # já existia (corrida rara)
            return
        for f in faces or []:
            conn.execute(
                "INSERT INTO faces (image_id, cluster_id, bbox, embedding, thumb_path) VALUES (?, NULL, ?, ?, ?)",
                (image_id, f["bbox"], f["embedding"], f["thumb_path"]),
            )
        done += 1
        if done % 200 == 0:
            conn.commit()
            print(f"  {done}/{total}", flush=True)

    # spawn, e não fork: dar fork depois de carregar libs nativas (BLAS/ORT/ROCm)
    # deixa estado de thread/mutex quebrado no filho e trava a GPU (a run pendura
    # a CPU a 100% sem progresso). Com spawn cada worker nasce limpo.
    ctx = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(
        max_workers=workers,
        initializer=_init_worker,
        initargs=(str(args.workdir), threads),
        mp_context=ctx,
    ) as ex:
        it = iter(all_images)
        for path_str in it:
            pending.add(ex.submit(process_image, path_str))
            if len(pending) >= workers * 4:
                break

        while pending:
            finished, pending_set = wait(pending, return_when=FIRST_COMPLETED)
            pending = pending_set
            for fut in finished:
                try:
                    path_str, faces = fut.result()
                except Exception as e:  # noqa: BLE001
                    print(f"[erro] {e}", file=sys.stderr)
                    continue
                write_result(path_str, faces)
                nxt = next(it, None)
                if nxt is not None:
                    pending.add(ex.submit(process_image, nxt))

    conn.commit()
    n_images = conn.execute("SELECT COUNT(*) FROM images").fetchone()[0]
    n_faces = conn.execute("SELECT COUNT(*) FROM faces").fetchone()[0]
    print(f"Indexação concluída. {n_images} imagem(ns), {n_faces} rosto(s).")
    print("Agora rode: python3 cluster.py")


if __name__ == "__main__":
    main()
