"""Selection repaint, toolbar focus and font-size selection across browsers."""
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import SAMPLE_FILES, record_page_errors, running_viewer


def run(engine):
    from playwright.sync_api import expect

    with tempfile.TemporaryDirectory(prefix='chalkboard-selection-') as directory:
        root = Path(directory)
        shutil.copyfile(SAMPLE_FILES / 'dog.jpg', root / 'dog.jpg')
        store = Store(root)
        store.init()
        store.create_board('selection')
        store.command('selection', {'op': 'batch', 'commands': [
            {'op': 'add', 'node': {'type': 'shape', 'shape': 'rectangle', 'x': -12, 'y': -3,
                                   'width': 10, 'height': 6}},
            {'op': 'add', 'node': {'file': 'dog.jpg', 'x': 2, 'y': -3, 'width': 10, 'height': 6}},
        ]})
        with running_viewer(root, 'selection') as server:
            browser = engine.launch()
            page = browser.new_page(viewport={'width': 1200, 'height': 800})
            errors = record_page_errors(page)
            page.goto(server.url)
            page.locator('.node.image img').evaluate('img => img.decode()')
            canvas = page.locator('#canvas')
            for tool in page.locator('#toolbar [data-add]').all():
                tool.click()
                expect(tool).to_have_attribute('aria-pressed', 'true')
                page.keyboard.press('Escape')
                expect(tool).to_have_attribute('aria-pressed', 'false')
                expect(canvas).to_be_focused()
                expect(canvas).to_have_css('cursor', 'default')
            page.keyboard.press('t')
            page.keyboard.press('Escape')
            expect(canvas).to_be_focused()
            page.mouse.click(60, 400)
            expect(page.locator('.node')).to_have_count(2)

            box = page.locator('#selection-box')
            # Compare only the board, excluding the changing toolbar.
            clip = {'x': 80, 'y': 200, 'width': 1040, 'height': 400}
            for zoom in (1, .73, .12, 1.5):
                page.evaluate('z => { Chalkboard.resetZoom(); Chalkboard.zoomAt(z); }', zoom)
                baseline = page.screenshot(clip=clip)
                for kind, count in [('shape', 8), ('image', 4)]:
                    page.locator('.node.' + kind).click()
                    handles = box.locator('.resize-handle')
                    assert handles.count() == count
                    # Hiding the box must invalidate the entire area of each square.
                    assert box.evaluate("""box => {
                        const bounds = box.getBoundingClientRect();
                        return [...box.querySelectorAll('.resize-handle')].every(handle => {
                            const r = handle.getBoundingClientRect();
                            return document.elementFromPoint(r.x + r.width/2, r.y + r.height/2) === handle &&
                                   r.left >= bounds.left && r.right <= bounds.right &&
                                   r.top >= bounds.top && r.bottom <= bounds.bottom &&
                                   Math.abs(r.width - 8) < .1 && Math.abs(r.height - 8) < .1;
                        });
                    }"""), (engine.name, kind, zoom)
                    assert page.screenshot(clip=clip) != baseline
                    page.mouse.move(60, 400)
                    page.mouse.down()
                    assert not box.is_visible()
                    assert page.screenshot(clip=clip) == baseline, (engine.name, kind, zoom)
                    page.mouse.up()

            page.locator('.node.shape').click()
            size = page.get_by_role('spinbutton', name='Font size')
            expect(size).to_have_value('24')
            # Double-click just after the digits, where native word selection
            # can leave only a caret. Typing must replace the entire value.
            size.dblclick(position={'x': 22, 'y': 14})
            page.keyboard.type('36')
            expect(size).to_have_value('36')
            page.keyboard.press('Enter')
            expect(page.locator('#save-state')).to_have_text('Saved')
            assert store.get_board('selection')['nodes'][0]['font_size'] == 36
            for trigger in [page.get_by_role('combobox', name='Font family'),
                            page.locator('#shape-style-button')]:
                trigger.focus()
                page.keyboard.press('Enter')
                expect(trigger).to_have_attribute('aria-expanded', 'true')
                page.keyboard.press('Escape')
                expect(trigger).to_have_attribute('aria-expanded', 'false')
                expect(canvas).to_be_focused()
                assert box.is_visible()
            assert not errors, errors
            browser.close()
            print(engine.name, 'selection and toolbar checks passed')


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ['webkit', 'chromium']:
            run(getattr(playwright, name))
