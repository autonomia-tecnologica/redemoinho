"""`check.py`: the spec is the test of a 3D model. Needs build123d (pip, deps/python/cad.txt); skipped without it."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli" / "3d"))

try:
    from build123d import Box, Cylinder, Pos
    import check
except ImportError:          # build123d is an optional pip dependency
    check = None


def named(shape, label):
    shape.label = label
    return shape


@unittest.skipIf(check is None, "build123d is not installed")
class SpecCheckTest(unittest.TestCase):
    def run_check(self, parts, spec):
        try:
            check.check(parts, spec, quiet=True)
        except check.SpecError as error:
            return str(error)
        return ""

    def test_clear_parts_pass(self):
        a = named(Box(10, 10, 10), "a")
        b = named(Pos(0, 0, 10.2) * Box(10, 10, 10), "b")
        self.assertEqual(self.run_check([a, b], {"parts": {"a": {"size": [10, 10, 10]}},
                                                 "distance": [{"a": "a", "b": "b", "min": 0.1}]}), "")

    def test_stacked_parts_sharing_a_face_are_z_fighting(self):
        a = named(Box(10, 10, 10), "a")
        b = named(Pos(0, 0, 10) * Box(10, 10, 10), "b")
        error = self.run_check([a, b], {})
        self.assertIn("coplanar a x b", error)
        self.assertIn("z-fighting", error)

    def test_same_plane_side_by_side_without_area_overlap_is_fine(self):
        a = named(Box(10, 10, 10), "a")
        b = named(Pos(10, 10, 0) * Box(10, 10, 10), "b")       # corner to corner: share an edge line, no area
        self.assertEqual(self.run_check([a, b], {}), "")

    def test_side_by_side_sharing_a_whole_face_is_z_fighting(self):
        a = named(Box(10, 10, 10), "a")
        b = named(Pos(10, 0, 0) * Box(10, 10, 10), "b")
        self.assertIn("coplanar a x b", self.run_check([a, b], {}))

    def test_overlapping_volume_fails_unless_allowed(self):
        a = named(Box(10, 10, 10), "a")
        b = named(Pos(0, 0, 9) * Box(8, 8, 10), "b")            # 64 mm3 shared, no shared plane
        self.assertIn("interference a x b", self.run_check([a, b], {}))
        self.assertEqual(self.run_check([a, b], {"allow_overlap": [{"a": "a", "b": "b", "max_volume": 150}]}), "")
        self.assertIn("more than the allowed", self.run_check([a, b], {"allow_overlap": [{"a": "a", "b": "b", "max_volume": 50}]}))

    def test_embedded_support_passes_when_declared(self):
        floor = named(Box(50, 50, 2), "floor")                  # z -1..1
        post = named(Pos(0, 0, 0.5) * Cylinder(3, 4), "post")   # z -1.5..2.5: sticks through, no shared plane
        spec = {"allow_overlap": [{"a": "floor", "b": "post", "max_volume": 200}]}
        self.assertEqual(self.run_check([floor, post], spec), "")

    def test_size_distance_and_within_rules(self):
        a = named(Box(10, 20, 30), "a")
        b = named(Pos(0, 0, 40) * Box(10, 10, 10), "b")
        spec = {"parts": {"a": {"size": [10, 20, 31], "tol": 0.1}}}
        self.assertIn("Z=30.00 (want 31)", self.run_check([a, b], spec))
        self.assertIn("want 7", self.run_check([a, b], {"distance": [{"a": "a", "b": "b", "equals": 7}]}))
        self.assertIn("outside", self.run_check([a, b], {"within": {"b": {"z": [0, 20]}}}))
        self.assertEqual(self.run_check([a, b], {"parts": {"a": {"size": [10, None, 30]}},
                                                 "within": {"b": {"z": [30, 60]}},
                                                 "distance": [{"a": "a", "b": "b", "equals": 20, "tol": 0.01}]}), "")

    def test_overall_accepts_several_groups(self):
        a = named(Box(10, 10, 10), "a")
        b = named(Pos(30, 0, 0) * Box(10, 10, 10), "b")
        groups = [{"name": "both", "parts": ["a", "b"], "size": [40, 10, 10]},
                  {"name": "only a", "parts": ["a"], "size": [10, None, None]}]
        self.assertEqual(self.run_check([a, b], {"overall": groups}), "")
        groups[0]["size"] = [41, 10, 10]
        self.assertIn("size both", self.run_check([a, b], {"overall": groups}))
        self.assertEqual(self.run_check([a, b], {"overall": {"parts": ["a"], "size": [10, 10, 10]}}), "")

    def test_align_checks_flush_faces(self):
        a = named(Pos(5, 0, 0) * Box(10, 10, 10), "a")          # x 0..10
        flush = {"align": [{"part": "a", "axis": "x", "side": "min", "to": 0}]}
        self.assertEqual(self.run_check([a], flush), "")
        self.assertIn("align a x-min", self.run_check([a], {"align": [{"part": "a", "axis": "x", "side": "min", "to": 1}]}))
        self.assertIn("align a x-max", self.run_check([a], {"align": [{"part": "a", "axis": "x", "side": "max", "to": 12}]}))

    def test_declared_contact_is_a_flush_seam_but_same_direction_still_fails(self):
        a = named(Box(10, 10, 10), "a")
        b = named(Pos(0, 0, 10) * Box(10, 10, 10), "b")          # butted: a's top meets b's bottom
        self.assertIn("coplanar", self.run_check([a, b], {}))
        seam = {"allow_contact": [{"a": "a", "b": "b"}]}
        self.assertEqual(self.run_check([a, b], seam), "")
        c = named(Pos(0, 0, 0) * Box(10, 10, 10), "c")           # same box on top of a: faces look the same way
        self.assertNotEqual(self.run_check([a, c], {"allow_contact": [{"a": "a", "b": "c"}]}), "")

    def test_unknown_part_in_spec_fails(self):
        a = named(Box(1, 1, 1), "a")
        self.assertIn("does not exist", self.run_check([a], {"parts": {"ghost": {"size": [1, 1, 1]}}}))


if __name__ == "__main__":
    unittest.main()
