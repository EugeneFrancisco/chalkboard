"""Check circular thumbs, drag feedback and native range controls at canvas zoom."""
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from training_logs import SOURCE, TENSORBOARD, WANDB
from viewer_helpers import eventually, record_page_errors, running_viewer


def check(browser, engine):
    from playwright.sync_api import expect

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        store = Store(root)
        store.init()
        store.create_board('test')
        files = [(SOURCE / TENSORBOARD, -23, -12), (SOURCE / WANDB, 1, -12)]
        # Linux headless WebKit may lack the system H.264 decoder.
        if engine != 'webkit':
            files.append((SOURCE.parent / 'video' / 'Dog-on-the-beach.mp4', -8, 3))
        for path, x, y in files:
            shutil.copyfile(path, root / path.name)
            store.command('test', {'op': 'add', 'node': {'file': path.name, 'x': x, 'y': y}})
        with running_viewer(root, 'test') as server:
            page = browser.new_page(viewport={'width': 1440, 'height': 940})
            errors = record_page_errors(page)
            page.goto(server.url)
            expect(page.locator('.metric-line')).to_have_count(2)
            controls = page.get_by_role('slider')
            expect(controls).to_have_count(len(files))
            for zoom in (1, .75):
                page.evaluate('factor => Chalkboard.zoomAt(factor)', zoom)
                for control in controls.all():
                    if control.get_attribute('aria-label') == 'Video time':
                        page.locator('video').hover()
                    expect(control).to_be_enabled()
                    thumb = control.locator('..').locator('circle')

                    def diameter(size):
                        box = thumb.bounding_box()
                        return all(abs(box[axis] - size * zoom) < .1 for axis in ('width', 'height'))

                    assert diameter(15)
                    control.hover()
                    page.mouse.down()
                    eventually(lambda: diameter(12))
                    box = control.bounding_box()
                    page.mouse.move(box['x'] + .8 * box['width'], box['y'] + box['height']/2, steps=4)
                    assert diameter(12)
                    value = control.evaluate('el => el.valueAsNumber / Number(el.max)')
                    assert .75 < value < .95, value
                    page.mouse.up()
                    eventually(lambda: diameter(15))
                    expect(page.locator('#save-state')).to_have_text('Saved')
            page.emulate_media(reduced_motion='reduce')
            controls.first.hover()
            page.mouse.down()
            expect(controls.first.locator('..').locator('circle')).to_have_css('transition-duration', '0s')
            assert controls.first.locator('..').locator('circle').bounding_box()['height'] > 14 * zoom
            page.mouse.up()
            assert not errors, errors
            page.close()


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for engine in sys.argv[1:] or ('chromium', 'webkit'):
            browser = getattr(playwright, engine).launch()
            try:
                check(browser, engine)
                print(engine, 'sliders passed')
            finally:
                browser.close()
