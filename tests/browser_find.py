"""Find among board labels and real document previews without editing the board."""
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import FIXTURES, SAMPLE_FILES, record_page_errors, running_viewer


def run(engine):
    from playwright.sync_api import expect

    with tempfile.TemporaryDirectory(prefix='chalkboard-find-') as directory:
        root = Path(directory)
        for path in (SAMPLE_FILES / 'sample.xlsx', SAMPLE_FILES / 'sample.docx',
                     FIXTURES / 'paper-directory/dropout.pdf', FIXTURES / 'presentations/bell-curve.pptx'):
            shutil.copy(path, root)
        (root / 'notes').mkdir()
        (root / 'notes/field.md').write_text('# Target\n\n' + 'A paragraph.\n\n' * 80 + 'Another tar**get** here.')
        (root / 'extra.txt').write_text('Target [example].')
        store = Store(root)
        store.init()
        store.create_board('demo')
        specs = [
            {'text': 'Target and TARGET', 'x': -16, 'y': -7},
            {'type': 'shape', 'shape': 'diamond', 'text': 'target', 'x': -1, 'y': -7},
            {'file': 'notes/field.md', 'x': 15, 'y': -7},
            {'file': 'sample.xlsx'}, {'file': 'sample.docx'}, {'file': 'dropout.pdf'},
            {'file': 'bell-curve.pptx'}, {'file': 'extra.txt'},
        ]
        for i, spec in enumerate(specs):
            spec.setdefault('x', 30*i)
            spec.setdefault('y', 0)
            store.command('demo', {'op': 'add', 'node': spec})
        ids = [node['id'] for node in store.get_board('demo')['nodes']]
        store.command('demo', {'op': 'collapse', 'ids': [ids[-1]]})
        before = store.get_board('demo')
        with running_viewer(root, 'demo') as server:
            browser = engine.launch()
            page = browser.new_page(viewport={'width': 1440, 'height': 960})
            errors = record_page_errors(page)
            page.goto(server.url)
            expect(page.locator('#save-state')).to_have_text('Saved')
            field = page.get_by_role('searchbox')
            cards = page.locator('.find-result')
            scope = page.locator('.find-scope span')
            preview = page.locator('.markdown')
            world = page.locator('#world')
            initial = world.evaluate('w => w.style.transform')

            def select(*indices):
                page.evaluate('ids => Chalkboard.setSelection(ids)', [ids[i] for i in indices])
                page.keyboard.press('Meta+f')
                expect(field).to_be_focused()

            def search(text, *indices):
                return page.evaluate('([q, ids]) => Chalkboard.find.search(q,ids)',
                                     [text, [ids[i] for i in indices]])

            select(0, 1, 2)
            expect(scope).to_have_text('3 selected nodes from the Chalkboard')
            field.fill('target')
            field.press('Enter')
            expect(cards).to_have_count(5)
            expect(page.locator('.selection-outline.find-node')).to_have_count(3)
            assert world.evaluate('w => w.style.transform') == initial
            assert page.evaluate("CSS.highlights.get('find-match').size") == 5
            expect(cards.last).to_contain_text('notes/field.md')
            expect(cards.last.locator('mark')).to_have_text('target')
            cards.last.click()
            page.wait_for_function("document.querySelector('.markdown').scrollTop > 0")
            field.press('Enter')
            expect(cards.first).to_have_attribute('aria-current', 'true')
            assert preview.evaluate('p => p.scrollTop') == 0
            assert world.evaluate('w => w.style.transform') != initial
            field.press('Escape')
            expect(page.locator('#find-panel')).to_be_hidden()
            expect(page.locator('.find-node')).to_have_count(0)

            select(0)
            expect(scope).to_have_text('1 selected node from the Chalkboard')
            field.fill('target')
            page.get_by_role('button', name='Search', exact=True).click()
            expect(cards.first).to_have_attribute('aria-current', 'true')
            field.press('Enter')
            expect(cards.last).to_have_attribute('aria-current', 'true')
            field.press('Escape')
            page.evaluate('Chalkboard.setSelection([])')
            page.keyboard.press('Control+f')
            expect(scope).to_have_text('whole Chalkboard')
            field.fill('[example]')
            field.press('Enter')
            expect(cards).to_have_count(1, timeout=20000)
            expect(page.locator('.find-expanded')).to_be_hidden()
            expect(page.locator('.find-node')).to_have_css('outline-style', 'solid')
            field.press('Enter')
            expect(page.locator('.find-expanded')).to_be_visible()
            field.press('Escape')
            expect(page.locator('.find-expanded')).to_have_count(0)

            hits = search('Average accuracy', 3)
            assert hits[0]['sheet'] == 1 and hits[0]['row'] >= 1
            expect(page.get_by_role('table', name='Overview')).to_be_visible()
            expect(cards.first.locator('.find-cells')).to_be_visible()
            assert search('run-30', 3)[0]['row'] == 31
            assert page.locator('.office-excel .file-preview').evaluate('p => p.scrollTop') > 0
            assert search('Source integrity', 4)
            assert page.locator('.office-excel .file-preview').evaluate('p => p.scrollTop') == 0
            assert page.evaluate("CSS.highlights.get('find-current').size") == 1
            assert search('dashed line', 6)[0]['page'] == 2
            expect(page.get_by_label('PowerPoint slide', exact=True)).to_have_value('2')
            hits = search('dropout', 5)
            expect(page.get_by_label('PowerPoint slide', exact=True)).to_have_value('1')
            second = next(i for i, hit in enumerate(hits) if hit['page'] > 1)
            page.evaluate('i => Chalkboard.find.go(i)', second)
            number = page.get_by_label('PDF page', exact=True)
            expect(number).to_have_value(str(hits[second]['page']))
            expect(page.locator('.pdf-match.current').first).to_be_in_viewport()
            page.evaluate('Chalkboard.find.close()')
            expect(number).to_have_value('1')
            assert store.get_board('demo') == before

            # Offscreen matches in scroll view must survive canvas virtualization.
            page.evaluate("""id => Chalkboard.command({op:'update',id,changes:{pdf_view:'scroll'}})""", ids[5])
            pdf = page.locator('.pdf-preview')
            expect(pdf.locator('[data-page="1"] canvas')).to_be_attached()
            initial_top = pdf.evaluate('p => { p.scrollTop = 120; return p.scrollTop; }')
            hits = search('dropout', 5)
            page.evaluate('i => Chalkboard.find.go(i)', len(hits)-1)
            expect(pdf.locator('.pdf-match.current').first).to_be_in_viewport()
            page.evaluate('Chalkboard.find.close()')
            assert abs(pdf.evaluate('p => p.scrollTop') - initial_top) < 1

            # Searching a dirty Markdown draft must leave it unsaved and editable.
            search('Another target', 2)
            page.evaluate('Chalkboard.find.close()')
            preview.dblclick()
            draft = page.locator('textarea.markdown-source')
            draft.fill('unsaved test\nmore unsaved changes')
            page.keyboard.press('Control+f')
            field.fill('unsaved')
            field.press('Enter')
            expect(cards).to_have_count(2)
            expect(page.locator('.find-draft')).to_be_visible()
            field.press('Escape')
            expect(draft).to_be_focused()
            expect(draft).to_have_value('unsaved test\nmore unsaved changes')
            assert 'unsaved' not in (root / 'notes/field.md').read_text()
            assert not errors, errors
            browser.close()
    print(engine.name, 'find checks passed')


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ['chromium', 'webkit']:
            run(getattr(playwright, name))
