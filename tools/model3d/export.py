"""Export helper for build123d scripts: the one call that writes the GLB `redemoinho 3d` shows.

    from export import named, export_glb          # run the script from this folder or add it to sys.path
    base = named(base_shape, "Caixa (base)", (0.42, 0.45, 0.50, 0.55), material="Plástico ABS",
                 group="Caixa", description="Parte de baixo, furada para ventilar.")   # name, RGBA (0..1; alpha < 1 sees through), what it is made of
    hub = named(hub_shape, "Hub USB", (0.78, 0.79, 0.82, 1), material="Metal (alumínio)", group="Hub e fio", metal=1.0, rough=0.35)
    export_glb([base, lid, phone], "out/box.glb", spec="spec.json")   # the spec is the test (see check.py)

Rules it enforces so the viewer shows what the script meant: every part has a unique name, a material
(what it is made of, in plain words: "Plástico ABS", "Metal", "Silicone"), a group (the layer folder in
the viewer list: "Caixa", "Junções"...) and optionally a short description; the viewer shows them when the
person opens the item. Names are plain words for the person, so no dots or
slashes (the glTF loader strips them). Every solid is valid, and the file is a binary GLB. Units: model in mm and
Z-up (build123d default); the exporter writes meters and rotates the root to Y-up, the viewer undoes both.
build123d is a pip dependency (`deps/python/cad.txt`), imported only here so the viewer needs nothing extra.
"""
import json
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

_PBR = {}      # part name -> (metallic, roughness), written into the GLB after the export
_INFO = {}     # part name -> {"material": ..., "description": ...}, written as the node's extras
_COATS = {}    # part name -> (coats, name of the faces no coat took)


@dataclass(frozen=True)
class Coat:
    """A finish on some faces of a part: paint, anodizing, a sticker. `where(face) -> bool` picks the faces.

    The first coat that matches a face takes it; the faces no coat takes keep the part's own color and
    material. A coat that matches no face is an error (a wrong selector shows up here, not in the viewer).
    """
    name: str                                  # what the person sees: "Fora", "Dentro"
    rgba: tuple
    where: Callable
    material: str                              # what the finish is: "Spray de plástico preto fosco"
    metal: float = 0.0
    rough: float = 0.5


def on_surface_of(envelope, tol=0.01):
    """Faces that lie on the surface of `envelope` (a solid): the outer skin of a part you hollowed out.

    Paint the outside before cutting holes and the hole walls and cut edges stay raw: that is exactly the
    faces on the surface of the solid the part was made from (build it before the cavity and the holes).
    """
    from build123d import Compound, Vertex
    skin = Compound(envelope.faces())
    return lambda face: Vertex(face.center()).distance_to(skin) <= tol


def every_face(face):
    """Coat selector for all faces: paint applied after every cut (and to the hole walls)."""
    return True


def named(shape, label, rgba=None, *, material, group, description="", metal=None, rough=None,
          coats=(), rest="Demais faces"):
    """Give a shape its name, color, material and group; returns the same shape.

    `coats` (see `Coat`) finish some faces differently, e.g. the outside painted black; `rest` names the
    faces no coat took. `material` and `group` are required: the person asks "what is this part?" and wants the list in layers
    (like a drawing program), e.g. group="Junções" for tape, screws and adapters. `description` is optional
    and short. `metal`/`rough` (0..1) only set how it shines; they are not the material.
    """
    from build123d import Color
    if not str(material).strip():
        raise ValueError(f"part {label!r} needs a material, e.g. material='Plástico ABS'")
    if not str(group).strip():
        raise ValueError(f"part {label!r} needs a group, e.g. group='Caixa'")
    shape.label = label
    _INFO[label] = {"material": str(material).strip(), "group": str(group).strip(),
                    "description": str(description).strip()}
    if coats:
        _COATS[label] = (tuple(coats), rest)
        _INFO[label]["coats"] = [{"name": c.name, "material": c.material, "color": list(c.rgba[:3])} for c in coats] + [
            {"name": rest, "material": _INFO[label]["material"], "color": list((rgba or (0.5, 0.5, 0.5))[:3])}]
    else:
        _COATS.pop(label, None)
    if rgba is not None:
        shape.color = Color(*rgba)
    if metal is not None or rough is not None:
        _PBR[label] = (0.0 if metal is None else metal, 0.5 if rough is None else rough)
    return shape


