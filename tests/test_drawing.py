"""Board-owned freehand strokes, including the public command and SVG formats."""
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from chalkboard.snapshot import render_svg
from chalkboard.store import ChalkboardError, Store


class StrokeTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.store = Store(Path(root.name))
        self.store.init()
        self.store.create_board("test")

    def command(self, op, **fields):
        return self.store.command("test", dict(op=op, **fields))["nodes"]

    def test_stroke_transforms_history_and_export(self):
        points = [[0, 1], [.5, 0], [1, 1]]
        node, = self.command("add", node=dict(type="stroke", x=-2, width=4, height=3, points=points))
        self.assertEqual(self.command("undo"), [])
        self.assertEqual(self.command("redo"), [node])
        moved, = self.command("transform", nodes=[dict(id=node["id"], x=1, y=-1, height=2)])
        self.assertEqual(moved["points"], points)
        svg = ET.fromstring(render_svg(self.store.get_board("test")))
        line = svg.find("{*}polyline")
        self.assertEqual(line.get("stroke"), "black")
        self.assertEqual(line.get("stroke-width"), "2")
        self.assertEqual(line.get("points"), "24,24 72.0,-24 120,24")
        _, copy = self.command("paste", nodes=[moved], x=0, y=0)
        self.assertEqual(copy["points"], points)
        self.assertEqual(copy["x"], -2)
        self.assertEqual(copy["y"], -1)
        changed, original_copy = self.command("update", id=node["id"], changes=dict(points=points[:2]))
        self.assertEqual(changed["points"], points[:2])
        self.assertEqual(original_copy, copy)

    def test_invalid_strokes_do_not_change_the_board(self):
        for points in [None, [], [[0, 1]], [[0, 1], [1]], [[0, 0], [1.1, 1]],
                       [[0, 0], [True, 1]], [[0, 1]] * 20001]:
            with self.assertRaises(ChalkboardError):
                self.command("add", node=dict(type="stroke", points=points))
        for extra in [dict(color="#fff"), dict(stroke_width=5), dict(text="X")]:
            with self.assertRaises(ChalkboardError):
                self.command("add", node=dict(type="stroke", points=[[0, 0], [1, 1]], **extra))
        self.assertEqual(self.store.get_board("test")["nodes"], [])
