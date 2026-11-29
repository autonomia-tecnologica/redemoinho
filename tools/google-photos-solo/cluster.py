#!/usr/bin/env python3
"""Clusteriza os rostos já indexados (por indexer.py) agrupando embeddings
parecidos em "pessoas". Rápido e re-executável com outro limiar sem redetectar.

Método: embeddings normalizados -> similaridade cosseno por blocos ->
grafo de vizinhança (arestas acima do limiar) -> componentes conectados.

Preserva nomes e marcações (Eu/Esposa) de uma execução anterior casando os
centroides antigos nomeados com os novos clusters mais parecidos.
"""
import argparse
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

import db

DEFAULT_WORKDIR = Path("/home/fulano/TEMP/google-photos-solo")
CHUNK = 2048


def read_embeddings(conn):
    rows = conn.execute("SELECT id, embedding FROM faces ORDER BY id").fetchall()
    face_ids = np.array([r[0] for r in rows])
    mat = np.vstack([db.blob_to_emb(r[1]) for r in rows]).astype(np.float32)
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return face_ids, mat / norms


def build_graph(mat, sim_threshold, max_neighbors=32):
    n = mat.shape[0]
    src, dst = [], []
    for start in range(0, n, CHUNK):
        end = min(start + CHUNK, n)
        sims = mat[start:end] @ mat.T  # (chunk, n)
        # zera o próprio nó pra não virar auto-aresta
        for local_i in range(sims.shape[0]):
            sims[local_i, start + local_i] = -1.0
        for local_i in range(sims.shape[0]):
            row = sims[local_i]
            hits = np.nonzero(row >= sim_threshold)[0]
            if hits.size > max_neighbors:
                top = np.argpartition(row[hits], -max_neighbors)[-max_neighbors:]
                hits = hits[top]
            global_i = start + local_i
            for j in hits:
                src.append(global_i)
                dst.append(int(j))
    if not src:
        return coo_matrix((n, n))
    data = np.ones(len(src), dtype=np.uint8)
    return coo_matrix((data, (src, dst)), shape=(n, n))


def carry_over_names(conn, new_centroids):
    """Casa clusters nomeados/marcados de execuções anteriores com os novos."""
    old = conn.execute(
        "SELECT name, role, centroid FROM old_clusters WHERE name IS NOT NULL OR role IS NOT NULL"
    ).fetchall()
    if not old:
        return {}
    mapping = {}
    for name, role, blob in old:
        c = db.blob_to_emb(blob)
        sims = new_centroids @ c
        best = int(np.argmax(sims))
        mapping[best] = (name, role, float(sims[best]))
    return mapping


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, default=DEFAULT_WORKDIR)
    parser.add_argument(
        "--threshold", type=float, default=0.5,
        help="distância cosseno máxima pra juntar rostos (menor = clusters mais estritos)",
    )
    parser.add_argument("--min-samples", type=int, default=2, help="nº mínimo de rostos pra formar um cluster")
    args = parser.parse_args()

    conn = db.connect(args.workdir / "faces.db")

    # guarda os nomes/marcações atuais antes de destruir os clusters.
    # DROPa as DUAS tabelas de apoio: se uma run anterior morreu no meio,
    # sobra uma delas e o CREATE estoura ("already exists").
    conn.execute("DROP TABLE IF EXISTS old_clusters")
    conn.execute("DROP TABLE IF EXISTS old_faces")
    try:
        conn.execute("CREATE TABLE old_clusters AS SELECT * FROM clusters")
    except Exception:  # noqa: BLE001  (clusters ainda não existe)
        conn.execute("CREATE TABLE old_clusters (id INTEGER, name TEXT, role TEXT, centroid BLOB, face_count INTEGER)")
    conn.execute("CREATE TABLE old_faces AS SELECT id, cluster_id FROM faces")
    conn.commit()

    face_ids, mat = read_embeddings(conn)
    n = len(face_ids)
    print(f"{n} rosto(s) pra clusterizar (threshold={args.threshold}).")

    sim_threshold = 1.0 - args.threshold
    graph = build_graph(mat, sim_threshold)

    n_comp, labels = connected_components(graph, directed=False)
    print(f"{n_comp} componente(s) bruto(s). Filtrando por tamanho mínimo...")

    # conta tamanhos e descarta componentes menores que min_samples
    labels = np.asarray(labels)
    sizes = np.bincount(labels)
    keep = {lbl for lbl in range(n_comp) if sizes[lbl] >= args.min_samples}

    conn.execute("DELETE FROM clusters")
    conn.execute("UPDATE faces SET cluster_id=NULL")
    conn.commit()

    comp_to_cluster = {}
    for lbl in sorted(keep):
        member_mask = labels == lbl
        members = face_ids[member_mask]
        centroid = mat[member_mask].mean(axis=0)
        centroid = centroid / np.linalg.norm(centroid)
        cur = conn.execute(
            "INSERT INTO clusters (name, role, centroid, face_count) VALUES (NULL, NULL, ?, ?)",
            (db.emb_to_blob(centroid), int(member_mask.sum())),
        )
        comp_to_cluster[lbl] = cur.lastrowid

    # atribui os rostos
    updates = [
        (comp_to_cluster[labels[i]], int(face_ids[i]))
        for i in range(n)
        if labels[i] in comp_to_cluster
    ]
    conn.executemany("UPDATE faces SET cluster_id=? WHERE id=?", updates)
    conn.commit()

    # reaplica nomes/marcações antigos
    rows = conn.execute("SELECT id, centroid FROM clusters ORDER BY id").fetchall()
    if rows:
        new_ids = [r[0] for r in rows]
        new_centroids = np.vstack([db.blob_to_emb(r[1]) for r in rows])
        mapping = carry_over_names(conn, new_centroids)
        for idx, (name, role, sim) in mapping.items():
            if sim >= 0.5:
                conn.execute("UPDATE clusters SET name=?, role=? WHERE id=?", (name, role, new_ids[idx]))
        conn.commit()
        if mapping:
            print(f"{len(mapping)} nome(s)/marcação(ões) anterior(es) reaplicado(s).")

    conn.execute("DROP TABLE IF EXISTS old_clusters")
    conn.execute("DROP TABLE IF EXISTS old_faces")
    conn.commit()

    final = conn.execute("SELECT COUNT(*) FROM clusters").fetchone()[0]
    print(f"Concluído: {final} cluster(s). Agora rode: python3 gui.py")


if __name__ == "__main__":
    main()
