#!/usr/bin/env python3
"""Turn a cad-generator floor plan (rooms as polygons, metres) into a Minecraft datapack that
builds it once, on the first tick with a player online. Everything case-specific is in config.json;
CLI flags override it. Usage: floorplan_to_datapack.py [--config config.json] [--world PATH] [--dry-run]"""
import argparse, json, math, os, shutil, sys
from collections import deque
import yaml

def inside(pt, poly):
    x, y = pt; c = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            c = not c
    return c

def seg_dist(p, a, b):
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy or 1)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json"))
    ap.add_argument("--world"); ap.add_argument("--plan"); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cfg = json.load(open(a.config))
    for k in ("world", "plan"):
        if getattr(a, k): cfg[k] = getattr(a, k)
    plan = yaml.safe_load(open(os.path.expanduser(cfg["plan"])))
    rooms = plan["rooms"]; floors = plan.get("floors", {})
    s = cfg["scale"]; B = cfg["blocks"]; eps = (0.011, 0.013)
    maxx = max(p[0] for r in rooms for p in r["points"]); maxy = max(p[1] for r in rooms for p in r["points"])
    W, H = math.ceil(maxx * s) + 2, math.ceil(maxy * s) + 2
    ctr = lambda i, j: ((i + .5) / s + eps[0], (j + .5) / s + eps[1])
    lab = {}
    for i in range(-3, W + 3):
        for j in range(-3, H + 3):
            lab[i, j] = next((n for n, r in enumerate(rooms) if inside(ctr(i, j), r["points"])), None)
    area = [sum(1 for v in lab.values() if v == n) for n in range(len(rooms))]
    wall = set()
    for (i, j), l in lab.items():
        nb8 = [lab.get((i + di, j + dj)) for di in (-1, 0, 1) for dj in (-1, 0, 1) if di or dj]
        if l is None and any(n is not None for n in nb8): wall.add((i, j))
        # between two rooms, the larger room gives up the cell, so small rooms keep their width
        if l is not None and any(lab.get((i + di, j + dj)) not in (None, l) and area[lab[i + di, j + dj]] < area[l]
                                 for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1))): wall.add((i, j))
    # outside = cells reachable from the border without crossing rooms or walls
    out, q = set(), deque([(-3, -3)])
    while q:
        c = q.popleft()
        if c in out or c not in lab or c in wall or lab[c] is not None: continue
        out.add(c); q.extend((c[0] + d, c[1] + e) for d, e in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    def trim(d, k=cfg.get("door_trim_m", 0)):
        (ax, ay), (bx, by) = d["from"], d["to"]; L = math.hypot(bx - ax, by - ay) or 1; f = min(k / L, .5)
        return (ax + (bx - ax) * f, ay + (by - ay) * f), (bx - (bx - ax) * f, by - (by - ay) * f)
    def n4_rooms(c):
        return {rooms[lab[c[0] + d, c[1] + e]]["name"] for d, e in ((1, 0), (-1, 0), (0, 1), (0, -1))
                if lab.get((c[0] + d, c[1] + e)) is not None and (c[0] + d, c[1] + e) not in wall}
    # a door cell lies near the segment and touches only the two spaces the door joins
    door = {c for c in wall for d in cfg["doors"]
            if seg_dist(ctr(*c), *trim(d)) <= cfg["door_radius_m"] and n4_rooms(c) <= set(d["between"])}
    # rooms that touch each wall cell, for windows
    def touching(c):
        return {rooms[lab[(c[0] + d, c[1] + e)]]["name"] for d in (-1, 0, 1) for e in (-1, 0, 1)
                if lab.get((c[0] + d, c[1] + e)) is not None}
    win = set()
    for c in wall - door:
        i, j = c
        ext = any((i + d, j + e) in out for d, e in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        straight = ((i - 1, j) in wall and (i + 1, j) in wall) or ((i, j - 1) in wall and (i, j + 1) in wall)
        if ext and straight and (i + j) % 3 and touching(c) & set(cfg["window_rooms"]): win.add(c)
    # connectivity check: every room reachable from the first door's outside side through doors
    walk = {c for c, l in lab.items() if l is not None and c not in wall} | door
    start = next(c for c in walk if lab.get(c) is not None)
    seen, q = set(), deque([start])
    while q:
        c = q.popleft()
        if c in seen or c not in walk: continue
        seen.add(c); q.extend((c[0] + d, c[1] + e) for d, e in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    unreached = sorted({rooms[lab[c]]["name"] for c in walk - seen if lab.get(c) is not None})
    exits = any((c[0] + d, c[1] + e) in out for c in door for d, e in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    # ascii map, north up
    for j in range(H, -2, -1):
        row = ""
        for i in range(-1, W + 1):
            c = (i, j)
            row += "D" if c in door else "w" if c in win else "#" if c in wall else "." if c in out else \
                   rooms[lab[c]]["name"][0] if lab.get(c) is not None else "?"
        print(row)
    print("rooms not reachable:", unreached or "none", "| exit to outside:", exits)
    if unreached or not exits: sys.exit("layout check failed")
    if a.dry_run: return
    o = cfg["origin"]; y0 = o["floor_y"]; h = cfg["wall_height"]; m = cfg["margin"]
    X = lambda i: o["x"] + i; Z = lambda j: o["z"] - j
    x1, x2, z1, z2 = X(-1 - m), X(W + m), Z(H + m), Z(-1 - m)
    cmd = [f"fill {x1} {y0 + 1} {z1} {x2} {y0 + cfg['clear_height']} {z2} air",
           f"fill {x1} {y0 - cfg['foundation_depth']} {z1} {x2} {y0 - 1} {z2} {B['foundation']} replace air",
           f"fill {x1} {y0 - cfg['foundation_depth']} {z1} {x2} {y0 - 1} {z2} {B['foundation']} replace water",
           f"fill {x1} {y0} {z1} {x2} {y0} {z2} {B['ground']}"]
    for c, l in lab.items():
        if c in out: continue
        x, z = X(c[0]), Z(c[1])
        mat = B["base_floor"]
        if l is not None and c not in wall:
            mat = B["floors"].get(floors.get(rooms[l]["name"], {}).get("material"), B["base_floor"])
        cmd.append(f"setblock {x} {y0} {z} {mat}")
        if c in wall:
            cmd.append(f"fill {x} {y0 + 1} {z} {x} {y0 + h} {z} {B['wall']}")
            if c in door: cmd.append(f"fill {x} {y0 + 1} {z} {x} {y0 + cfg['door_height']} {z} air")
            if c in win: cmd.append(f"fill {x} {y0 + 2} {z} {x} {y0 + 3} {z} {B['window']}")
        light = l is not None and c not in wall and c[0] % 4 == 1 and c[1] % 4 == 1
        cmd.append(f"setblock {x} {y0 + h + 1} {z} {B['light'] if light else B['ceiling']}")
    # make sure every room has at least one light
    for n, r in enumerate(rooms):
        cells = [c for c, l in lab.items() if l == n and c not in wall]
        if cells and not any(c[0] % 4 == 1 and c[1] % 4 == 1 for c in cells):
            cx = sum(c[0] for c in cells) / len(cells); cy = sum(c[1] for c in cells) / len(cells)
            c = min(cells, key=lambda c: (c[0] - cx) ** 2 + (c[1] - cy) ** 2)
            cmd.append(f"setblock {X(c[0])} {y0 + h + 1} {Z(c[1])} {B['light']}")
    ns = cfg["pack_name"]
    cmd += [f"scoreboard players set #built {ns} 1",
            f'tellraw @a {{"text":"Apartamento construído em x {X(0)} z {Z(0)} (canto sudoeste).","color":"gold"}}']
    root = os.path.join(os.path.expanduser(cfg["world"]), "datapacks", ns)
    shutil.rmtree(root, ignore_errors=True)
    fn = os.path.join(root, "data", ns, "function"); tags = os.path.join(root, "data", "minecraft", "tags", "function")
    os.makedirs(fn); os.makedirs(tags)
    json.dump({"pack": {"description": "Constrói o apartamento uma vez", "min_format": cfg["pack_format"],
                        "max_format": cfg["pack_format"]}}, open(os.path.join(root, "pack.mcmeta"), "w"), ensure_ascii=False)
    open(os.path.join(fn, "build.mcfunction"), "w").write("\n".join(cmd) + "\n")
    open(os.path.join(fn, "load.mcfunction"), "w").write(f"scoreboard objectives add {ns} dummy\n")
    open(os.path.join(fn, "tick.mcfunction"), "w").write(
        f"execute if entity @a unless score #built {ns} matches 1 if loaded {x1} {y0} {z1} if loaded {x2} {y0} {z2}"
        f" run function {ns}:build\n")
    json.dump({"values": [f"{ns}:load"]}, open(os.path.join(tags, "load.json"), "w"))
    json.dump({"values": [f"{ns}:tick"]}, open(os.path.join(tags, "tick.json"), "w"))
    print(f"{len(cmd)} commands -> {root}; footprint x {x1}..{x2} z {z1}..{z2}")

if __name__ == "__main__":
    main()
