"""Drag workspace CSVs into the graph editor and check bar geometry and history."""
from math import isclose
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import record_page_errors, running_viewer


def run(engine):
    from playwright.sync_api import expect

    with tempfile.TemporaryDirectory(prefix='chalkboard-graphs-') as directory:
        root = Path(directory)
        path = ' data/Net change.CSV'
        csv = root / path
        csv.parent.mkdir()
        contents = 'site,season,net\nWest,Fall,5\nEast,Spring,-4\nWest,Spring,3\nWest,Fall,2\n'
        csv.write_text(contents)
        store = Store(root)
        store.init()
        store.create_board('plots')
        original = store.command('plots', dict(op='add', node=dict(file=path, x=-21, y=-4, width=11, height=8)))
        with running_viewer(root, 'plots') as server:
            browser = engine.launch()
            page = browser.new_page(viewport=dict(width=1200, height=800))
            errors = record_page_errors(page)
            page.goto(server.url)
            node = page.locator('#nodes .file')
            button = page.get_by_role('button', name='Add graph')
            card = page.locator('body > .node.collapsed')
            editor = page.locator('#graph-editor')
            preview = editor.locator('.graph-preview')
            graph = page.locator('#nodes .graph')
            saved = page.locator('#save-state')
            expect(saved).to_have_text('Saved')
            start = node.bounding_box()

            def over_button():
                # Selecting a node adds toolbar buttons, shifting the drop target.
                box = button.bounding_box()
                page.mouse.move(box['x'] + box['width']/2, box['y'] + box['height']/2, steps=4)
                expect(card).to_have_text(csv.name)
                expect(node).to_have_css('opacity', '0')
                # Hit-test the overlap with the normally mouse-transparent card enabled.
                assert card.evaluate("""card => {
                    const toolbar = document.querySelector('#toolbar').getBoundingClientRect();
                    const rect = card.getBoundingClientRect();
                    const x = Math.max(rect.left,toolbar.left)+12, y = rect.top+4;
                    card.style.pointerEvents = 'auto';
                    const front = document.elementFromPoint(x,y);
                    card.style.pointerEvents = '';
                    return y < toolbar.bottom && x < toolbar.right && card.contains(front);
                }""")

            def choose(field, value):
                editor.get_by_role('combobox', name=field, exact=True).click()
                editor.get_by_role('option', name=value, exact=True).click()

            # Leaving restores the expanded preview at the current drag position.
            node.locator('.file-preview').hover()
            page.mouse.down()
            over_button()
            page.mouse.move(370, 260)
            expect(card).to_have_count(0)
            expect(node).to_have_css('opacity', '1')
            assert node.bounding_box()['height'] == start['height']
            assert node.bounding_box()['y'] != start['y']
            over_button()
            page.keyboard.press('Escape')
            page.mouse.up()
            expect(card).to_have_count(0)
            expect(editor).to_have_count(0)
            assert node.bounding_box() == start

            node.locator('.file-header').hover()
            page.mouse.down()
            over_button()
            page.mouse.up()
            expect(card).to_have_count(0)
            expect(editor.get_by_role('combobox', name='Data')).to_have_text('Link CSV')
            expect(editor.locator('input[name=file]')).to_have_value(path)
            expect(editor.get_by_role('status')).to_have_text('4 rows')
            assert node.bounding_box() == start
            assert store.get_board('plots') == original
            choose('Plot', 'Bar plot')
            bars = preview.locator('svg rect')
            expect(bars).to_have_count(2)
            # West totals 10, East -4. Bars meet at zero in input order.
            west, east = [bar.bounding_box() for bar in bars.all()]
            assert west['x'] < east['x']
            assert isclose(west['height']/east['height'], 2.5, abs_tol=.01)
            assert isclose(west['y']+west['height'], east['y'], abs_tol=.1)
            choose('Color', 'season')
            expect(bars).to_have_count(3)
            expect(preview.locator('.graph-legend span')).to_have_text(['Fall', 'Spring'])
            editor.get_by_role('button', name='Save graph').click()
            expect(graph.locator('svg rect')).to_have_count(3)
            expect(saved).to_have_text('Saved')
            board = store.get_board('plots')
            assert board['revision'] == original['revision'] + 1
            assert board['nodes'][0] == original['nodes'][0]
            assert board['nodes'][1]['graph'] == dict(kind='bar', file=path, title='', x='site', y='net', color='season')

            page.reload()
            expect(graph.locator('svg rect')).to_have_count(3)
            graph.dblclick()
            expect(editor.get_by_role('combobox', name='Plot')).to_have_text('Bar plot')
            expect(bars).to_have_count(3)
            editor.get_by_role('button', name='Close').click()
            page.locator('#undo').click()
            expect(graph).to_have_count(0)
            assert store.get_board('plots')['nodes'] == original['nodes']

            # A collapsed source stays collapsed even if the graph dialog is canceled.
            node.click()
            page.locator('#collapse').click()
            expect(page.locator('#nodes .collapsed')).to_have_count(1)
            expect(saved).to_have_text('Saved')
            collapsed = store.get_board('plots')
            node.hover()
            page.mouse.down()
            over_button()
            page.mouse.up()
            expect(editor.locator('input[name=file]')).to_have_value(path)
            editor.get_by_role('button', name='Close').click()
            expect(page.locator('#nodes .collapsed')).to_have_count(1)
            assert store.get_board('plots') == collapsed

            # Releasing off the button still commits an ordinary move.
            node.hover()
            page.mouse.down()
            over_button()
            page.mouse.move(410, 300)
            page.mouse.up()
            expect(card).to_have_count(0)
            expect(editor).to_have_count(0)
            expect(saved).to_have_text('Saved')
            moved = store.get_board('plots')
            assert moved['revision'] == collapsed['revision'] + 1
            assert moved['nodes'][0]['x'] != collapsed['nodes'][0]['x']
            assert moved['nodes'][0]['collapsed']

            # A normal click starts fresh. Numeric-looking labels remain distinct.
            button.click()
            expect(editor.get_by_role('combobox', name='Data')).to_have_text('Type or paste')
            choose('Plot', 'Bar plot')
            editor.locator('textarea').fill('id,count\n01,1\n1,2\n')
            expect(bars).to_have_count(2)
            expect(preview.get_by_text('01', exact=True)).to_be_visible()
            editor.locator('textarea').fill('id,count\n01,invalid\n')
            expect(editor.get_by_role('status')).to_have_text('Choose a numeric Y column.')
            expect(editor.get_by_role('button', name='Save graph')).to_be_disabled()
            assert csv.read_text() == contents
            assert not errors, errors
            browser.close()
            print(engine.name, 'graphs passed')


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ['chromium', 'webkit']:
            run(getattr(playwright, name))
