"""Board clipboard, pointer placement and keyboard focus in isolated viewers."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import SAMPLE_FILES, record_page_errors, running_viewer


def run(engine):
    from playwright.sync_api import expect

    with tempfile.TemporaryDirectory(prefix='chalkboard-clipboard-') as directory:
        root = Path(directory)
        source = root / 'sample.xlsx'
        content = (SAMPLE_FILES / source.name).read_bytes()
        source.write_bytes(content)
        store = Store(root)
        store.init()
        store.create_board('copy')
        store.command('copy', {'op': 'batch', 'commands': [
            {'op': 'add', 'node': {'text': 'Draft', 'bold': True, 'x': -22, 'y': -9}},
            {'op': 'add', 'node': {'file': source.name, 'x': -12, 'y': -7, 'width': 14, 'height': 9}},
        ]})
        with running_viewer(root, 'copy') as server:
            browser = engine.launch()
            page = browser.new_page(viewport={'width': 1440, 'height': 960})
            errors = record_page_errors(page)
            page.goto(server.url)

            def saved():
                expect(page.locator('#save-state')).to_have_text('Saved')
                return store.get_board('copy')['nodes']

            def centered(count, x, y):
                selected = page.locator('.node.selected')
                expect(selected).to_have_count(count)
                boxes = [node.bounding_box() for node in selected.all()]
                for axis, size, expected in [('x', 'width', x), ('y', 'height', y)]:
                    low = min(box[axis] for box in boxes)
                    high = max(box[axis] + box[size] for box in boxes)
                    assert abs((low + high) / 2 - expected) < 1, (boxes, x, y)

            saved()
            note = page.locator('.node.text').first
            label = note.locator('.node-text-value')
            book = page.locator('.node.file').first
            book.get_by_role('button', name='Overview').click()
            expect(book.get_by_role('table', name='Overview')).to_be_visible()
            note.click()
            page.keyboard.press('Enter')
            expect(label).to_be_focused()
            assert page.evaluate('getSelection().toString()') == 'Draft'
            page.keyboard.type('Final')
            page.keyboard.press('Enter')
            expect(label).not_to_be_focused()
            assert saved()[0]['text'] == 'Final'

            book.locator('.file-header').click(modifiers=['Shift'])
            page.keyboard.press('Enter')
            expect(page.locator('[contenteditable=true]')).to_have_count(0)
            page.keyboard.press('Meta+c')
            page.mouse.move(1110, 590)
            # Move the camera under a stationary mouse after copying.
            page.mouse.wheel(55, 30)
            page.evaluate('Chalkboard.zoomAt(1.2)')
            page.keyboard.press('Meta+v')
            nodes = saved()
            centered(2, 1110, 590)
            assert len(nodes) == 4 and len({n['id'] for n in nodes}) == 4
            note1, file1, note2, file2 = nodes
            assert note2['bold'] and note2['text'] == note1['text']
            assert file2['source'] == file1['source']
            for key in ('x', 'y'):
                assert abs((file2[key]-note2[key]) - (file1[key]-note1[key])) < 1e-6
            expect(page.locator('.selected.file').get_by_role('table', name='Overview')).to_be_visible()
            page.keyboard.press('Control+z')
            assert saved() == nodes[:2]
            page.keyboard.press('Control+Shift+z')
            assert saved() == nodes

            # Right click preserves a multi-selection. Menu movement must not
            # displace the paste, even when the menu is clamped at the edge.
            note.click()
            book.locator('.file-header').click(modifiers=['Shift'])
            note.click(button='right')
            page.get_by_role('menuitem', name='Copy 2 nodes', exact=True).click()
            page.mouse.click(1390, 170, button='right')
            page.get_by_role('menuitem', name='Paste', exact=True).click()
            assert len(saved()) == 6
            centered(2, 1390, 170)

            # Copy just one, edit the original (native text copy stays inside
            # the editor), then delete it. Both pastes use the original snapshot.
            note.click(button='right')
            page.get_by_role('menuitem', name='Copy', exact=True).click()
            page.keyboard.press('Enter')
            expect(label).to_be_focused()
            page.keyboard.type('Changed')
            page.keyboard.press('Control+a')
            page.keyboard.press('Control+c')
            page.keyboard.press('Control+v')
            expect(page.locator('.node')).to_have_count(6)
            page.keyboard.press('Enter')
            page.keyboard.press('Delete')
            assert len(saved()) == 5
            for i, x in enumerate([350, 680]):
                page.mouse.move(x, 795)
                page.keyboard.press('Control+v')
                nodes = saved()
                assert len(nodes) == 6+i and nodes[-1]['text'] == 'Final'
                centered(1, x, 795)
            page.keyboard.press('Control+c')
            page.reload()
            assert saved() == nodes
            page.mouse.click(175, 125, button='right')
            expect(page.get_by_role('menuitem', name='Paste')).to_be_disabled()
            assert source.read_bytes() == content
            assert not errors, errors
            browser.close()
            print(engine.name, 'clipboard checks passed')


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ['chromium', 'webkit']:
            run(getattr(playwright, name))
