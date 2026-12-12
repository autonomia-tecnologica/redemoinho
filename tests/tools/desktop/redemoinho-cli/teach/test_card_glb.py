"""Valida a geometria de card.glb e clip-test.glb (parser glTF binário, só stdlib)."""
import json
import math
import os
import struct

import pytest

SHARED = os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "..", "tools", "desktop", "redemoinho-cli", "teach", "board", "anim", "shared")
CT = {5126: ("f", 4), 5123: ("H", 2), 5125: ("I", 4)}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}


def load(name):
    data = open(os.path.join(SHARED, name), "rb").read()
    magic, ver, _ = struct.unpack_from("<4sII", data, 0)
    assert magic == b"glTF" and ver == 2
    off, js, bn = 12, None, None
    while off < len(data):
        ln, typ = struct.unpack_from("<I4s", data, off)
        body = data[off + 8:off + 8 + ln]
        if typ == b"JSON":
            js = json.loads(body)
        elif typ.startswith(b"BIN"):
            bn = body
        off += 8 + ln
    return js, bn


def accessor(g, bn, idx):
    a = g["accessors"][idx]
    v = g["bufferViews"][a["bufferView"]]
    fmt, size = CT[a["componentType"]]
    n = NC[a["type"]]
    stride = v.get("byteStride") or size * n
    base = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    out = []
    for i in range(a["count"]):
        out.append(struct.unpack_from("<%d%s" % (n, fmt), bn, base + i * stride))
    return [r[0] for r in out] if n == 1 else out


def sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def norm(v):
    return math.sqrt(sum(c * c for c in v))


def prims(name):
    g, bn = load(name)
    for mesh in g["meshes"]:
        for p in mesh["primitives"]:
            pos = accessor(g, bn, p["attributes"]["POSITION"])
            nor = accessor(g, bn, p["attributes"]["NORMAL"])
            idx = accessor(g, bn, p["indices"])
            yield g["materials"][p["material"]]["name"], pos, nor, idx


def tris(idx):
    return [tuple(idx[i:i + 3]) for i in range(0, len(idx), 3)]


CASES = [
    ("card.glb", {"card_face": 0.63 * 0.88, "card_back": 0.63 * 0.88,
                  "card_edge": 2 * (0.63 + 0.88) * 0.035}),
    ("clip-test.glb", {"test_card_face": 2 * (0.2 * 0.3 + 0.2 * 0.02 + 0.3 * 0.02)}),
]


@pytest.mark.parametrize("name,expected", CASES)
def test_area_sem_duplicatas_e_normais(name, expected):
    seen_mats = set()
    for mat, pos, nor, idx in prims(name):
        t = tris(idx)
        assert len(t) == len(set(tuple(sorted(x)) for x in t)), "triângulo duplicado"
        area = 0.0
        for a, b, c in t:
            n = cross(sub(pos[b], pos[a]), sub(pos[c], pos[a]))
            ln = norm(n)
            assert ln > 0, "triângulo degenerado"
            area += ln / 2
            geo = [x / ln for x in n]
            for v in (a, b, c):
                dot = sum(geo[i] * nor[v][i] for i in range(3))
                assert dot > 1 - 1e-6, "normal geométrica difere do atributo NORMAL"
        if mat in expected:
            seen_mats.add(mat)
            assert abs(area - expected[mat]) < 1e-6, (mat, area, expected[mat])
    assert seen_mats == set(expected)
