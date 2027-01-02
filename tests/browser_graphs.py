"""Drag workspace CSVs and NumPy slices into the graph editor and check history."""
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


def check_numpy(engine):
    import numpy as np
    from playwright.sync_api import expect

    with tempfile.TemporaryDirectory(prefix='chalkboard-array-plots-') as directory:
        root = Path(directory)
        path = 'trial data.npz'
        samples = np.array([[[1, 2, 3, 4], [1, 2, 3, 4]], [[4, 3, 2, 1], [1, 2, 3, 4]]])
        np.savez_compressed(root / path, labels=['a', 'b'], samples=samples)
        np.save(root / 'values.npy', [1., 2., 3.])
        original = (root / path).read_bytes()
        store = Store(root)
        store.init()
        store.create_board('plots')
        view = dict(key='samples', axes=[2, 0], indices={'1': 1})
        before = store.command('plots', dict(op='add', node=dict(file=path, numpy=view, x=-24, y=-4, width=13)))
        with running_viewer(root, 'plots') as server:
            browser = engine.launch()
            page = browser.new_page(viewport=dict(width=1200, height=800))
            errors = record_page_errors(page)
            page.goto(server.url)
            button = page.get_by_role('button', name='Add graph')
            editor = page.locator('#graph-editor')
            preview = editor.locator('.graph-preview svg circle')
            graph = page.locator('#nodes .graph')
            save = editor.get_by_role('button', name='Save graph')
            status = editor.get_by_role('status')
            saved = page.locator('#save-state')

            def field(name):
                return editor.get_by_role('combobox', name=name, exact=True)

            def choose(name, value):
                field(name).click()
                editor.get_by_role('option', name=value, exact=True).click()

            def rising(dots):
                return dots.evaluate_all('dots => +dots[0].getAttribute("cy") > +dots[3].getAttribute("cy")')

            # Dropping an array adopts the selected archive member and plane.
            expect(saved).to_have_text('Saved')
            page.locator('#nodes .file-header').hover()
            page.mouse.down()
            box = button.bounding_box()
            page.mouse.move(box['x'] + box['width']/2, box['y'] + box['height']/2, steps=4)
            expect(page.locator('.graph-drop-preview')).to_have_text(path)
            page.mouse.up()
            expect(field('Data')).to_have_text('Link NumPy')
            expect(editor.locator('input[name=file]')).to_have_value(path)
            expect(status).to_have_text('4 rows')
            expect(field('Array')).to_have_text('samples')
            expect(field('X')).to_have_text('c0')
            expect(field('Y')).to_have_text('c1')
            expect(preview).to_have_count(4)
            assert rising(preview)
            assert store.get_board('plots') == before
            save.click()
            dots = graph.locator('svg circle')
            expect(dots).to_have_count(4)
            expect(saved).to_have_text('Saved')
            board = store.get_board('plots')
            assert board['nodes'][0] == before['nodes'][0]
            assert board['nodes'][1]['graph'] == dict(kind='scatter', file=path, numpy=view, title='', x='c0', y='c1')
            page.reload()
            expect(dots).to_have_count(4)
            assert rising(dots)

            # Edit only the graph's slice. The original source node stays on index 1.
            graph.dblclick()
            index = editor.locator('[data-array] input[type=number]')
            index.fill('0')
            index.press('Tab')
            expect(save).to_be_enabled()
            expect(preview).to_have_count(4)
            assert not rising(preview)
            save.click()
            expect(saved).to_have_text('Saved')
            board = store.get_board('plots')
            assert board['nodes'][0] == before['nodes'][0]
            assert board['nodes'][1]['graph']['numpy'] == dict(view, indices={'1': 0})
            page.locator('#undo').click()
            expect(saved).to_have_text('Saved')
            assert store.get_board('plots')['nodes'][1]['graph']['numpy'] == view
            assert (root / path).read_bytes() == original

            # A nonnumeric default member still allows switching to another array.
            button.click()
            choose('Data', 'Link NumPy')
            choose('Workspace path', path)
            expect(status).to_contain_text('numeric')
            expect(save).to_be_disabled()
            choose('Array', 'samples')
            expect(status).to_have_text('2 rows')
            expect(save).to_be_enabled()

            # Directly linking a vector defaults to plotting against the index.
            field('Workspace path').fill('')
            choose('Workspace path', 'values.npy')
            expect(status).to_have_text('3 rows')
            expect(field('X')).to_have_text('index')
            expect(field('Y')).to_have_text('c0')
            expect(preview).to_have_count(3)
            choose('Plot', 'Histogram')
            expect(field('X')).to_have_text('c0')
            save.click()
            expect(graph.locator('svg rect')).not_to_have_count(0)
            expect(saved).to_have_text('Saved')
            recipe = store.get_board('plots')['nodes'][-1]['graph']
            assert recipe['file'] == 'values.npy' and recipe['x'] == 'c0' and 'rows' not in recipe
            assert not errors, errors
            browser.close()
            print(engine.name, 'NumPy graphs passed')


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ['chromium', 'webkit']:
            run(getattr(playwright, name))
            check_numpy(getattr(playwright, name))
