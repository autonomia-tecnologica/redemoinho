"""Export helper for build123d scripts: the one call that writes the GLB `redemoinho 3d` shows.

    from export import named, export_glb          # run the script from this folder or add it to sys.path
    base = named(base_shape, "Caixa (base)", (0.42, 0.45, 0.50, 0.55), material="Plástico ABS",
                 description="Parte de baixo, furada para ventilar.")   # name, RGBA (0..1; alpha < 1 sees through), what it is made of
    hub = named(hub_shape, "Hub USB", (0.78, 0.79, 0.82, 1), material="Metal (alumínio)", metal=1.0, rough=0.35)
    export_glb([base, lid, phone], "out/box.glb", spec="spec.json")   # the spec is the test (see check.py)

Rules it enforces so the viewer shows what the script meant: every part has a unique name, a material
(what it is made of, in plain words: "Plástico ABS", "Metal", "Silicone") and optionally a short description;
the viewer shows them when the person opens the item. Names are plain words for the person, so no dots or
slashes (the glTF loader strips them). Every solid is valid, and the file is a binary GLB. Units: model in mm and
Z-up (build123d default); the exporter writes meters and rotates the root to Y-up, the viewer undoes both.
build123d is a pip dependency (`deps/cad.txt`), imported only here so the viewer needs nothing extra.
"""
import json
import struct
from pathlib import Path

_PBR = {}      # part name -> (metallic, roughness), written into the GLB after the export
_INFO = {}     # part name -> {"material": ..., "description": ...}, written as the node's extras


def named(shape, label, rgba=None, *, material, description="", metal=None, rough=None):
    """Give a shape its name, color and material (what it is made of); returns the same shape.

    `material` is required: the person asks "what is this part?" in the viewer. `description` is optional
    and short. `metal`/`rough` (0..1) only set how it shines; they are not the material.
    """
    from build123d import Color
    if not str(material).strip():
        raise ValueError(f"part {label!r} needs a material, e.g. material='Plástico ABS'")
    shape.label = label
    _INFO[label] = {"material": str(material).strip(), "description": str(description).strip()}
    if rgba is not None:
        shape.color = Color(*rgba)
    if metal is not None or rough is not None:
        _PBR[label] = (0.0 if metal is None else metal, 0.5 if rough is None else rough)
    return shape


def _post_process(path, pbr, info):
    """Write what build123d cannot: metallic/roughness per part and the material/description as node extras."""
    data = Path(path).read_bytes()
    jlen = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + jlen])
    rest = data[20 + jlen:]
    materials, seen = doc["materials"], set()
    for node in doc["nodes"]:
        if node.get("name") in info:
            node.setdefault("extras", {}).update(info[node["name"]])
        if node.get("name") not in pbr or "mesh" not in node:
            continue
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            index = prim["material"]
            if index in seen:                      # shared with another part: give this one its own
                materials.append(json.loads(json.dumps(materials[index])))
                index = prim["material"] = len(materials) - 1
            seen.add(index)
            metallic, rough = pbr[node["name"]]
            materials[index].setdefault("pbrMetallicRoughness", {}).update(metallicFactor=metallic, roughnessFactor=rough)
    body = json.dumps(doc, separators=(",", ":")).encode()
    body += b" " * (-len(body) % 4)
    total = 12 + 8 + len(body) + len(rest)
    Path(path).write_bytes(data[:8] + struct.pack("<I", total) + struct.pack("<I", len(body)) + b"JSON" + body + rest)


def export_glb(parts, path, name="model", spec=None):
    """Write the parts as one GLB with one named child per part. Returns the path written.

    With `spec`, the model must satisfy it first (sizes, clearances, no interference, no z-fighting);
    a failing spec raises `check.SpecError` and no file is written.
    """
    from build123d import Compound, export_gltf
    parts = list(parts)
    labels = [getattr(p, "label", "") for p in parts]
    if not parts or not all(labels):
        raise ValueError("every part needs a name: use named(shape, 'name', rgba)")
    if len(set(labels)) != len(labels):
        raise ValueError(f"part names must be unique: {labels}")
    missing = [p.label for p in parts if not _INFO.get(p.label, {}).get("material")]
    if missing:
        raise ValueError(f"every part needs a material: named(shape, name, rgba, material='...'): {missing}")
    bad = [p.label for p in parts if not p.is_valid]
    if bad:
        raise ValueError(f"invalid solids (fix the boolean or fillet): {bad}")
    if spec is not None:
        from check import check
        check(parts, spec)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not export_gltf(Compound(label=name, children=parts), str(out), binary=True):
        raise RuntimeError(f"export_gltf failed for {out}")
    _post_process(out, {p.label: _PBR[p.label] for p in parts if p.label in _PBR},
                  {p.label: _INFO[p.label] for p in parts})
    return out
