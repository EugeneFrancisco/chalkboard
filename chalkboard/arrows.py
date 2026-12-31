"""World-coordinate arrow geometry shared by board commands and SVG export.

Keep the interactive router in web/arrows.js in sync (browser_arrows.py
compares the two). Coordinates in a route are the *unrounded* corners.
"""
from itertools import product
from math import dist, sqrt

SIDES = {"left": (0, -1), "right": (0, 1), "top": (1, -1), "bottom": (1, 1)}
ENDS = ("start", "end")
EPS = 1e-7


def anchor(point, target):
    lock = point["lock"]
    axis, sign = SIDES[lock["side"]]
    if target.get("shape") in ("ellipse", "diamond"):
        lock["offset"] = .5
    u, v = (sign + 1) / 2, lock["offset"]
    if axis:
        u, v = v, u
    pos = [u * target["width"], v * target["height"]]
    if target.get("rounded"):
        # Split a rounded corner between the adjacent sides at 45 degrees.
        short = min(target["width"], target["height"])
        radius = .15 * short + min(target["stroke_width"] / 48, short / 4)
        length = target["width" if axis else "height"]
        along = pos[1-axis]
        delta = min(radius / sqrt(2), radius - min(along, length-along))
        if delta > 0:
            pos[1-axis] = radius-delta if along < length/2 else length-radius+delta
            pos[axis] -= sign * (radius - sqrt(radius**2 - delta**2))
    point.update(x=target["x"] + pos[0], y=target["y"] + pos[1])


def directions(node):
    a, b = node["start"], node["end"]
    dx, dy = b["x"] - a["x"], b["y"] - a["y"]
    axis = int(abs(dy) > abs(dx))
    sign = 1 if (dy if axis else dx) >= 0 else -1
    return [SIDES[p["lock"]["side"]] if "lock" in p else (axis, s)
            for p, s in ((a, sign), (b, -sign))]


def _crosses(a, b, box, padding=0):
    return all(max(a[i], b[i]) > box[i][0] + EPS - padding and min(a[i], b[i]) < box[i][1] - EPS + padding
               for i in (0, 1))


def route(node, index):
    a, b = ([node[key]["x"], node[key]["y"]] for key in ENDS)
    if not node["snake"] or (a == b and not any("lock" in node[key] for key in ENDS)):
        return [a, b]
    (axis, sign), (last, back) = directions(node)
    boxes = {}
    for key in ENDS:
        if lock := node[key].get("lock"):
            t = index[lock["id"]]
            boxes[lock["id"]] = [(t["x"], t["x"] + t["width"]), (t["y"], t["y"] + t["height"])]
    # Each interior segment is specified by one coordinate (x, y, x, ...
    # for a horizontal departure). The terminal segments stay on their rays.
    gap = .85 if boxes else .4
    span = (b[axis] - a[axis]) * sign
    if span > 0 and (not boxes or (axis == last and sign != back and span >= 1)):
        gap = min(gap, span / 2)

    # Reduce the lead only when a nearby facing wall leaves less room.
    for box in boxes.values():
        for tip, i, direction in ((a, axis, sign), (b, last, back)):
            clearance = (box[i][0 if direction > 0 else 1] - tip[i]) * direction
            if EPS < clearance < gap * 2 and box[1-i][0] <= tip[1-i] <= box[1-i][1]:
                gap = clearance / 2

    # A free tip can move through a target while dragging. No detour can
    # avoid crossing that box, so don't send the line around its perimeter.
    attached = [node[key].get("lock", {}).get("id") for key in ENDS]
    boxes = {key: box for key, box in boxes.items() if not any(
        owner != key and _crosses(tip, tip, box) for owner, tip in zip(attached, (a, b)))}

    def path(lines):
        points = [a]
        for i, value in enumerate((*lines, b[(axis + len(lines)) % 2])):
            p = points[-1].copy()
            p[(axis + i) % 2] = value
            points.append(p)
        points.append(b)
        return points

    best, cost = None, float("inf")

    def consider(points):
        nonlocal best, cost
        if ((points[1][axis] - a[axis]) * sign < gap - EPS or
                (points[-2][last] - b[last]) * back < gap - EPS):
            return False
        lengths = [dist(p, q) for p, q in zip(points, points[1:])]
        if min(lengths) < EPS:
            return False
        collisions = sum(_crosses(p, q, box)
                         for j, (p, q) in enumerate(zip(points, points[1:]))
                         for key, box in boxes.items()
                         if not (j == 0 and key == attached[0] or j == len(lengths)-1 and key == attached[1]))
        # Prefer daylight between parallel runs and the edge of a box.
        # The first and last runs must, of course, touch their own targets.
        grazes = sum(_crosses(p, q, box, min(.35, gap)) for p, q in zip(points[1:-2], points[2:-1])
                     for box in boxes.values())
        score = collisions * 1e9 + grazes * 1e7 + sum(lengths) + .65 * len(lengths)
        if score < cost - EPS:
            best, cost = points, score
        return not collisions

    bends = node["bends"]
    if bends and (axis + len(bends) + 1) % 2 == last:
        manual = path([a[(axis+i) % 2] + v for i, v in enumerate(bends)])
        if consider(manual):
            return manual
    if axis == last and a[1-axis] == b[1-axis] and consider([a, b]):
        return best
    if axis != last and consider(path([])):
        return best

    # Try the central aisle first, then the two stubs and clearances around
    # each attached node. Only search longer detours if simpler paths fail.
    lanes = []
    for i in (0, 1):
        values = [(a[i] + b[i]) / 2]
        if axis == i:
            values.append(a[i] + sign * gap)
        if last == i:
            values.append(b[i] + back * gap)
        for box in boxes.values():
            values.extend([box[i][0] - .85, box[i][1] + .85])
        values.extend([min(a[i], b[i]) - .85, max(a[i], b[i]) + .85])
        lanes.append(list(dict.fromkeys(values)))
    for count in ((1, 3, 5) if axis == last else (2, 4)):
        choices = [lanes[(axis+i) % 2] for i in range(count)]
        choices[0] = [v for v in choices[0] if (v-a[axis])*sign >= gap-EPS]
        choices[-1] = [v for v in choices[-1] if (v-b[last])*back >= gap-EPS]
        for lines in product(*choices):
            consider(path(lines))
        if cost < 1e7:
            break
    return best or [a, b]


