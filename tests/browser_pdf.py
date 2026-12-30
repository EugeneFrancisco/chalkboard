"""Optional Chromium check for two distinct, locally rendered PDF pages."""
from pathlib import Path
import sys
import tempfile
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.server import ViewerServer
from chalkboard.store import Store


def two_pages():
    objects = [
        '<< /Type /Catalog /Pages 2 0 R >>',
        '<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 /MediaBox [0 0 595 842] /Resources << >> >>',
        '<< /Type /Page /Parent 2 0 R /Contents 5 0 R >>',
        '<< /Type /Page /Parent 2 0 R /Contents 6 0 R >>',
    ]
    for color in ('1 0 0', '0 0 1'):
        stream = f'{color} rg 0 0 595 842 re f\n'
        objects.append(f'<< /Length {len(stream)} >>\nstream\n{stream}endstream')
    pdf = '%PDF-1.4\n'
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += f'{i} 0 obj\n{obj}\nendobj\n'
    start = len(pdf)
    pdf += 'xref\n0 7\n0000000000 65535 f \n'
    pdf += ''.join(f'{offset:010} 00000 n \n' for offset in offsets)
    return (pdf + f'trailer\n<< /Size 7 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n').encode()


def run():
    from playwright.sync_api import expect, sync_playwright

    with tempfile.TemporaryDirectory() as directory, sync_playwright() as playwright:
        root = Path(directory)
        source = root / 'long name for testing the PDF header and page controls.PDF'
        source.write_bytes(two_pages())
        store = Store(root)
        store.init()
        store.create_board('demo')
        store.command('demo', {'op': 'add', 'node': {'file': source.name, 'x': -9, 'y': -10}})
        server = ViewerServer(root, 'demo', 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            browser = playwright.chromium.launch(ignore_default_args=['--hide-scrollbars'])
            page = browser.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(server.url)

            def check(number, color):
                canvas = page.get_by_role('img', name=f'Page {number} of 2')
                expect(canvas).to_be_visible()
                assert canvas.evaluate("c => [...c.getContext('2d').getImageData(50,50,1,1).data]") == color
                expect(page.get_by_role('status')).to_have_text('Saved')

            check(1, [255, 0, 0, 255])
            page.get_by_role('button', name='Next page').click()
            check(2, [0, 0, 255, 255])
            page.reload()
            check(2, [0, 0, 255, 255])
            number = page.get_by_label('PDF page')
            number.fill('1')
            number.press('Enter')
            check(1, [255, 0, 0, 255])
            preview = page.locator('.pdf-preview')

            def switch(view):
                preview.click(button='right')
                page.get_by_role('menuitem', name=f'View PDF in {view} view').click()
                expect(page.locator('.pdf-page')).to_have_count(2 if view == 'scroll' else 1)
                expect(page.get_by_role('status')).to_have_text('Saved')

            def check_scrollbars(height, overflow):
                # Include the header and borders. Measure the gutter as well as
                # overflow, since a scrollbar can make a fitted page narrower.
                metrics = preview.evaluate('''(el, height) => {
                    if (height) el.closest('.node').style.height = height;
                    return [el.scrollHeight > el.clientHeight, el.offsetWidth > el.clientWidth,
                            el.scrollWidth > el.clientWidth, el.offsetHeight > el.clientHeight];
                }''', height)
                assert metrics == [overflow, overflow, False, False], metrics

            check_scrollbars(None, False)  # A4 at the default size
            check_scrollbars('576px', True)
            check_scrollbars('628px', False)
            switch('scroll')
            check_scrollbars('1220px', False)
            check_scrollbars('576px', True)
            preview.hover()
            page.mouse.wheel(0, 3200)
            expect(number).to_have_value('2')
            expect(page.get_by_role('img', name='Page 2 of 2')).to_be_in_viewport()
            number.dblclick()
            page.keyboard.type('1')
            page.keyboard.press('Enter')
            expect(number).to_have_value('1')
            expect(page.get_by_role('img', name='Page 1 of 2')).to_be_in_viewport()
            number.dblclick()
            page.keyboard.type('2')
            page.keyboard.press('Enter')
            expect(number).to_have_value('2')
            expect(page.get_by_role('status')).to_have_text('Saved')
            page.reload()
            expect(page.locator('.pdf-page')).to_have_count(2)
            expect(number).to_have_value('2')
            preview.evaluate('el => el.scrollTop = 0')
            expect(number).to_have_value('1')
            switch('page')
            check(1, [255, 0, 0, 255])
            assert source.read_bytes() == two_pages()
            source.write_bytes(b'invalid PDF')
            expect(page.locator('.pdf-preview')).to_have_text('PDF preview unavailable.', timeout=10000)
            source.write_bytes(two_pages())
            check(1, [255, 0, 0, 255])
            paper = Path(__file__).parent / 'fixtures' / 'paper-directory' / 'dropout.pdf'
            source.write_bytes(paper.read_bytes())
            expect(page.locator('.pdf-controls span')).not_to_have_text('/ 2')
            expect(page.locator('.pdf-page canvas')).to_be_visible()
            check_scrollbars('576px', False)
            preview.click(button='right')
            page.get_by_role('menuitem', name='View PDF in scroll view').click()
            expect(page.locator('.pdf-page').nth(9)).to_be_attached()
            number.dblclick()
            page.keyboard.type('10')
            page.keyboard.press('Enter')
            expect(page.locator('[data-page="10"] canvas')).to_be_in_viewport(timeout=10000)
            expect(number).to_have_value('10')
            expect(page.locator('[data-page="1"] canvas')).to_have_count(0)
            assert page.locator('.pdf-preview canvas').count() <= 5
            assert not errors, errors
            browser.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == '__main__':
    run()
