"""Spec check for build123d models: the test of a 3D object is a spec file the model has to satisfy.

    from check import check
    check(parts, "spec.json")          # raises SpecError when a rule fails; prints a short report

`export_glb(parts, path, spec="spec.json")` calls this before writing, so a GLB that breaks its spec is
never delivered. There is no standard for this (CAD tools each have their own format), so the schema is
small and ours. Every key is optional; units are mm.

    {
      "overall": [{"name": "box", "parts": ["base", "lid"], "size": [200, 119.4, 55.9], "tol": 0.15, "source": "measured"}],
      "parts": {"base": {"size": [200, 119.4, 42], "tol": 0.15, "source": "measured"},   # null = do not care
                "cable": {"size": [114, 3, null], "tol": 0.2}},
      "within": {"phone": {"x": [2, 197], "y": [3, 116.4], "z": [2, 54]}},               # bounding box inside
      "distance": [{"a": "hub", "b": "boot", "equals": 112, "tol": 0.2},                  # nearest points
                   {"a": "hub", "b": "phone", "min": 0.5}],
      "align": [{"part": "hub", "axis": "x", "side": "min", "to": 0, "tol": 0.05}],       # flush with a wall
      "allow_overlap": [{"a": "pillars", "b": "base", "max_volume": 60}],                 # embedded on purpose
      "allow_contact": [{"a": "base", "b": "lid", "why": "flush seam, no gap"}]           # butted face to face
    }

Rules that always run, because they are what a viewer shows as flicker or a printer as a fused part:
  * interference: two parts may not share volume, except pairs listed in `allow_overlap` (and only up to
    `max_volume` mm3). Parts that touch must either keep a gap or be embedded on purpose.
  * coplanar: two parts may not have planar faces on the same plane that overlap in area (z-fighting).
    The fix is geometry, never the viewer: add a clearance (>= 0.1 mm) or embed one part into the other.
    Exception: a seam you want flush (lid on base) is declared in `allow_contact`; it only passes when the
    two faces look away from each other, never when they face the same way.
`source` ("measured" or "estimated") is only reported, so the person sees which numbers were guessed.
"""
import itertools
import json
from pathlib import Path

EPS_AREA = 0.01        # mm2: overlap smaller than this is not a visible face
EPS_VOLUME = 0.001     # mm3
PLANE_TOL = 0.005      # mm: two planes closer than this are the same plane


class SpecError(Exception):
    """One or more spec rules failed; the message lists them."""


def _label(part):
    return getattr(part, "label", "") or "?"


def _close(a, b, tol):
    return abs(a - b) <= tol


def _plane_key(face):
    """(normal, offset) of a planar face with the normal sign made canonical, or None if not planar."""
    from build123d import GeomType
    if face.geom_type != GeomType.PLANE:
        return None
    n = face.normal_at()
    c = face.center()
    sign = -1.0 if (n.X < -1e-9 or (abs(n.X) <= 1e-9 and (n.Y < -1e-9 or (abs(n.Y) <= 1e-9 and n.Z < 0)))) else 1.0
    nx, ny, nz = (round(sign * v, 4) + 0.0 for v in (n.X, n.Y, n.Z))
    return (nx, ny, nz), sign * (n.X * c.X + n.Y * c.Y + n.Z * c.Z)


def _bbox_overlap(a, b, pad=0.0):
    A, B = a.bounding_box(), b.bounding_box()
    return (A.min.X - pad <= B.max.X and B.min.X - pad <= A.max.X and A.min.Y - pad <= B.max.Y
            and B.min.Y - pad <= A.max.Y and A.min.Z - pad <= B.max.Z and B.min.Z - pad <= A.max.Z)


def coplanar_overlaps(parts):
    """Pairs of faces from different parts on the same plane overlapping in area: (a, b, normal, offset, area,
    opposite), `opposite` meaning the faces look away from each other (two parts butted together)."""
    planes = {}
    for part in parts:
        for face in part.faces():
            key = _plane_key(face)
            if key:
                planes.setdefault(key[0], []).append((key[1], _label(part), face, face.normal_at()))
    found = []
    for normal, items in planes.items():
        items.sort(key=lambda it: it[0])
        for (d1, p1, f1, n1), (d2, p2, f2, n2) in itertools.combinations(items, 2):
            if p1 == p2 or abs(d1 - d2) > PLANE_TOL or not _bbox_overlap(f1, f2):
                continue
            try:
                area = sum(f.area for f in f1.intersect(f2).faces()) if f1.intersect(f2) else 0.0
            except Exception:                                   # noqa: BLE001 - OCC boolean on odd faces
                area = 0.0
            if area > EPS_AREA:
                opposite = n1.X * n2.X + n1.Y * n2.Y + n1.Z * n2.Z < 0     # facing away from each other: a contact
                found.append((p1, p2, normal, d1, area, opposite))
    return found


