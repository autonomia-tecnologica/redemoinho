#!/usr/bin/env python3
"""Gera os GLB padrao glTF 2.0 usados pela animacao de cartas.

Uso: python3 shared/generate-assets.py

Saidas (mesmo diretorio deste script):
  card.glb       carta 0.63 x 0.035 x 0.88 (X largura, Y espessura, Z altura)
  clip-test.glb  caixa pequena com clipe de 2 s (translacao + rotacao)

Sem dependencias externas: escreve o JSON glTF e o buffer binario a mao.
"""
import json
import math
import os
import struct

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- GLB writer
def write_glb(path, gltf, binary):
    json_chunk = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    json_chunk += b" " * ((4 - len(json_chunk) % 4) % 4)
    bin_chunk = binary + b"\x00" * ((4 - len(binary) % 4) % 4)

    total = 12 + 8 + len(json_chunk) + 8 + len(bin_chunk)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total))
        f.write(struct.pack("<I4s", len(json_chunk), b"JSON"))
        f.write(json_chunk)
        f.write(struct.pack("<I4s", len(bin_chunk), b"BIN\x00"))
        f.write(bin_chunk)
    print("escrito:", path, total, "bytes")


def buffer_view(buffer, offset, length, target=None):
    view = {"buffer": 0, "byteOffset": offset, "byteLength": length}
    if target is not None:
        view["target"] = target
    return view


def box_geometry(hx, hy, hz):
    """Caixa centrada na origem, 4 vertices por face (normais planas).

    Ordem dos vertices: 0..3 face +Y, 4..7 face -Y, 8..23 quatro laterais.
    UVs 0..1 em todas as faces.
    Retorna (positions, normals, uvs, faces) com faces = lista de
    (indices locais, material_slot).
    """
    positions = []
    normals = []
    uvs = []

    def quad(corners, normal, uv_corners):
        base = len(positions) // 3
        for (x, y, z), (u, v) in zip(corners, uv_corners):
            positions.extend((x, y, z))
            normals.extend(normal)
            uvs.extend((u, v))
        return [base, base + 1, base + 2, base, base + 2, base + 3]

    faces = []
    # +Y (topo, card_face): u cresce com +X, v cresce com +Z
    faces.append((quad(
        [(-hx, hy, -hz), (-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz)],
        (0.0, 1.0, 0.0), [(0, 0), (0, 1), (1, 1), (1, 0)]), 0))
    # -Y (fundo, card_back)
    faces.append((quad(
        [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)],
        (0.0, -1.0, 0.0), [(0, 0), (1, 0), (1, 1), (0, 1)]), 1))
    # +Z
    faces.append((quad(
        [(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)],
        (0.0, 0.0, 1.0), [(0, 0), (1, 0), (1, 1), (0, 1)]), 2))
    # -Z
    faces.append((quad(
        [(hx, -hy, -hz), (-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz)],
        (0.0, 0.0, -1.0), [(0, 0), (1, 0), (1, 1), (0, 1)]), 2))
    # +X
    faces.append((quad(
        [(hx, -hy, hz), (hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz)],
        (1.0, 0.0, 0.0), [(0, 0), (1, 0), (1, 1), (0, 1)]), 2))
    # -X
    faces.append((quad(
        [(-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz)],
        (-1.0, 0.0, 0.0), [(0, 0), (1, 0), (1, 1), (0, 1)]), 2))

    return positions, normals, uvs, faces


# -------------------------------------------------------------------- card.glb
def build_card():
    hx, hy, hz = 0.63 / 2.0, 0.035 / 2.0, 0.88 / 2.0
    positions, normals, uvs, faces = box_geometry(hx, hy, hz)

    pos_bytes = struct.pack("<%df" % len(positions), *positions)
    nrm_bytes = struct.pack("<%df" % len(normals), *normals)
    uv_bytes = struct.pack("<%df" % len(uvs), *uvs)

    # indices agrupados por material, cada grupo vira uma primitive
    groups = {}
    for indices, slot in faces:
        groups.setdefault(slot, []).extend(indices)

    idx_bytes = b""
    accessors = []
    views = []
    buffer = b""
    offset = 0

    def add_view(data, target):
        nonlocal buffer, offset
        start = offset
        buffer += data
        offset += len(data)
        offset += (-offset) % 4
        buffer += b"\x00" * ((-len(buffer)) % 4)
        views.append(buffer_view(buffer=0, offset=start, length=len(data), target=target))
        return len(views) - 1

    pos_view = add_view(pos_bytes, 34962)
    nrm_view = add_view(nrm_bytes, 34962)
    uv_view = add_view(uv_bytes, 34962)

    # accessors 0..2 = atributos, um por primitive a partir de 3
    accessors.append({
        "bufferView": pos_view, "componentType": 5126, "count": len(positions) // 3,
        "type": "VEC3", "min": [-hx, -hy, -hz], "max": [hx, hy, hz],
    })
    accessors.append({
        "bufferView": nrm_view, "componentType": 5126, "count": len(normals) // 3,
        "type": "VEC3",
    })
    accessors.append({
        "bufferView": uv_view, "componentType": 5126, "count": len(uvs) // 2,
        "type": "VEC2",
    })

    primitives = []
    for slot in sorted(groups):
        data = struct.pack("<%dH" % len(groups[slot]), *groups[slot])
        view = add_view(data, 34963)
        accessors.append({
            "bufferView": view, "componentType": 5123,
            "count": len(groups[slot]), "type": "SCALAR",
        })
        primitives.append({
            "attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2},
            "indices": len(accessors) - 1,
            "material": slot,
            "mode": 4,
        })

    gltf = {
        "asset": {"version": "2.0", "generator": "redemoinho generate-assets.py"},
        "scene": 0,
        "scenes": [{"name": "card_scene", "nodes": [0]}],
        "nodes": [{"name": "card", "mesh": 0}],
        "meshes": [{
            "name": "card_mesh",
            "primitives": primitives,
        }],
        "materials": [
            {
                "name": "card_face",
                "pbrMetallicRoughness": {
                    "baseColorFactor": [0.8469, 0.8148, 0.9911, 1.0],
                    "metallicFactor": 0.0,
                    "roughnessFactor": 0.65,
                },
            },
            {
                "name": "card_back",
                "pbrMetallicRoughness": {
                    "baseColorFactor": [0.2016, 0.0423, 0.8469, 1.0],
                    "metallicFactor": 0.0,
                    "roughnessFactor": 0.8,
                },
            },
            {
                "name": "card_edge",
                "pbrMetallicRoughness": {
                    "baseColorFactor": [0.7231, 0.6724, 0.9911, 1.0],
                    "metallicFactor": 0.0,
                    "roughnessFactor": 0.9,
                },
            },
        ],
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(buffer)}],
    }
    write_glb(os.path.join(HERE, "card.glb"), gltf, buffer)


