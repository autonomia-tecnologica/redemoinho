"""`export.py`: every part leaves with a name and a material, and both reach the GLB. Needs build123d."""
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli" / "3d"))

try:
    from build123d import Box
    import export
except ImportError:          # build123d is an optional pip dependency
    export = None


def glb_nodes(path):
    data = Path(path).read_bytes()
    return {n.get("name"): n for n in json.loads(data[20:20 + struct.unpack("<I", data[12:16])[0]])["nodes"]}


@unittest.skipIf(export is None, "build123d is not installed")
class ExportTest(unittest.TestCase):
    def test_material_is_required_by_named(self):
        with self.assertRaises(TypeError):
            export.named(Box(1, 1, 1), "a", (1, 1, 1, 1), group="g")
        with self.assertRaises(ValueError):
            export.named(Box(1, 1, 1), "a", (1, 1, 1, 1), material="  ", group="g")
        with self.assertRaises(ValueError):
            export.named(Box(1, 1, 1), "a", (1, 1, 1, 1), material="m", group=" ")

    def test_glb_carries_name_material_description_and_metal(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = export.named(Box(10, 10, 10), "Caixa (base)", (0.9, 0.9, 0.8, 1), material="Plástico ABS",
                             group="Caixa", description="Parte de baixo.")
            b = export.named(Box(5, 5, 5) .moved(__import__("build123d").Location((30, 0, 0))), "Hub USB",
                             (0.8, 0.8, 0.8, 1), material="Metal", group="Junções", metal=1.0, rough=0.3)
            out = export.export_glb([a, b], Path(tmp) / "t.glb")
            nodes = glb_nodes(out)
            self.assertEqual(nodes["Caixa (base)"]["extras"],
                             {"material": "Plástico ABS", "group": "Caixa", "description": "Parte de baixo."})
            self.assertEqual(nodes["Hub USB"]["extras"]["material"], "Metal")

    def test_coat_paints_only_the_outside_faces(self):
        from build123d import Pos
        outer = Box(20, 20, 10)
        hollow = outer - Pos(0, 0, 2) * Box(16, 16, 10)           # open at the top, 2 mm walls
        black = export.Coat("Fora", (0.02, 0.02, 0.02, 1), export.on_surface_of(outer),
                            material="Spray preto fosco", rough=0.9)
        part = export.named(hollow, "Caixa", (0.9, 0.9, 0.85, 1), material="Plástico ABS", group="Caixa",
                            coats=[black], rest="Dentro")
        with tempfile.TemporaryDirectory() as tmp:
            out = export.export_glb([part], Path(tmp) / "t.glb")
            data = Path(out).read_bytes()
            doc = json.loads(data[20:20 + struct.unpack("<I", data[12:16])[0]])
        names = [n.get("name") for n in doc["nodes"]]
        self.assertIn("Caixa · Fora", names)
        self.assertIn("Caixa · Dentro", names)
        part_node = next(n for n in doc["nodes"] if n.get("name") == "Caixa")
        self.assertEqual([c["name"] for c in part_node["extras"]["coats"]], ["Fora", "Dentro"])
        colors = sorted(m["pbrMetallicRoughness"]["baseColorFactor"][0] for m in doc["materials"])
        self.assertLess(colors[0], 0.01)                          # the black coat
        self.assertGreater(colors[-1], 0.5)                       # the raw inside
        rough = {round(m["pbrMetallicRoughness"].get("roughnessFactor", -1), 2) for m in doc["materials"]}
        self.assertIn(0.9, rough)

    def test_coat_that_matches_nothing_is_an_error(self):
        none = export.Coat("Nada", (0, 0, 0, 1), lambda face: False, material="Tinta")
        part = export.named(Box(5, 5, 5), "a", (1, 1, 1, 1), material="m", group="g", coats=[none])
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                export.export_glb([part], Path(tmp) / "t.glb")

    def test_export_refuses_a_part_without_info(self):
        with tempfile.TemporaryDirectory() as tmp:
            shape = Box(1, 1, 1)
            shape.label = "orphan"                       # named by hand, never through named()
            with self.assertRaises(ValueError) as ctx:
                export.export_glb([shape], Path(tmp) / "t.glb")
            self.assertIn("material", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