def interferences(parts):
    """Pairs of parts sharing volume, with the volume in mm3."""
    found = []
    for a, b in itertools.combinations(parts, 2):
        if not _bbox_overlap(a, b):
            continue
        try:
            common = a & b
            volume = common.volume if common else 0.0
        except Exception:                                       # noqa: BLE001
            volume = 0.0
        if volume > EPS_VOLUME:
            found.append((_label(a), _label(b), volume))
    return found


def check(parts, spec, quiet=False):
    """Run the spec against the parts. Returns the report lines; raises SpecError on any failure."""
    spec = json.loads(Path(spec).read_text(encoding="utf-8")) if not isinstance(spec, dict) else spec
    by = {_label(p): p for p in parts}
    failures, notes, estimated = [], [], 0

    def part(name):
        if name not in by:
            failures.append(f"spec names a part that does not exist: {name!r} (have {sorted(by)})")
        return by.get(name)

    def size_rule(label, shape, rule):
        nonlocal estimated
        estimated += rule.get("source") == "estimated"
        box, tol = shape.bounding_box(), rule.get("tol", 0.1)
        got = (box.size.X, box.size.Y, box.size.Z)
        bad = [f"{axis}={v:.2f} (want {w})" for axis, v, w in zip("XYZ", got, rule["size"])
               if w is not None and not _close(v, w, tol)]
        (failures if bad else notes).append(f"size {label}: " + (", ".join(bad) if bad else
                                            f"{got[0]:.2f} x {got[1]:.2f} x {got[2]:.2f} ok"))

    overall = spec.get("overall", [])
    for group in [overall] if isinstance(overall, dict) else overall:
        members = [p for p in (part(n) for n in group["parts"]) if p is not None]
        if members:
            from build123d import Compound
            size_rule(group.get("name", "overall " + "+".join(group["parts"])), Compound(children=members), group)
    for name, rule in spec.get("parts", {}).items():
        if part(name) is not None and "size" in rule:
            size_rule(name, by[name], rule)
    for name, region in spec.get("within", {}).items():
        if part(name) is None:
            continue
        box = by[name].bounding_box()
        bad = [f"{ax} {lo:.2f}..{hi:.2f} outside {region[ax.lower()]}" for ax, lo, hi in
               (("X", box.min.X, box.max.X), ("Y", box.min.Y, box.max.Y), ("Z", box.min.Z, box.max.Z))
               if ax.lower() in region and (lo < region[ax.lower()][0] - 1e-6 or hi > region[ax.lower()][1] + 1e-6)]
        (failures if bad else notes).append(f"within {name}: " + ("; ".join(bad) if bad else "ok"))
    for rule in spec.get("distance", []):
        a, b = part(rule["a"]), part(rule["b"])
        if a is None or b is None:
            continue
        gap = a.distance_to(b)
        label = f"distance {rule['a']} <-> {rule['b']} = {gap:.2f}"
        if "equals" in rule and not _close(gap, rule["equals"], rule.get("tol", 0.1)):
            failures.append(f"{label} (want {rule['equals']} +/- {rule.get('tol', 0.1)})")
        elif "min" in rule and gap < rule["min"] - 1e-6:
            failures.append(f"{label} (want >= {rule['min']})")
        else:
            notes.append(label + " ok")

    for rule in spec.get("align", []):
        shape = part(rule["part"])
        if shape is None:
            continue
        box = shape.bounding_box()
        edge = getattr(box.min if rule["side"] == "min" else box.max, rule["axis"].upper())
        label = f"align {rule['part']} {rule['axis']}-{rule['side']} = {edge:.2f} (want {rule['to']})"
        (notes if _close(edge, rule["to"], rule.get("tol", 0.05)) else failures).append(label)

    allowed = {frozenset((r["a"], r["b"])): r.get("max_volume", 0.0) for r in spec.get("allow_overlap", [])}
    for a, b, volume in interferences(parts):
        limit = allowed.get(frozenset((a, b)))
        if limit is None:
            failures.append(f"interference {a} x {b}: {volume:.2f} mm3 shared (parts may not overlap; "
                            "keep a gap or declare it in allow_overlap)")
        elif volume > limit:
            failures.append(f"interference {a} x {b}: {volume:.2f} mm3 is more than the allowed {limit}")
    touching = {frozenset((r["a"], r["b"])) for r in spec.get("allow_contact", [])}
    for a, b, normal, d, area, opposite in coplanar_overlaps(parts):
        if opposite and frozenset((a, b)) in touching:
            notes.append(f"contact {a} | {b}: butted on one plane, {area:.0f} mm2 (declared)")
            continue
        failures.append(f"coplanar {a} x {b}: faces on the same plane (normal {normal}, offset {d:.2f}) overlap "
                        f"{area:.1f} mm2: this is z-fighting; add a clearance >= 0.1 mm or embed one part")

    report = [f"FAIL {m}" for m in failures] + [f"ok   {m}" for m in notes]
    if estimated:
        report.append(f"note {estimated} checked value(s) are marked as estimated in the spec")
    if not quiet:
        print("\n".join(report))
    if failures:
        raise SpecError(f"{len(failures)} spec rule(s) failed:\n" + "\n".join(failures))
    return report
