"""Cross-browser regression for typing into shapes on the zoomed board."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import running_viewer


def run(engine):
    from playwright.sync_api import expect
    with tempfile.TemporaryDirectory(prefix='chalkboard-shapes-') as directory:
        root = Path(directory)
        store = Store(root)
        store.init()
        store.create_board('labels')
        shapes = [('diamond', 10, 6), ('ellipse', 8, 8), ('rectangle', 10, 4)]
        for index, (kind, width, height) in enumerate(shapes):
            store.command('labels', {'op': 'add', 'node': {
                'type': 'shape', 'shape': kind, 'x': 13*(index-1)-width/2,
                'y': -height/2, 'width': width, 'height': height}})
        with running_viewer(root, 'labels') as server:
            browser = engine.launch()
            page = browser.new_page()
            page.goto(server.url)
            expect(page.locator('#save-state')).to_have_text('Saved')
            for kind, _, _ in shapes:
                shape = page.locator('.node.' + kind)
                label = shape.locator('.node-text-value')
                box = shape.bounding_box()
                page.mouse.dblclick(box['x']+box['width']/2, box['y']+box['height']/2)
                expect(label).to_be_focused()
                for letter in 'Monday':
                    page.keyboard.type(letter)
                    # Font size alone cannot detect one letter per line.
                    lines = label.evaluate("""el => {
                        const range = document.createRange();
                        range.selectNodeContents(el);
                        return new Set([...range.getClientRects()].map(r => r.top)).size;
                    }""")
                    assert lines == 1, (engine.name, kind, letter, lines)
                expect(label).to_have_css('font-size', '24px')
                page.keyboard.press('Backspace')
                page.keyboard.type('y')
                page.keyboard.press('Enter')
                page.keyboard.type('Plan')
                page.keyboard.press('Escape')
                expect(page.locator('#save-state')).to_have_text('Saved')
                assert label.inner_text() == 'Monday\nPlan', (engine.name, kind, label.inner_text())
            page.get_by_role('combobox', name='Font family').click()
            page.get_by_role('option', name='Excalifont').click()
            expect(page.locator('#save-state')).to_have_text('Saved')
            expect(label).to_have_css('font-family', 'Excalifont')
            page.reload()
            expect(page.locator('#save-state')).to_have_text('Saved')
            expect(label).to_have_css('font-family', 'Excalifont')
            assert page.evaluate("""[...document.fonts].some(face =>
                face.family === 'Excalifont' && face.status === 'loaded')""")
            for kind, _, _ in shapes:
                assert page.locator('.node.' + kind + ' .node-text-value').inner_text() == 'Monday\nPlan'
            browser.close()
            print(engine.name, 'shape typing passed')


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ['webkit', 'chromium']:
            run(getattr(playwright, name))
