"""Real pointer gestures plus parity between live and persisted arrow geometry."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard import arrows
from chalkboard.store import Store
from test_arrows import cases
from viewer_helpers import record_page_errors, running_viewer


def check_routes(page):
    samples = []
    for targets, start, end in cases():
        arrow = dict(type="arrow", start=start, end=end, snake=True, bends=[],
                     double_headed=True, color="#292d2a", stroke_width=2, head="open")
        arrows.layout(arrow, {n["id"]: n for n in targets})
        samples.append([*targets, arrow])
    page.evaluate("""samples => {
      for (const nodes of samples) {
        const n=nodes.at(-1), expected=n.points;
        Arrows.refresh(nodes);
        if(n.points.length!==expected.length ||
           n.points.some((p,i)=>p.some((v,j)=>Math.abs(v-expected[i][j])>1e-6)))
          throw Error(JSON.stringify({expected,n}));
        const div=document.createElement('div');
        Arrows.draw(div,n);
        const path=div.querySelector('.arrow-line');
        if(!(path.getTotalLength()>0) || (path.getAttribute('d').match(/Q/g)||[]).length!==expected.length-2)
          throw Error('Invalid curve '+path.outerHTML);
      }
    }""", samples)


def run(engine):
    from playwright.sync_api import expect

    with tempfile.TemporaryDirectory(prefix="chalkboard-arrows-") as tmp:
        root = Path(tmp)
        store = Store(root)
        store.init()
        store.create_board("arrows")
        source = root / "notes.txt"
        source.write_text("Keep this text.")
        store.command("arrows", dict(op="add", node=dict(file=source.name, x=-16, y=-7, width=8, height=5)))
        store.command("arrows", dict(op="add", node=dict(type="shape", shape="ellipse", x=8, y=2,
                                                         width=8, height=5)))
        with running_viewer(root, "arrows") as server:
            browser = engine.launch()
            page = browser.new_page(viewport=dict(width=1200, height=840))
            errors = record_page_errors(page)
            page.goto(server.url)
            page.set_default_timeout(5000)

            def saved():
                expect(page.locator("#save-state")).to_have_text("Saved")
                return store.get_board("arrows")["nodes"]

            def drag(a, b):
                page.mouse.move(*a)
                page.mouse.down()
                page.mouse.move(*b, steps=6)
                page.mouse.up()

            def handle(key):
                box = page.locator(f'[data-arrow="{key}"]').bounding_box()
                return (box["x"] + box["width"]/2, box["y"] + box["height"]/2)

            def check_direction(side):
                trigger = page.locator("#arrow-style-button")
                expect(page.locator('#arrow-style [data-field="heads"] [aria-pressed="true"]')).to_have_attribute(
                    "data-value", side)
                # The miniature and actual head must agree on which side is tipped.
                for svg, tip in [(trigger.locator("svg"), trigger.locator("path[transform]")),
                                 (page.locator(".arrow.selected svg"), page.locator(".arrow.selected .arrow-head"))]:
                    bounds, head = svg.bounding_box(), tip.bounding_box()
                    left = head["x"] + head["width"]/2 < bounds["x"] + bounds["width"]/2
                    assert left == (side == "left"), (engine.name, bounds, head, side)

            saved()
            check_routes(page)
            page.click("[data-add=arrow]")
            page.mouse.move(410, 324)
            expect(page.locator("#arrow-snap")).to_be_visible()
            dot = page.locator("#arrow-snap")
            assert dot.bounding_box()["width"] == 14
            assert dot.evaluate("e=>getComputedStyle(e).backgroundColor") == "rgb(18, 10, 143)"
            page.mouse.click(410, 324)
            page.mouse.move(620, 420)
            preview = page.locator(".creation-preview .arrow-line")
            expect(preview).to_have_count(1)
            initial = preview.get_attribute("d")
            assert "Q" not in initial and len(saved()) == 2
            page.mouse.move(790, 530, steps=6)
            assert preview.get_attribute("d") != initial
            page.mouse.click(790, 530)
            box, oval, n = saved()
            assert n["points"] == [[-8, -4], [8, 4.5]], n
            assert n["start"]["lock"]["offset"] == .6 and n["end"]["lock"]["offset"] == .5
            expect(page.locator(".arrow-head")).to_have_count(1)
            page.click("#arrow-style-button")
            for name in ("Snake mode", "Double-ended", "Open arrowhead"):
                page.click(f'[title="{name}"]')
            page.keyboard.press("Escape")
            n = saved()[-1]
            assert n["snake"] and n["double_headed"] and n["head"] == "open"
            expect(page.locator(".arrow-head")).to_have_count(2)
            expect(page.locator(".arrow-handle.locked")).to_have_count(2)
            assert page.locator(".arrow-handle.locked").first.bounding_box()["width"] == 12
            page.mouse.move(*handle(1))
            page.mouse.down()
            for x in [500, 414, 395, 360, 312]:
                page.mouse.move(x, 426)
                assert page.evaluate("""x => Chalkboard.selected()[0].points.some(
                  ([u], i, points)=>i && u===points[i-1][0] && Math.abs(600+24*u-x)<1
                )""", x), (engine.name, x)
            page.mouse.up()
            moved = saved()[-1]
            assert moved["points"][2][0] > -8 and moved["points"][3][0] == -12, moved
            assert moved["start"] == n["start"] and moved["end"] == n["end"]
            page.keyboard.press("Control+z")
            assert saved()[-1] == n
            drag(handle(1), (672, 426))
            n = saved()[-1]
            assert n["points"][1:3] == [[3, -4], [3, 4.5]], n
            drag(handle(0), (520, 260))
            assert len(saved()[-1]["points"]) == 6
            page.keyboard.press("Control+z")
            assert saved()[-1] == n
            page.reload()
            assert saved()[-1] == n
            # Empty space inside the bounding box must pass clicks through.
            page.mouse.click(520, 400)
            expect(page.locator(".node.selected")).to_have_count(0)
            page.mouse.click(672, 426)
            expect(page.locator(".arrow.selected")).to_have_count(1)
            drag(handle("end"), (459, 672))
            n = saved()[-1]
            assert "lock" not in n["end"] and n["points"][-2][0] == n["end"]["x"]
            drag(handle("end"), (889, 466))
            n = saved()[-1]
            assert n["end"]["lock"]["side"] == "top" and n["end"]["x"] == 12
            drag((300, 300), (348, 324))
            assert saved()[-1]["points"][0] == [-6, -3]
            page.keyboard.press("Control+a")
            page.keyboard.press("Control+c")
            page.mouse.move(680, 580)
            page.keyboard.press("Control+v")
            a, b, copy = saved()[-3:]
            assert copy["start"]["lock"]["id"] == a["id"] and copy["end"]["lock"]["id"] == b["id"]
            page.keyboard.press("Control+z")
            assert len(saved()) == 3
            page.reload()
            saved()
            page.keyboard.press("a")
            page.mouse.click(480, 228)
            page.mouse.move(720, 360)
            assert "Q" in preview.get_attribute("d")
            expect(page.locator(".creation-preview .arrow-head")).to_have_count(2)
            page.keyboard.press("Escape")
            expect(preview).to_have_count(0)
            assert len(saved()) == 3
            page.keyboard.press("a")
            drag((480, 228), (720, 228))
            assert saved()[-1]["heads"] == "both"
            page.click("#arrow-style-button")
            for name in ("Left only", "Solid arrowhead", "Straight"):
                page.click(f'[title="{name}"]')
            page.keyboard.press("Escape")
            assert saved()[-1]["heads"] == "start"
            page.keyboard.press("a")
            page.mouse.click(480, 156)
            page.mouse.move(720, 195)
            head = page.locator(".creation-preview .arrow-head")
            expect(head).to_have_count(1)
            assert head.bounding_box()["x"] < 490
            assert "Q" not in preview.get_attribute("d")
            page.mouse.click(720, 195)
            assert saved()[-1]["heads"] == "start"
            page.keyboard.press("Control+z")
            assert len(saved()) == 4
            page.mouse.click(600, 228)
            assert saved()[-1]["points"] == [[-5, -8], [5, -8]]
            check_direction("left")
            drag(handle("start"), (768, 276))
            assert saved()[-1]["points"] == [[7, -6], [5, -8]]
            check_direction("right")
            page.click("#arrow-style-button")
            page.click('[title="Left only"]')
            assert saved()[-1]["heads"] == "end"
            check_direction("left")
            page.click('[title="Right only"]')
            assert saved()[-1]["heads"] == "start"
            page.keyboard.press("Escape")
            drag(handle("end"), (960, 264))
            assert saved()[-1]["heads"] == "start"
            check_direction("left")
            page.keyboard.press("Control+z")
            saved()
            check_direction("right")
            drag(handle("end"), (768, 396))
            assert saved()[-1]["points"] == [[7, -6], [7, -1]]
            expect(page.locator('[title="Left only"]')).to_have_attribute("aria-pressed", "true")
            page.keyboard.press("Control+z")
            saved()
            # Opposite drawing orders need different endpoint updates in one batch.
            page.keyboard.press("a")
            drag((450, 338), (690, 338))
            assert saved()[-1]["heads"] == "start"
            page.keyboard.down("Shift")
            page.mouse.click(744, 252)
            page.keyboard.up("Shift")
            expect(page.locator(".arrow.selected")).to_have_count(2)
            page.click("#arrow-style-button")
            expect(page.locator('#arrow-style [data-field="heads"] [aria-pressed="true"]')).to_have_count(0)
            page.click('[title="Left only"]')
            assert [n["heads"] for n in saved()[-2:]] == ["end", "start"]
            expect(page.locator('[title="Left only"]')).to_have_attribute("aria-pressed", "true")
            page.keyboard.press("Escape")
            page.keyboard.press("Control+z")
            assert [n["heads"] for n in saved()[-2:]] == ["start", "start"]
            page.keyboard.press("Control+z")
            assert len(saved()) == 4
            page.mouse.click(744, 252)
            page.evaluate("Chalkboard.zoomAt(1.3)")
            page.mouse.move(*handle("end"))
            page.mouse.down()
            page.mouse.move(480, 675, steps=3)
            page.keyboard.press("Escape")
            page.mouse.up()
            assert saved()[-1]["points"] == [[7, -6], [5, -8]]
            assert source.read_text() == "Keep this text."
            assert not errors, errors
            browser.close()
            print(engine.name, "arrow checks passed")


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ["chromium", "webkit"]:
            run(getattr(playwright, name))
