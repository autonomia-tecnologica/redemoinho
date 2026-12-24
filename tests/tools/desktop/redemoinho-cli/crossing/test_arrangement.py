"""The sizes the settings page computes from the typed millimetres, run in Node without a browser."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
SCRIPT = ROOT / "tools/desktop/redemoinho-cli/redemoinho_cli/ui/web/static/arrangement.js"

# Just enough DOM to build the section, type in its number fields and read them back.
HARNESS = """
const { readFileSync } = await import("node:fs");
const { source, values, monitors, typed } = JSON.parse(readFileSync(0, "utf8"));
const module = await import("data:text/javascript," + encodeURIComponent(readFileSync(source, "utf8")));
const inputs = [];
const node = () => ({ dataset: {}, setAttribute() {}, addEventListener() {}, append() {}, replaceChildren() {} });
globalThis.document = { createElementNS: node };
let view;
const context = {
  values, state: { monitors },
  element(tag) { const item = node(); if (tag === "input") inputs.push(item); return item; },
  changed() { view.update(); },
};
view = module.arrangement(node(), { labels: {} }, context);
view.update();
const names = ["width", "height", "offset", "from", "to"];
for (const [name, value] of typed) {
  const input = inputs[names.indexOf(name)];
  input.value = String(value);
  input.onchange();
}
const fields = Object.fromEntries(names.map((name, index) => [name, inputs[index].value]));
console.log(JSON.stringify({ values, fields }));
"""

MONITOR = {"name": "A", "x": 0, "y": 0, "width": 1920, "height": 1080,
           "width_mm": 600, "height_mm": 340}


def page(edge="bottom", typed=()):
    values = {"target": {"width_mm": 300, "height_mm": 190, "offset_mm": 0, "screens": []},
              "crossing": {"output": "A", "edge": edge, "from_mm": 0, "to_mm": 100,
                           "monitor_width_mm": None}}
    request = {"source": str(SCRIPT), "values": values, "monitors": [MONITOR], "typed": list(typed)}
    result = subprocess.run(["node", "--input-type=module", "-e", HARNESS], input=json.dumps(request),
                            capture_output=True, text=True, timeout=30, check=True)
    return json.loads(result.stdout)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ArrangementTest(unittest.TestCase):
    def test_typed_size_sets_the_stretch_in_millimetres_and_pixels(self):
        result = page(typed=[("width", 302.4), ("height", 196.4)])
        crossing = result["values"]["crossing"]
        self.assertEqual((crossing["from_mm"], crossing["to_mm"]), (0, 302.4))
        self.assertAlmostEqual(float(result["fields"]["to"]), 968, delta=1)

    def test_side_edge_uses_the_height_of_both_screens(self):
        result = page("left", [("height", 196.4)])
        self.assertEqual(result["values"]["crossing"]["to_mm"], 196.4)
        self.assertAlmostEqual(float(result["fields"]["to"]), 624, delta=1)

    def test_the_monitor_limits_the_stretch(self):
        for offset, expected in ((-100, (0, 202.4)), (500, (500, 600))):
            with self.subTest(offset=offset):
                result = page(typed=[("width", 302.4), ("offset", offset)])
                crossing = result["values"]["crossing"]
                self.assertEqual((crossing["from_mm"], crossing["to_mm"]), expected)

    def test_stretch_typed_in_pixels_is_stored_in_millimetres(self):
        result = page(typed=[("width", 302.4), ("from", 320), ("to", 640)])
        crossing = result["values"]["crossing"]
        self.assertEqual((crossing["from_mm"], crossing["to_mm"]), (100, 200))


if __name__ == "__main__":
    unittest.main()
