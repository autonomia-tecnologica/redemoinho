"""`export.py`: every part leaves with a name and a material, and both reach the GLB. Needs build123d."""
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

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
            export.named(Box(1, 1, 1), "a", (1, 1, 1, 1))
        with self.assertRaises(ValueError):
            export.named(Box(1, 1, 1), "a", (1, 1, 1, 1), material="  ")

    def test_glb_carries_name_material_description_and_metal(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = export.named(Box(10, 10, 10), "Caixa (base)", (0.9, 0.9, 0.8, 1), material="Plástico ABS",
                             description="Parte de baixo.")
            b = export.named(Box(5, 5, 5) .moved(__import__("build123d").Location((30, 0, 0))), "Hub USB",
                             (0.8, 0.8, 0.8, 1), material="Metal", metal=1.0, rough=0.3)
            out = export.export_glb([a, b], Path(tmp) / "t.glb")
            nodes = glb_nodes(out)
            self.assertEqual(nodes["Caixa (base)"]["extras"],
                             {"material": "Plástico ABS", "description": "Parte de baixo."})
            self.assertEqual(nodes["Hub USB"]["extras"]["material"], "Metal")

    def test_export_refuses_a_part_without_info(self):
        with tempfile.TemporaryDirectory() as tmp:
            shape = Box(1, 1, 1)
            shape.label = "orphan"                       # named by hand, never through named()
            with self.assertRaises(ValueError) as ctx:
                export.export_glb([shape], Path(tmp) / "t.glb")
            self.assertIn("material", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
