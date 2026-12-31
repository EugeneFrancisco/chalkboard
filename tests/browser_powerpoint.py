"""Read-only slide navigation in a disposable viewer."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
from xml.etree import ElementTree as ET
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import FIXTURES, record_page_errors, running_viewer


def make_deck(path, count, wide=False):
    """Use the fixture's slide parts in a temporary one-slide or repeated deck."""
    with ZipFile(FIXTURES / 'presentations' / 'bell-curve.pptx') as source, ZipFile(path, 'w') as output:
        for name in source.namelist():
            data = source.read(name)
            if name == 'ppt/presentation.xml':
                root = ET.fromstring(data)
                order = root.find('{*}sldIdLst')
                entries = list(order)
                order.clear()
                for i in range(count):
                    entry = deepcopy(entries[i % len(entries)])
                    entry.set('id', str(256 + i))
                    order.append(entry)
                if wide:
                    root.find('{*}sldSz').set('cx', '12192000')
                data = ET.tostring(root)
            output.writestr(name, data)


def check_scroll(page, root, store, server):
    from playwright.sync_api import expect

    def open_board(name):
        page.goto(server.url.split('?')[0] + '?board=' + name)
        expect(page.get_by_role('status')).to_have_text('Saved')

    store.create_board('single')
    for i, name in enumerate(['standard.pptx', 'wide.pptx']):
        make_deck(root / name, 1, wide=bool(i))
        store.command('single', {'op': 'add', 'node': {'file': name, 'x': -25 + 26*i, 'y': -10,
                                                       'powerpoint_view': 'scroll'}})
    open_board('single')
    slides = page.get_by_role('img', name='Slide 1 of 1')
    expect(slides).to_have_count(2)
    for index in range(2):
        preview = page.locator('.slide-preview').nth(index)
        expect(slides.nth(index)).to_be_in_viewport(ratio=.99)
        assert preview.evaluate('''el => el.scrollHeight === el.clientHeight && el.scrollWidth === el.clientWidth
                                  && el.offsetWidth === el.clientWidth && el.offsetHeight === el.clientHeight''')
        assert slides.nth(index).bounding_box()['width'] > 550

    store.create_board('long')
    source = root / 'long.pptx'
    make_deck(source, 12, wide=True)
    original = source.read_bytes()
    store.command('long', {'op': 'add', 'node': {'file': source.name, 'x': -12, 'y': -10, 'slide': 2}})
    open_board('long')
    preview = page.locator('.slide-preview')
    number = page.get_by_label('PowerPoint slide')

    def check(index):
        expect(number).to_have_value(str(index))
        expect(page.get_by_role('img', name=f'Slide {index} of 12')).to_be_in_viewport(ratio=.99)
        expect(page.get_by_role('status')).to_have_text('Saved')

    def switch(view):
        preview.click(button='right')
        page.get_by_role('menuitem', name=f'View PowerPoint in {view} view').click()
        expect(preview.locator('.slide-frame')).to_have_count(12 if view == 'scroll' else 1)

    check(2)
    switch('scroll')
    check(2)
    narrow = number.bounding_box()['width']
    assert narrow < 25, narrow
    number.dblclick()
    page.keyboard.type('10')
    wide = number.bounding_box()['width']
    assert wide > narrow + 3, (narrow, wide)
    page.keyboard.press('Enter')
    check(10)
    assert preview.locator('.slide-page').count() <= 5
    page.reload()
    check(10)
    expect(preview.locator('.slide-frame')).to_have_count(12)
    before = store.get_board('long')
    preview.hover()
    page.mouse.wheel(0, -32000)
    check(1)
    assert number.bounding_box()['width'] == narrow
    assert store.get_board('long') == before
    # Jump back to the saved destination without needing a new board revision.
    number.fill('10')
    number.press('Enter')
    check(10)
    page.get_by_role('button', name='Next slide').click()
    check(11)
    preview.evaluate('el => el.scrollTop = el.scrollHeight')
    check(12)
    switch('slide')
    check(12)
    node = store.get_board('long')['nodes'][0]
    assert (node['powerpoint_view'], node['slide']) == ('slide', 12)
    assert source.read_bytes() == original


def run(engine):
    from playwright.sync_api import expect

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        original = (FIXTURES / 'presentations' / 'bell-curve.pptx').read_bytes()
        source = root / 'Bell curve.PPTX'
        source.write_bytes(original)
        store = Store(root)
        store.init()
        store.create_board('demo')
        with running_viewer(root, 'demo') as server:
            browser = engine.launch(ignore_default_args=['--hide-scrollbars'])
            page = browser.new_page()
            errors = record_page_errors(page)
            page.goto(server.url)
            expect(page.get_by_role('status')).to_have_text('Saved')
            page.get_by_role('button', name='Add files or folders').click()
            page.get_by_role('treeitem').filter(has_text=source.name).click()
            page.get_by_role('button', name='Add selected').click()
            deck = page.locator('.node.powerpoint')
            number = deck.get_by_label('PowerPoint slide')
            previous = deck.get_by_role('button', name='Previous slide')
            following = deck.get_by_role('button', name='Next slide')

            def check(index, text):
                slide = deck.get_by_role('img', name=f'Slide {index} of 3')
                expect(slide).to_be_visible()
                expect(slide).to_contain_text(text)
                expect(number).to_have_value(str(index))
                expect(page.get_by_role('status')).to_have_text('Saved')
                bounds, frame = slide.bounding_box(), deck.locator('.slide-preview').bounding_box()
                assert abs(bounds['width'] / bounds['height'] - 4/3) < .01
                for axis, side in [('x', 'width'), ('y', 'height')]:
                    assert bounds[side] <= frame[side] + 1
                    assert abs(bounds[axis] + bounds[side]/2 - frame[axis] - frame[side]/2) < 1

            check(1, 'The bell curve')
            expect(previous).to_be_disabled()
            following.click()
            check(2, 'Where is the center?')
            assert deck.locator('.slide-page img').evaluate('async img => {await img.decode(); return img.naturalWidth}') == 960
            page.reload()
            check(2, 'Where is the center?')
            deck.locator('.slide-preview').click()
            page.keyboard.press('PageDown')
            check(3, '99.7%')
            expect(following).to_be_disabled()
            page.keyboard.press('PageUp')
            check(2, 'Where is the center?')
            previous.click()
            check(1, 'The bell curve')
            # Two synchronous clicks must move twice even before a fetch resolves.
            following.evaluate('button => {button.click(); button.click()}')
            check(3, '99.7%')
            number.dblclick()
            page.keyboard.type('1')
            page.keyboard.press('Enter')
            check(1, 'The bell curve')
            page.keyboard.press('Control+z')
            check(3, '99.7%')
            page.evaluate("""Chalkboard.command({op:'update',id:Chalkboard.getState().board.nodes[0].id,
                                                 changes:{width:13, height:18}})""")
            check(3, '99.7%')
            assert source.read_bytes() == original
            source.write_bytes(b'broken')
            expect(deck.locator('.slide-preview')).to_contain_text('could not be previewed', timeout=8000)
            source.write_bytes(original)
            check(3, '99.7%')
            check_scroll(page, root, store, server)
            assert not errors, errors
            browser.close()


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ('chromium', 'webkit'):
            run(getattr(playwright, name))
