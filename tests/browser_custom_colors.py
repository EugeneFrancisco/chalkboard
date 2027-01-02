"""Drag and keyboard custom colors, mixed selections and label focus."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import record_page_errors, running_viewer


def check(engine):
    from playwright.sync_api import expect

    with tempfile.TemporaryDirectory(prefix='chalkboard-colors-') as directory:
        root = Path(directory)
        store = Store(root)
        store.init()
        store.create_board('colors')
        store.command('colors', {'op': 'batch', 'commands': [
            {'op': 'add', 'node': {'type': 'shape', 'shape': 'rectangle', 'text': 'Box', 'x': -13}},
            {'op': 'add', 'node': {'type': 'text', 'text': 'Note', 'x': -4}},
        ]})
        with running_viewer(root, 'colors') as server:
            browser = engine.launch()
            page = browser.new_page()
            errors = record_page_errors(page)
            page.goto(server.url)
            shape, note = page.locator('.node.shape'), page.locator('.node.text')
            panel = page.locator('#color-picker')
            square = panel.locator('.color-square')

            def saved():
                expect(page.locator('#save-state')).to_have_text('Saved')
                return store.get_board('colors')

            def custom(name):
                button = page.get_by_role('button', name='Custom ' + name, exact=True)
                assert button.evaluate('b => b === b.parentElement.firstElementChild')
                assert 'gradient' in button.evaluate("b => getComputedStyle(b,'::after').backgroundImage")
                button.click()
                expect(button).to_have_attribute('aria-expanded', 'true')
                expect(square).to_be_visible()
                return button

            shape.click()
            note.click(modifiers=['Shift'])
            page.locator('#shape-style-button').click()
            solid = custom('fill color')
            before = saved()
            panel.locator('.color-hue').click()
            box = square.bounding_box()
            assert box['width'] == box['height']
            page.mouse.move(box['x'] + 1, box['y'] + 1)
            page.mouse.down()
            page.mouse.move(box['x'] + box['width'] + 10, box['y'] - 10, steps=7)
            assert saved()['revision'] == before['revision']
            expect(panel.get_by_role('slider', name='Saturation')).to_have_value('100')
            page.mouse.up()
            after = saved()
            assert after['revision'] == before['revision'] + 1
            assert [node['fill'] for node in after['nodes']] == ['#00ffff'] * 2
            expect(solid).to_have_attribute('aria-pressed', 'true')
            page.keyboard.press('Escape')
            page.locator('#undo').click()
            assert saved()['nodes'] == before['nodes']

            page.locator('#shape-style-button').click()
            for style, offset in [('striped', 35), ('cardstock', 70)]:
                button = custom(style + ' fill')
                square.click(position={'x': offset, 'y': offset})
                box, text = saved()['nodes']
                assert box['fill_style'] == style and text['fill'] == 'transparent'
                expect(button).to_have_attribute('aria-pressed', 'true')
            expect(shape.locator('img.cardstock')).to_be_attached()
            custom('border color')
            square.click(position={'x': 90, 'y': 80})
            box, text = saved()['nodes']
            assert box['border_color'] == text['border_color'] != 'transparent'
            assert box['fill_style'] == 'cardstock' and text['fill'] == 'transparent'
            page.keyboard.press('Escape')

            note.dblclick()
            page.keyboard.insert_text('First')
            page.locator('#font-color-button').click()
            custom('font color')
            square.click(position={'x': 125, 'y': 40})
            expect(note.locator('.node-text-value')).to_be_focused()
            page.keyboard.insert_text(' last')
            page.keyboard.press('Escape')
            page.keyboard.press('Enter')
            first, second = saved()['nodes']
            assert second['text'] == 'First last'
            assert second['font_color'] != first['font_color']
            assert second['border_color'] == box['border_color']
            page.reload()
            note.click()
            page.locator('#font-color-button').click()
            font = page.get_by_role('button', name='Custom font color')
            expect(font).to_have_attribute('aria-pressed', 'true')
            font.press('Enter')
            saturation = panel.get_by_role('slider', name='Saturation')
            expect(saturation).to_be_focused()
            saturation.press('ArrowRight')
            assert saved()['nodes'][1]['font_color'] != second['font_color']
            assert not errors, errors
            browser.close()
            print(engine.name, 'custom colors passed', flush=True)


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ['chromium', 'webkit']:
            check(getattr(playwright, name))
