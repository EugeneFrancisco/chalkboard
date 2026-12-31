"""Live moves, temporary loss, deletion and offline recovery on a real board."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from test_store import PNG
from viewer_helpers import eventually, record_page_errors, running_viewer


def run(engine):
    with tempfile.TemporaryDirectory(prefix='chalkboard-moves-') as directory:
        parent = Path(directory).resolve()
        root = parent / 'workspace'
        folder = root / 'photos'
        folder.mkdir(parents=True)
        image = folder / 'picture.png'
        image.write_bytes(PNG)
        store = Store(root)
        store.init()
        # A removed node still has a source ID in the shared workspace.
        previous = root / image.name
        previous.write_bytes(PNG)
        store.create_board('previous')
        prior = store.command('previous', {'op': 'add', 'node': {'file': str(previous)}})['nodes'][0]
        store.command('previous', {'op': 'remove', 'ids': [prior['id']]})
        previous.unlink()
        store.init()
        store.create_board('moves')
        store.command('moves', {'op': 'add', 'node': {'file': str(image)}})
        store.command('moves', {'op': 'add', 'node': {'file': str(folder), 'x': -12}})
        browser = engine.launch()
        page = browser.new_page()
        errors = record_page_errors(page)
        photo = page.locator('.node.image')
        with running_viewer(root, 'moves') as server:
            page.goto(server.url)
            eventually(lambda: page.evaluate("document.querySelector('.node.image img')?.naturalWidth > 0"))
            original = photo.locator('img').element_handle()
            # Move one level up to the earlier node's path. Keep the decoded
            # image mounted, then force a fresh download from the resolved path.
            image = image.rename(previous)
            eventually(lambda: page.evaluate("path => Chalkboard.getState().board.nodes[0].source.path === path", str(image)))
            assert original.evaluate('img => img.isConnected && img.naturalWidth > 0')
            page.reload()
            eventually(lambda: page.evaluate("document.querySelector('.node.image img')?.naturalWidth > 0"))
            original = photo.locator('img').element_handle()
            # Leave the workspace for a whole poll to force an unsuccessful lookup.
            away = image.rename(parent / 'away.png')
            eventually(lambda: page.evaluate('!Chalkboard.getState().board.nodes[0].source.exists'))
            assert original.evaluate('img => img.isConnected && img.naturalWidth > 0')
            assert not page.locator('.missing').count()
            moved = away.rename(root / 'returned.png')
            eventually(lambda: page.evaluate("Chalkboard.getState().board.nodes[0].source.name === 'returned.png'"))
            assert original.evaluate("img => img.isConnected && img.alt === 'returned.png'")
            image = moved.rename(folder / 'returned.png')
            eventually(lambda: page.evaluate("path => Chalkboard.getState().board.nodes[0].source.path === path", str(image)))
            assert original.evaluate('img => img.isConnected')

        renamed = folder.rename(root / 'archive')
        with running_viewer(root, 'moves') as server:
            page.goto(server.url)
            eventually(lambda: page.evaluate("document.querySelector('.node.image img')?.naturalWidth > 0"))
            renamed = renamed.rename(root / 'new archive')
            page.locator('.node.folder').dblclick()
            page.get_by_role('treeitem', name='returned.png').wait_for(timeout=5000)
            assert 'new archive' in page.locator('#file-breadcrumbs').inner_text()
            page.locator('#files-close').click()
            (renamed / 'returned.png').unlink()
            page.locator('.node.image.missing').wait_for(timeout=9000)
            assert 'returned.png can’t be found.' in photo.inner_text()
            assert not errors, errors
        browser.close()
        print(engine.name, 'moving files passed')


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ['chromium', 'webkit']:
            run(getattr(playwright, name))
