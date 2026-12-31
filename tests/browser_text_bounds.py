"""Click-to-grow and drag-to-wrap text boxes on disposable boards."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import record_page_errors, running_viewer


def run(engine):
    from playwright.sync_api import expect
    with tempfile.TemporaryDirectory(prefix='chalkboard-text-') as directory:
        root = Path(directory)
        store = Store(root)
        store.init()
        store.create_board('notes')
        with running_viewer(root, 'notes') as server:
            browser = engine.launch()
            page = browser.new_page()
            errors = record_page_errors(page)
            page.goto(server.url)

            def saved(index=0):
                expect(page.locator('#save-state')).to_have_text('Saved')
                return store.get_board('notes')['nodes'][index]

            def wrapped(node):
                # Count visible lines, including soft wraps inside one text node.
                metrics = node.locator('.node-text-value').evaluate("""el => {
                    const range = document.createRange();
                    range.selectNodeContents(el);
                    const rects = [...range.getClientRects()];
                    const frame = el.closest('.node').getBoundingClientRect();
                    return [new Set(rects.map(r=>r.top)).size,
                            rects.every(r=>r.left>=frame.left-1 && r.right<=frame.right+1 &&
                                r.top>=frame.top-1 && r.bottom<=frame.bottom+1)];
                }""")
                assert metrics[0] > 1 and metrics[1], (engine.name, metrics)

            def resize(width, height):
                box = page.locator('.node.selected').bounding_box()
                corner = page.locator('.resize-handle[data-corner=se]').bounding_box()
                x, y = corner['x'] + corner['width']/2, corner['y'] + corner['height']/2
                page.mouse.move(x, y)
                page.mouse.down()
                page.mouse.move(x+width-box['width'], y+height-box['height'], steps=5)

            expect(page.locator('#save-state')).to_have_text('Saved')
            page.keyboard.press('t')
            page.mouse.click(175, 215)
            note = page.locator('.node.text').first
            label = note.locator('.node-text-value')
            expect(label).to_be_focused()
            sentence = 'Plan the next three stages of the project'
            page.keyboard.insert_text(sentence)
            assert note.bounding_box()['width'] > 300
            page.keyboard.press('Enter')
            original = saved()
            assert original['auto_size'] and original['text'] == sentence
            page.get_by_role('combobox', name='Font family').click()
            page.get_by_role('option', name='Excalifont').click()
            handwritten = saved()
            assert handwritten['auto_size'] and handwritten['font_family'] == 'Excalifont'
            assert handwritten['width'] != original['width']
            expect(label).to_have_css('font-size', '24px')
            page.locator('#undo').click()
            assert saved() == original
            resize(165, 135)
            wrapped(note)
            page.mouse.up()
            fixed = saved()
            assert not fixed['auto_size'] and fixed['font_size'] == 24
            wrapped(note)
            page.locator('#undo').click()
            assert saved() == original
            page.locator('#redo').click()
            assert saved() == fixed
            note.dblclick()
            wrapped(note)
            page.keyboard.insert_text('longword' * 12)
            wrapped(note)
            page.keyboard.press('Control+b')
            page.keyboard.press('Enter')
            current = saved()
            assert current['bold'] and current['text'] == 'longword' * 12
            assert (current['width'], current['height']) == (fixed['width'], fixed['height'])
            assert label.evaluate('el => parseFloat(getComputedStyle(el).fontSize)') < 24
            resize(445, 220)
            page.mouse.up()
            saved()
            expect(label).to_have_css('font-size', '24px')

            # Draw backwards at non-default zoom, then keep the same bounds
            # while editing, formatting, saving, and reopening the board.
            page.evaluate('Chalkboard.zoomAt(1.25)')
            page.keyboard.press('t')
            page.mouse.move(1000, 475)
            page.mouse.down()
            page.mouse.move(760, 325, steps=5)
            expect(page.locator('#marquee')).to_be_visible()
            page.mouse.up()
            box = page.locator('.node.text').last
            expect(box.locator('.node-text-value')).to_be_focused()
            page.keyboard.insert_text(sentence)
            wrapped(box)
            page.keyboard.press('Enter')
            initial = saved(1)
            assert initial['width'] == 8 and initial['height'] == 5, initial
            assert not initial['auto_size'] and initial['fill'] == initial['border_color'] == 'transparent'
            size = page.get_by_role('spinbutton', name='Font size')
            size.fill('36')
            size.press('Enter')
            assert saved(1)['font_size'] == 36
            page.reload()
            wrapped(box)
            box.dblclick()
            page.keyboard.insert_text('New label')
            page.keyboard.press('Shift+Enter')
            page.keyboard.insert_text('next line')
            page.keyboard.press('Enter')
            edited = saved(1)
            assert edited['text'] == 'New label\nnext line', edited
            assert (edited['width'], edited['height']) == (8, 5)

            # A horizontal drag still leaves a usable typing area.
            page.keyboard.press('t')
            page.mouse.move(150, 550)
            page.mouse.down()
            page.mouse.move(390, 550)
            page.mouse.up()
            page.keyboard.insert_text('One line')
            page.keyboard.press('Enter')
            horizontal = saved(2)
            assert abs(horizontal['width'] - 10) < .01 and horizontal['text'] == 'One line', horizontal
            expect(box.locator('.node-text-value')).to_have_css('font-size', '24px')

            page.keyboard.press('t')
            page.mouse.move(100, 250)
            page.mouse.down()
            page.mouse.move(200, 300)
            page.keyboard.press('Escape')
            page.mouse.up()
            expect(page.locator('#marquee')).to_be_hidden()
            expect(page.locator('.node')).to_have_count(3)
            assert not errors, errors
            browser.close()
            print(engine.name, 'text bounds passed')


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ['webkit', 'chromium']:
            run(getattr(playwright, name))
