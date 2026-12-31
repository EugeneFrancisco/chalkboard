"""Canvas zoom keeps the caret in board text and shape labels."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import record_page_errors, running_viewer


def run(engine):
    from playwright.sync_api import expect

    with tempfile.TemporaryDirectory(prefix='chalkboard-editor-zoom-') as directory:
        root = Path(directory)
        store = Store(root)
        store.init()
        store.create_board('labels')
        for node in [{'type': 'text', 'x': -12}, {'type': 'shape', 'shape': 'rectangle', 'x': 2}]:
            store.command('labels', {'op': 'add', 'node': {
                **node, 'y': -2, 'width': 10, 'height': 4, 'text': 'Replace me'}})
        with running_viewer(root, 'labels') as server:
            browser = engine.launch()
            page = browser.new_page()
            errors = record_page_errors(page)
            page.goto(server.url)
            zoom = page.locator('#zoom-level')
            for kind in ('text', 'shape'):
                node = page.locator('.node.' + kind)
                label = node.locator('.node-text-value')
                node.dblclick()
                expect(label).to_be_focused()
                page.keyboard.type('AC')
                page.keyboard.press('ArrowLeft')
                original = node.bounding_box()
                # A trackpad pinch arrives as a cancellable Ctrl-wheel event.
                # Check cancellation as well as the visible board transform.
                wheel = """(el, options) => {
                    const rect = el.getBoundingClientRect();
                    return el.dispatchEvent(new WheelEvent('wheel', {
                        cancelable: true, bubbles: true, clientX: rect.x + rect.width / 2,
                        clientY: rect.y + rect.height / 2, ...options
                    }));
                }"""
                assert label.evaluate(wheel, {'deltaY': 50})
                assert not label.evaluate(wheel, {'deltaY': -50, 'ctrlKey': True})
                expect(zoom).not_to_have_text('100%')
                assert node.bounding_box()['width'] > original['width']
                assert not page.locator('#canvas').evaluate(wheel, {'deltaY': 50, 'metaKey': True})
                expect(zoom).to_have_text('100%')
                page.locator('#zoom-in').click()
                expect(zoom).not_to_have_text('100%')
                page.locator('#zoom-out').click()
                expect(zoom).to_have_text('100%')
                expect(label).to_be_focused()
                page.keyboard.type('B')
                page.keyboard.press('Escape')
                expect(label).to_have_text('ABC')
                expect(page.locator('#save-state')).to_have_text('Saved')
            assert not errors, errors
            browser.close()
            print(engine.name, 'editor zoom passed')


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ['webkit', 'chromium']:
            run(getattr(playwright, name))
