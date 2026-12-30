"""Optional Chromium acceptance check for read-only Office nodes."""
from pathlib import Path
import sys
import tempfile
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.server import ViewerServer
from chalkboard.store import Store


def run():
    from playwright.sync_api import expect, sync_playwright

    fixtures = Path(__file__).resolve().parent / 'fixtures' / 'demo' / 'sample-files'
    with tempfile.TemporaryDirectory(prefix='chalkboard-office-') as temporary:
        root = Path(temporary)
        sources = {name: (fixtures / name).read_bytes()
                   for name in ('sample.docx', 'sample.xlsx', 'Trip budget.xlsx')}
        for name, data in sources.items():
            (root / name).write_bytes(data)
        store = Store(root)
        store.init()
        store.create_board('office')
        store.command('office', {'op': 'add', 'node': {'file': 'sample.docx',
                       'x': -22, 'y': -8, 'width': 20, 'height': 14}})
        store.command('office', {'op': 'add', 'node': {'file': 'Trip budget.xlsx', 'x': -22, 'y': 7}})
        server = ViewerServer(root, 'office', 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True, ignore_default_args=['--hide-scrollbars'])
                page = browser.new_page(viewport={'width': 1440, 'height': 950})
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(server.url)
                expect(page.get_by_role('status')).to_have_text('Saved')
                word = page.get_by_role('group', name='sample.docx', exact=True)
                expect(word.locator('.word-page')).to_contain_text('Source integrity')
                expect(word.get_by_text('Chalkboard sample report', exact=True)).to_have_css('font-weight', '700')

                # At 498px the sample paragraph is close enough to a wrap boundary
                # that changing the font layout scale can move a word to another line.
                paragraph = word.locator('.word-page p').filter(has_text='and summary formulas.')
                def line_widths():
                    return paragraph.evaluate("""p => {
                        const range = document.createRange();
                        range.selectNodeContents(p);
                        const width = p.getBoundingClientRect().width;
                        return Array.from(range.getClientRects(), rect => Math.round(rect.width / width * 1000));
                    }""")

                panel = word.locator('.office-panel')
                for width in ('', '498px'):
                    panel.evaluate('(panel, width) => panel.style.width = width', width)
                    baseline = line_widths()
                    for zoom in (2.19, 4, .5, 1):
                        page.evaluate('(z) => {Chalkboard.resetZoom(); Chalkboard.zoomAt(z)}', zoom)
                        assert line_widths() == baseline, (width, zoom)
                panel.evaluate("panel => panel.style.width = ''")

                # One compact background surrounds the labels. Only a choice
                # between sheets needs a second background for the active one.
                single = page.get_by_role('group', name='Trip budget.xlsx', exact=True)
                costs = single.get_by_role('button', name='Costs')
                expect(costs).to_have_css('background-color', 'rgba(0, 0, 0, 0)')
                assert single.locator('.office-tabs').bounding_box()['width'] < costs.bounding_box()['width'] + 10

                page.get_by_role('button', name='Add files or folders', exact=True).click()
                page.get_by_role('option').filter(has_text='sample.xlsx').click()
                page.get_by_role('button', name='Add selected', exact=True).click()
                workbook = page.get_by_role('group', name='sample.xlsx', exact=True)
                expect(workbook.get_by_role('table', name='Measurements')).to_contain_text('run-01')
                expect(page.get_by_role('status')).to_have_text('Saved')
                before = store.get_board('office')
                overview = workbook.get_by_role('button', name='Overview')
                measurements = workbook.get_by_role('button', name='Measurements')
                selected = measurements.evaluate('tab => getComputedStyle(tab).backgroundColor')
                assert selected != 'rgba(0, 0, 0, 0)'
                expect(overview).to_have_css('background-color', 'rgba(0, 0, 0, 0)')
                overview.click()
                expect(overview).to_have_attribute('aria-pressed', 'true')
                expect(overview).to_have_css('background-color', selected)
                expect(measurements).to_have_css('background-color', 'rgba(0, 0, 0, 0)')
                expect(workbook.get_by_role('table', name='Overview')).to_contain_text('Average accuracy')
                expect(workbook.get_by_text('=AVERAGE(Measurements!B2:B31)', exact=True)).to_be_visible()
                assert store.get_board('office') == before

                measurements.focus()
                page.keyboard.press('Space')
                expect(workbook.get_by_role('table', name='Measurements')).to_be_visible()
                workbook.locator('.file-header').click(button='right')
                page.get_by_role('menuitem', name='Collapse node', exact=True).click()
                expect(workbook.get_by_role('table')).to_have_count(0)
                workbook.click(button='right')
                page.get_by_role('menuitem', name='Expand node', exact=True).click()
                expect(workbook.get_by_role('table', name='Measurements')).to_be_visible()
                expect(page.get_by_role("status")).to_have_text("Saved")
                expect(page.locator('[contenteditable=true]')).to_have_count(0)
                assert {name: (root / name).read_bytes() for name in sources} == sources
                assert not errors, errors
                browser.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
    print('Office browser checks passed.')


if __name__ == '__main__':
    run()
