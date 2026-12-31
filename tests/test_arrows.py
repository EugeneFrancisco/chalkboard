"""Arrow geometry, board operations and snapshot coverage."""
from itertools import product
import math
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from chalkboard import arrows
from chalkboard.snapshot import render_svg
from chalkboard.store import ChalkboardError, Store


def lock(node, side, offset=.5):
    return dict(lock=dict(id=node["id"], side=side, offset=offset))


def cases():
    """Shared with the browser test to check the live router against saved state."""
    box = dict(id="a", x=0, y=0, width=4, height=4)
    for x, y in [(8, 4), (0, 8), (8, 0), (-9, -6), (5, 6), (10, -2), (4.2, 2), (0, 0)]:
        other = dict(id="b", x=x, y=y, width=4, height=4, shape="ellipse")
        for a, b in product(arrows.SIDES, repeat=2):
            yield [box, other], lock(box, a, .25), lock(other, b)
    for side in arrows.SIDES:
        yield [{**box, "rounded": True, "stroke_width": 2}], lock(box, side, .05), dict(x=8, y=6)
        for x, y in [(-7, -4), (12, 2), (0, 7), (3, -6)]:
            yield [box], lock(box, side), dict(x=x, y=y)
            yield [box], dict(x=x, y=y), lock(box, side)
    for x, y in product([0, 2, -2, .02], repeat=2):
        if x or y:
            yield [], dict(x=0, y=0), dict(x=x, y=y)


class ArrowTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.store = Store(self.root)
        self.store.init()
        self.store.create_board("test")

    def command(self, op, **kwargs):
        return self.store.command("test", dict(op=op, **kwargs))["nodes"]

    def add(self, **node):
        return self.command("add", node=node)[-1]

    def test_right_angles_clear_boxes_and_respect_terminal_directions(self):
        for boxes, start, end in cases():
            with self.subTest(boxes=boxes, start=start, end=end):
                node = dict(start=start, end=end, snake=True, bends=[])
                arrows.layout(node, {box["id"]: box for box in boxes})
                points = node["points"]
                for a, b in zip(points, points[1:]):
                    self.assertNotEqual(a[0] == b[0], a[1] == b[1], points)
                    for box in boxes:
                        if box.get("rounded") and a == points[0]:
                            continue
                        x, y = box["x"], box["y"]
                        self.assertFalse(min(a[0], b[0]) < x+4 and max(a[0], b[0]) > x
                                         and min(a[1], b[1]) < y+4 and max(a[1], b[1]) > y, points)
                for (axis, sign), tip, near in zip(arrows.directions(node), (points[0], points[-1]),
                                                   (points[1], points[-2])):
                    self.assertGreater((near[axis]-tip[axis])*sign, 0, points)
                    self.assertEqual(near[1-axis], tip[1-axis])
                for a, b, c in zip(points, points[1:], points[2:]):
                    self.assertNotEqual(a[0] == b[0], b[0] == c[0])

    def test_default_style_bends_and_svg(self):
        n = self.add(type="arrow", start=dict(x=0, y=0), end=dict(x=2, y=1))
        self.assertEqual(n["head"], "solid")
        self.assertFalse(n["snake"] or n["double_headed"])
        self.assertEqual(n["points"], [[0, 0], [2, 1]])
        self.assertEqual(render_svg(self.store.get_board("test")).count("<path "), 2)
        n = self.command("update", id=n["id"], changes=dict(snake=True, double_headed=True, head="open"))[0]
        self.assertEqual(n["points"], [[0, 0], [1, 0], [1, 1], [2, 1]])
        n = self.command("update", id=n["id"], changes=dict(bends=[1.5]))[0]
        self.assertEqual(n["points"][1:3], [[1.5, 0], [1.5, 1]])
        paths = ET.fromstring(render_svg(self.store.get_board("test"))).findall(".//{*}path")
        self.assertEqual(len(paths), 3)
        self.assertEqual(paths[0].get("d").count("Q"), 2)
        self.assertTrue(all(p.get("fill") == "none" for p in paths))
        n = self.command("update", id=n["id"], changes=dict(end=dict(x=-1, y=-4)))[0]
        self.assertEqual(n["points"], [[0, 0], [0, -2], [-1, -2], [-1, -4]])
        n = self.command("transform", nodes=[dict(id=n["id"], x=0, y=0, width=2, height=6)])[0]
        self.assertEqual(n["points"], [[2, 6], [2, 3], [0, 3], [0, 0]])

    def test_anchors_follow_instances_collapse_resize_remove_undo(self):
        source = self.root / "notes.txt"
        source.write_text("original")
        box = self.add(file=source.name, width=8, height=4)
        oval = self.add(type="shape", shape="ellipse", x=20, y=5, width=6, height=8)
        n = self.add(type="arrow", start=lock(box, "right", .25), end=lock(oval, "left", .9), snake=True)
        self.assertEqual(n["points"], [[8, 1], [14, 1], [14, 9], [20, 9]])
        n = self.command("collapse", ids=[box["id"]])[-1]
        self.assertEqual(n["points"][0], [9, 1.5])
        self.command("expand", ids=[box["id"]])
        n = self.command("update", id=box["id"], changes=dict(x=-6, y=2, width=12, height=8))[-1]
        self.assertEqual(n["points"][0], [6, 4])
        self.assertGreaterEqual(math.dist(*n["points"][:2]), .85)
        detached = self.command("remove", ids=[box["id"]])[-1]
        self.assertEqual(detached["start"], dict(x=6, y=4))
        self.assertEqual(self.command("undo")[-1], n)
        self.assertEqual(self.command("redo")[-1], detached)
        self.assertEqual(source.read_text(), "original")

    def test_rounded_corner_lock_stays_on_visible_arc(self):
        box = self.add(type="shape", rounded=True, width=10, height=8)
        n = self.add(type="arrow", start=lock(box, "right", .03), end=dict(x=15, y=-2), snake=True)
        radius = 8*.15 + 1/24
        self.assertAlmostEqual(math.dist(n["points"][0], [10-radius, radius]), radius)
        self.assertGreater(n["points"][1][0], 10)
        n = self.command("update", id=box["id"], changes=dict(rounded=False))[-1]
        self.assertEqual(n["points"][0], [10, .24])

    def test_paste_remaps_internal_and_frees_external_locks(self):
        box = self.add(type="shape")
        other = self.add(type="shape", x=20)
        n = self.add(type="arrow", start=lock(box, "right"), end=lock(other, "left"))
        arrow, copy = self.command("paste", x=0, y=10, nodes=[n, box])[-2:]
        self.assertEqual(arrow["start"]["lock"]["id"], copy["id"])
        self.assertEqual(arrow["end"], dict(x=10, y=10))
        self.assertEqual(self.command("undo")[-1], n)

    def test_start_only_style_history_and_legacy_commands(self):
        spec = dict(type="arrow", start=dict(x=0, y=0), end=dict(x=6, y=0))
        first = self.add(**spec, heads="start", snake=True)
        second = self.add(**spec, double_headed=True, head="open")
        self.assertFalse(first["double_headed"])
        self.assertEqual(second["heads"], "both")
        self.command("update", id=first["id"], changes={"head": "open"})
        self.command("remove", ids=[first["id"]])
        def recent():
            return Store(self.root).get_board("test")["arrow_style"]
        self.assertEqual(recent(), dict(heads="start", head="open", snake=True))
        self.command("undo")
        self.command("undo")
        self.assertEqual(recent(), dict(heads="both", head="open", snake=False))
        self.command("undo")
        self.assertEqual(recent(), dict(heads="start", head="solid", snake=True))
        paths = ET.fromstring(render_svg(self.store.get_board("test"))).findall(".//{*}path")
        self.assertEqual(len(paths), 2)
        self.assertGreater(float(paths[1].get("stroke-width")), 0)
        self.assertTrue(paths[0].get("d").endswith("L144 0"))
        self.command("redo")
        self.assertEqual(recent()["heads"], "both")
        self.assertEqual(self.command("update", id=second["id"], changes={"double_headed": False})[-1]["heads"], "end")
        # Earlier checkpoints have only the boolean and no remembered style.
        first.pop("heads")
        old = {"nodes": [first, second]}
        changed = {"nodes": [{**first, "head": "open"}, second]}
        self.assertEqual(arrows.recent_style(changed, [old]), dict(heads="end", head="open", snake=True))

    def test_manual_segment_may_cross_locked_file_in_both_directions(self):
        (self.root / "sample.txt").write_text("unchanged")
        file = self.add(file="sample.txt", width=8, height=6)
        box = self.add(type="shape", x=20, y=7)
        n = self.add(type="arrow", start=lock(file, "right"), end=lock(box, "left"), snake=True)
        for offset in (-3, 15):
            moved = self.command("update", id=n["id"], changes={"bends": [offset]})[-1]
            points = moved["points"]
            self.assertIn(8+offset, [a[0] for a, b in zip(points, points[1:]) if a[0] == b[0]])
            self.assertGreater(points[1][0], 8)
            self.assertLess(points[-2][0], 20)
            self.assertEqual(moved["start"], n["start"])
            self.assertEqual(moved["end"], n["end"])
            self.assertEqual(self.command("undo")[-1], n)
        self.assertEqual((self.root / "sample.txt").read_text(), "unchanged")

    def test_invalid_settings_and_rollback(self):
        spec = dict(type="arrow", start=dict(x=0, y=0), end=dict(x=1, y=1))
        existing = self.add(**spec)
        for bad in [dict(heads="right"), dict(heads="start", double_headed=True), dict(head="circle"), dict(snake=1), dict(double_headed="true"),
                    dict(start=None), dict(end=dict(y=1)), dict(bends=[False]), dict(bends=[0]*32),
                    dict(start=lock(existing, "top")), dict(end=lock(existing, "bottom", 2)),
                    dict(end=lock(existing, "bad")), dict(end=lock({"id": "missing"}, "top"))]:
            with self.subTest(bad=bad), self.assertRaises(ChalkboardError):
                self.command("batch", commands=[dict(op="add", node=dict(type="shape")),
                                                dict(op="add", node={**spec, **bad})])
        self.assertEqual(self.store.get_board("test")["nodes"], [existing])
