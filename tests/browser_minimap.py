"""The minimap follows live node geometry and the visible part of the camera."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import eventually, record_page_errors, running_viewer


def run(engine):
    from playwright.sync_api import expect

    with tempfile.TemporaryDirectory(prefix='chalkboard-minimap-') as directory:
        root = Path(directory)
        store = Store(root)
        store.init()
        store.create_board('map')
        # These bounds fit at exactly 100% in a 1200 x 800 window.
        nodes = [
            dict(type='shape', shape='rectangle', x=-21.25, y=-9, width=8, height=8),
            dict(type='shape', shape='ellipse', x=13.25, y=1, width=8, height=8),
            dict(type='shape', shape='diamond', x=-3, y=-3, width=6, height=6),
            dict(type='arrow', start=dict(x=-10, y=6), end=dict(x=-6, y=6)),
        ]
        store.command('map', dict(op='batch', commands=[dict(op='add', node=n) for n in nodes]))
        with running_viewer(root, 'map') as server:
            browser = engine.launch()
            page = browser.new_page(viewport=dict(width=1200, height=800), device_scale_factor=2)
            errors = record_page_errors(page)
            page.goto(server.url)
            expect(page.locator('.node')).to_have_count(4)
            toggle = page.get_by_role('button', name='Minimap')
            overview = page.locator('#minimap canvas')
            marker = page.locator('#minimap-viewport')
            expect(overview).to_be_hidden()
            page.locator('#fit').click()
            toggle.click()
            expect(toggle).to_have_attribute('aria-expanded', 'true')
            expect(page.locator('#canvas')).to_be_focused()
            assert marker.bounding_box() == overview.bounding_box()

            # Sample the silhouettes at screen positions from the real Fit view.
            def pixel(x, y):
                return overview.evaluate("""(c, [x,y]) => [...c.getContext('2d').getImageData(
                    x * c.width / innerWidth, y * c.height / innerHeight, 1, 1).data]""", [x, y])

            gray = pixel(600, 420)
            assert gray[0] == gray[1] == gray[2] and 0 < gray[0] < 255 and gray[3] == 255
            for node, solid_corner in zip(page.locator('.node.shape').all(), [True, False, False]):
                box = node.bounding_box()
                assert pixel(box['x'] + box['width']/2, box['y'] + box['height']/2) == gray
                assert pixel(box['x'] + 12, box['y'] + 12)[3] == (255 if solid_corner else 0)
            assert pixel(408, 564)[3] == 0  # Arrow midpoint

            page.mouse.move(600, 420)
            page.mouse.down()
            page.mouse.move(792, 420, steps=4)
            page.evaluate('() => new Promise(requestAnimationFrame)')
            assert pixel(600, 420)[3] == 0 and pixel(792, 420) == gray
            page.mouse.up()
            expect(page.locator('#save-state')).to_have_text('Saved')
            page.keyboard.press('Control+z')
            eventually(lambda: pixel(600, 420) == gray, "Undo did not restore the diamond")

            def pan(dx, dy):
                page.locator('#canvas').evaluate("""(el, [dx,dy]) => {
                    el.dispatchEvent(new WheelEvent('wheel', {deltaX:dx, deltaY:dy, cancelable:true}));
                    return new Promise(requestAnimationFrame);
                }""", [dx, dy])

            area = overview.bounding_box()
            page.evaluate('Chalkboard.zoomAt(2)')
            assert abs(marker.bounding_box()['width'] - area['width']/2) < .1
            pan(1780, 0)
            assert 0 < marker.bounding_box()['width'] < 2  # Still partially in view.
            pan(20, 0)
            dot = marker.bounding_box()
            assert dot['width'] == dot['height'] == 8
            assert abs(dot['x'] + 4 - area['x'] - area['width']) < .1
            pan(-3000, -1600)
            dot = marker.bounding_box()
            assert abs(dot['y'] + 4 - area['y']) < .1
            assert abs(dot['x'] + 4 - area['x'] - area['width']/4) < .1
            page.keyboard.press('f')
            assert marker.bounding_box() == area
            # Keep both outer nodes on the map even beyond the board's 12% limit.
            page.evaluate("""Chalkboard.command({op:'batch', commands:[-312,288].map(x => ({
                op:'add', node:{type:'shape', shape:'rectangle', x, y:-12, width:24, height:24}
            }))})""")
            eventually(lambda: pixel(110, 420) == pixel(1090, 420) == gray)
            assert 0 < marker.bounding_box()['width'] < .12 * area['width']
            toggle.press('Space')
            expect(overview).to_be_hidden()
            page.set_viewport_size(dict(width=360, height=720))
            toggle.press('Enter')
            expect(overview).to_be_visible()
            assert overview.bounding_box()['height'] == 2 * overview.bounding_box()['width']
            page.set_viewport_size(dict(width=1200, height=800))
            eventually(lambda: overview.bounding_box() == area)
            assert not errors, errors
            browser.close()
            print(engine.name, 'minimap passed')


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ['chromium', 'webkit']:
            run(getattr(playwright, name))