# --------------------------------------------------------------- clip-test.glb
def build_clip_test():
    """Caixa pequena, filha de um no raiz, com clipe de 2 s."""
    hx, hy, hz = 0.1, 0.01, 0.15
    positions, normals, uvs, faces = box_geometry(hx, hy, hz)
    indices = []
    for face_indices, _slot in faces:
        indices.extend(face_indices)

    pos_bytes = struct.pack("<%df" % len(positions), *positions)
    nrm_bytes = struct.pack("<%df" % len(normals), *normals)
    uv_bytes = struct.pack("<%df" % len(uvs), *uvs)
    idx_bytes = struct.pack("<%dH" % len(indices), *indices)

    times = [0.0, 1.0, 2.0]
    translations = [0.0, 0.0, 0.0, 0.0, 0.2, 0.0, 0.0, 0.0, 0.0]
    half = math.pi * 0.5
    rotations = [
        0.0, 0.0, 0.0, 1.0,
        0.0, math.sin(half / 2), 0.0, math.cos(half / 2),
        0.0, 1.0, 0.0, 0.0,
    ]

    buffer = b""
    views = []
    accessors = []

    def add(data, target=None):
        nonlocal buffer
        start = len(buffer)
        buffer += data
        buffer += b"\x00" * ((-len(buffer)) % 4)
        views.append(buffer_view(buffer=0, offset=start, length=len(data), target=target))
        return len(views) - 1

    pos_view = add(pos_bytes, 34962)
    nrm_view = add(nrm_bytes, 34962)
    uv_view = add(uv_bytes, 34962)
    idx_view = add(idx_bytes, 34963)
    time_view = add(struct.pack("<3f", *times))
    trans_view = add(struct.pack("<9f", *translations))
    rot_view = add(struct.pack("<12f", *rotations))

    accessors.append({"bufferView": pos_view, "componentType": 5126,
                      "count": len(positions) // 3, "type": "VEC3",
                      "min": [-hx, -hy, -hz], "max": [hx, hy, hz]})
    accessors.append({"bufferView": nrm_view, "componentType": 5126,
                      "count": len(normals) // 3, "type": "VEC3"})
    accessors.append({"bufferView": uv_view, "componentType": 5126,
                      "count": len(uvs) // 2, "type": "VEC2"})
    accessors.append({"bufferView": idx_view, "componentType": 5123,
                      "count": len(indices), "type": "SCALAR"})
    accessors.append({"bufferView": time_view, "componentType": 5126,
                      "count": 3, "type": "SCALAR", "min": [0.0], "max": [2.0]})
    accessors.append({"bufferView": trans_view, "componentType": 5126,
                      "count": 3, "type": "VEC3"})
    accessors.append({"bufferView": rot_view, "componentType": 5126,
                      "count": 3, "type": "VEC4"})

    gltf = {
        "asset": {"version": "2.0", "generator": "redemoinho generate-assets.py"},
        "scene": 0,
        "scenes": [{"name": "clip_test_scene", "nodes": [0]}],
        "nodes": [
            {"name": "clip_test_root", "children": [1]},
            {"name": "test_card", "mesh": 0},
        ],
        "meshes": [{
            "name": "test_card_mesh",
            "primitives": [{
                "attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2},
                "indices": 3, "material": 0, "mode": 4,
            }],
        }],
        "materials": [{
            "name": "test_card_face",
            "pbrMetallicRoughness": {
                "baseColorFactor": [0.2, 0.3, 0.5, 1.0],
                "metallicFactor": 0.0,
                "roughnessFactor": 0.7,
            },
        }],
        "animations": [{
            "name": "test_clip",
            "samplers": [
                {"input": 4, "output": 5, "interpolation": "LINEAR"},
                {"input": 4, "output": 6, "interpolation": "LINEAR"},
            ],
            "channels": [
                {"sampler": 0, "target": {"node": 1, "path": "translation"}},
                {"sampler": 1, "target": {"node": 1, "path": "rotation"}},
            ],
        }],
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(buffer)}],
    }
    write_glb(os.path.join(HERE, "clip-test.glb"), gltf, buffer)


if __name__ == "__main__":
    build_card()
    build_clip_test()
