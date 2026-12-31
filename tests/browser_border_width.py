"""Border presets on text and shapes, including mixed selection and undo."""
from pathlib import Path
import sys
import tempfile
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.snapshot import render_svg
from chalkboard.store import Store
from viewer_helpers import record_page_errors, running_viewer


def run(engine):
    from playwright.sync_api import expect

    with tempfile.TemporaryDirectory(prefix='chalkboard-borders-') as directory:
        root = Path(directory)
        store = Store(root)
        store.init()
        store.create_board('borders')
        store.command('borders', {'op': 'batch', 'commands': [
            {'op': 'add', 'node': {'type': 'shape', 'shape': 'rectangle', 'x': -10, 'y': -1,
                                   'width': 8, 'height': 4, 'border_style': 'dashed'}},
            {'op': 'add', 'node': {'type': 'text', 'text': 'Note', 'x': 2, 'y': -1,
                                   'width': 8, 'height': 4}},
        ]})
        with running_viewer(root, 'borders') as server:
            browser = engine.launch()
            page = browser.new_page()
            errors = record_page_errors(page)
            page.goto(server.url)
            shape, note = page.locator('.node.shape'), page.locator('.node.text')
            rect, frame = shape.locator('.shape-background rect'), note.locator('.node-content')
            trigger = page.locator('#shape-style-button')
            panel = page.locator('#shape-style')
            widths = panel.get_by_role('group', name='Border thickness')
            shape.click()
            trigger.click()
            expect(widths.get_by_role('button', name='Medium border')).to_have_attribute('aria-pressed', 'true')
            widths.get_by_role('button', name='Thick border').click()
            expect(rect).to_have_attribute('stroke-width', '4')
            expect(rect).to_have_attribute('stroke-dasharray', '16 12')
            expect(trigger.locator('rect')).to_have_attribute('stroke-width', '3')
            note.click()
            trigger.click()
            widths.get_by_role('button', name='Thin border').click()
            expect(frame).to_have_css('border-top-color', 'rgba(0, 0, 0, 0)')
            panel.get_by_role('group', name='Border color').get_by_role('button', name='Black').click()
            expect(frame).to_have_css('border-top-width', '1px')
            expect(frame).to_have_css('border-top-color', 'rgb(41, 45, 42)')

            shape.click(modifiers=['Shift'])
            trigger.click()
            expect(widths.locator('[aria-pressed=true]')).to_have_count(0)
            widths.get_by_role('button', name='Medium border').click()
            expect(rect).to_have_attribute('stroke-width', '2')
            expect(frame).to_have_css('border-top-width', '2px')
            page.keyboard.press('Escape')
            page.locator('#undo').click()
            expect(page.locator('#save-state')).to_have_text('Saved')
            board = store.get_board('borders')
            assert [node['stroke_width'] for node in board['nodes']] == [4, 1]
            svg = ElementTree.fromstring(render_svg(board))
            assert [rect.get('stroke-width') for rect in svg.findall('.//{*}rect[@stroke]')] == ['4', '1']
            page.reload()
            expect(rect).to_have_attribute('stroke-width', '4')
            expect(frame).to_have_css('border-top-width', '1px')

            # A wider border should grow an auto-sized note, keeping the text intact.
            page.keyboard.press('t')
            page.mouse.click(200, 500)
            page.keyboard.insert_text('One line of text')
            page.keyboard.press('Enter')
            expect(page.locator('#save-state')).to_have_text('Saved')
            auto = page.locator('.node.text').filter(has_text='One line of text')
            before = auto.bounding_box()
            trigger.click()
            widths.get_by_role('button', name='Thick border').click()
            expect(page.locator('#save-state')).to_have_text('Saved')
            after = auto.bounding_box()
            assert after['width'] > before['width'] and after['height'] > before['height']
            expect(auto.locator('.node-text-value')).to_have_css('font-size', '24px')
            assert not errors, errors
            browser.close()
            print(engine.name, 'border presets passed')


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ['webkit', 'chromium']:
            run(getattr(playwright, name))