def layout(node, index):
    for key in ENDS:
        if lock := node[key].get("lock"):
            anchor(node[key], index[lock["id"]])
    points = route(node, index)
    node["points"] = points
    for values, key, size in zip(zip(*points), ("x", "y"), ("width", "height")):
        node[key] = min(values)
        node[size] = max(.01, max(values) - min(values))


def svg(node):
    """Draw at 24 px per world unit, matching the viewer."""
    points = [(x*24, y*24) for x, y in node["points"]]
    color, width = node["color"], node["stroke_width"]
    parts = []

    def towards(p, q, amount):
        scale = amount / max(EPS, dist(p, q))
        return [p[i] + (q[i]-p[i])*scale for i in (0, 1)]

    def xy(p):
        return f'{p[0]} {p[1]}'

    def head(tip, neighbor):
        length = min(11, dist(tip, neighbor) * (.42 if len(points) == 2 and node["double_headed"] else .72))
        x, y = towards(tip, neighbor, length)
        dx, dy = (x-tip[0])*.52, (y-tip[1])*.52
        solid = node["head"] == "solid"
        style = f'fill="{color}" stroke="none"' if solid else 'fill="none"'
        parts.append(f'<path d="M{x-dy} {y+dx} L{xy(tip)} L{x+dy} {y-dx}{" Z" if solid else ""}" {style}/>')
        return towards(tip, neighbor, length*.8 if solid else 0)

    start = head(*points[:2]) if node["double_headed"] else points[0]
    end = head(points[-1], points[-2])
    d = f'M{xy(start)}'
    for i, p in enumerate(points[1:-1], 1):
        prev, nxt = points[i-1], points[i+1]
        radius = min(10, dist(prev, p)*(.26 if i == 1 else .5),
                     dist(nxt, p)*(.26 if i == len(points)-2 else .5))
        d += f' L{xy(towards(p, prev, radius))} Q{xy(p)} {xy(towards(p, nxt, radius))}'
    d += f' L{xy(end)}'
    return (f'<g stroke="{color}" stroke-width="{width}" stroke-linejoin="round" stroke-linecap="round">'
            f'<path d="{d}" fill="none"/>{"".join(parts)}</g>')
