"""Inspect NumPy files and change displayed planes in disposable workspaces."""
from pathlib import Path
import sys
import tempfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import record_page_errors, running_viewer


def run(engine):
    from playwright.sync_api import expect

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        array = np.arange(2*3*4*5*6).reshape(2, 3, 4, 5, 6)
        np.savez_compressed(root / 'example.npz', sample=array, other=np.array([1.23456789, 1e-7]))
        np.save(root / 'matrix.npy', np.arange(130*34).reshape(130, 34))
        archive = (root / 'example.npz').read_bytes()
        store = Store(root)
        store.init()
        store.create_board('demo')
        for file, x in [('example.npz', -19), ('matrix.npy', 1)]:
            store.command('demo', {'op': 'add', 'node': {'file': file, 'x': x, 'y': -6}})
        with running_viewer(root, 'demo') as server:
            browser = engine.launch()
            page = browser.new_page(viewport={'width': 1300, 'height': 800})
            errors = record_page_errors(page)
            page.goto(server.url)
            saved = page.locator('#save-state')
            node = page.get_by_role('group', name='example.npz', exact=True)
            matrix = page.get_by_role('group', name='matrix.npy', exact=True)
            cells = node.locator('.numpy-view td')

            def choose(name, option):
                node.get_by_role('combobox', name=name, exact=True).click()
                page.get_by_role('option', name=option, exact=True).click()
                expect(saved).to_have_text('Saved')
                expect(node.get_by_role('combobox', name=name, exact=True)).to_have_text(option)

            def check_slice(plane):
                expect(cells).to_have_text([str(n) for n in plane.ravel()])
                expect(saved).to_have_text('Saved')

            check_slice(array[:, :, 0, 0, 0])
            expect(node.locator('.numpy-index span')).to_have_text(['0–3', '0–4', '0–5'])
            expect(matrix.locator('.numpy-controls')).to_be_hidden()
            choose('Rows', 'D2 · 3')
            choose('Columns', 'D4 · 5')
            check_slice(array[0, :, 0, :, 0])
            for axis, value in [(1, 1), (3, 3), (5, 5)]:
                field = node.get_by_label('D%d index' % axis)
                field.fill(str(value))
                field.press('Enter')
                expect(saved).to_have_text('Saved')
                expect(field).to_have_value(str(value))
            check_slice(array[1, :, 3, :, 5])
            recipe = store.get_board('demo')['nodes'][0]['numpy']
            assert recipe == {'axes': [1, 3], 'indices': {'0': 1, '2': 3, '4': 5}, 'key': 'sample'}
            field = node.get_by_label('D1 index')
            field.fill('1.5')
            field.press('Tab')
            expect(field).to_have_value('1')
            assert store.get_board('demo')['nodes'][0]['numpy'] == recipe
            choose('Array', 'other')
            expect(cells).to_have_text(['1.2346', '1e-07'])
            expect(node.locator('.numpy-index')).to_have_count(0)
            page.locator('#undo').click()
            check_slice(array[1, :, 3, :, 5])
            page.reload()
            check_slice(array[1, :, 3, :, 5])
            matrix.get_by_label('Next rows').click()
            expect(matrix.locator('td').first).to_have_text(str(128*34))
            matrix.get_by_label('Next columns').click()
            expect(matrix.locator('td')).to_have_count(4)
            expect(matrix.locator('td').last).to_have_text('4419')
            matrix.get_by_label('Previous rows').click()
            expect(matrix.locator('td').first).to_have_text('32')
            assert (root / 'example.npz').read_bytes() == archive
            assert not errors, errors
            browser.close()
    print(engine.name, 'NumPy checks passed')


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ['chromium', 'webkit']:
            run(getattr(playwright, name))