def _fix_name(name):
    """OCCT writes UTF-8 names as if they were Latin-1 ("Â·", "Ã§"); undo it so accents survive."""
    try:
        return name.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return name


def _primitives(doc, node):
    """The mesh primitives of a node and of everything under it."""
    out, stack = [], [node]
    while stack:
        n = stack.pop()
        if "mesh" in n:
            out += doc["meshes"][n["mesh"]]["primitives"]
        stack += [doc["nodes"][i] for i in n.get("children", [])]
    return out


def _post_process(path, pbr, info):
    """Write what build123d cannot: metallic/roughness per part (or per coat) and the info as node extras."""
    data = Path(path).read_bytes()
    jlen = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + jlen])
    rest = data[20 + jlen:]
    materials, seen = doc["materials"], set()
    for node in doc["nodes"]:
        if "name" in node:
            node["name"] = _fix_name(node["name"])
        if node.get("name") in info:
            node.setdefault("extras", {}).update(info[node["name"]])
        if node.get("name") not in pbr:
            continue
        mine = {}                                  # old material index -> the index this node owns
        for prim in _primitives(doc, node):
            index = prim["material"]
            if index not in mine:
                if index in seen:                  # shared with another part: give this one its own
                    materials.append(json.loads(json.dumps(materials[index])))
                    mine[index] = len(materials) - 1
                else:
                    mine[index] = index
                seen.add(mine[index])
                metallic, rough = pbr[node["name"]]
                materials[mine[index]].setdefault("pbrMetallicRoughness", {}).update(
                    metallicFactor=metallic, roughnessFactor=rough)
            prim["material"] = mine[index]
    body = json.dumps(doc, separators=(",", ":")).encode()
    body += b" " * (-len(body) % 4)
    total = 12 + 8 + len(body) + len(rest)
    Path(path).write_bytes(data[:8] + struct.pack("<I", total) + struct.pack("<I", len(body)) + b"JSON" + body + rest)


def _coated(part):
    """The part as a node with one child per finish (faces merged per finish), or the part itself."""
    from build123d import Color, Compound
    if part.label not in _COATS:
        return part, {}
    coats, rest_name = _COATS[part.label]
    faces = list(part.faces())
    taken, regions, pbr = set(), [], {}
    for coat in coats:
        hit = [k for k, f in enumerate(faces) if k not in taken and coat.where(f)]
        if not hit:
            raise ValueError(f"coat {coat.name!r} of {part.label!r} matches no face (check its selector)")
        taken.update(hit)
        region = Compound([faces[k] for k in hit])
        region.label, region.color = f"{part.label} · {coat.name}", Color(*coat.rgba)
        regions.append(region)
        pbr[region.label] = (coat.metal, coat.rough)
    left = [f for k, f in enumerate(faces) if k not in taken]
    if left:
        region = Compound(left)
        region.label, region.color = f"{part.label} · {rest_name}", part.color
        regions.append(region)
        if part.label in _PBR:
            pbr[region.label] = _PBR[part.label]
    node = Compound(label=part.label, children=regions)
    return node, pbr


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
    missing = [p.label for p in parts if not (_INFO.get(p.label, {}).get("material") and _INFO[p.label].get("group"))]
    if missing:
        raise ValueError(f"every part needs a material and a group: named(shape, name, rgba, material='...', group='...'): {missing}")
    bad = [p.label for p in parts if not p.is_valid]
    if bad:
        raise ValueError(f"invalid solids (fix the boolean or fillet): {bad}")
    if spec is not None:
        from check import check
        check(parts, spec)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    nodes, pbr = [], {p.label: _PBR[p.label] for p in parts if p.label in _PBR and p.label not in _COATS}
    for p in parts:
        node, extra = _coated(p)
        nodes.append(node)
        pbr.update(extra)
    if not export_gltf(Compound(label=name, children=nodes), str(out), binary=True):
        raise RuntimeError(f"export_gltf failed for {out}")
    _post_process(out, pbr, {p.label: _INFO[p.label] for p in parts})
    return out
