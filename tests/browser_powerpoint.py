"""Read-only slide navigation in a disposable viewer."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import FIXTURES, record_page_errors, running_viewer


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
            browser = engine.launch()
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
            assert not errors, errors
            browser.close()


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ('chromium', 'webkit'):
            run(getattr(playwright, name))
