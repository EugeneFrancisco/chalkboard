"""Inline folder navigation and nested placement in a disposable workspace."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import record_page_errors, running_viewer


def run(engine):
    from playwright.sync_api import expect

    with tempfile.TemporaryDirectory(prefix='chalkboard-folders-') as directory:
        root = Path(directory).resolve()
        folder = root / 'Projects' / 'Fieldwork'
        folder.mkdir(parents=True)
        note = folder / 'notes.txt'
        note.write_text('Observations', encoding='utf-8')
        (root / 'index.txt').touch()
        store = Store(root)
        store.init()
        store.create_board('folders')
        with running_viewer(root, 'folders') as server:
            browser = engine.launch()
            page = browser.new_page()
            errors = record_page_errors(page)
            page.goto(server.url)
            expect(page.locator('#save-state')).to_have_text('Saved')
            page.locator('#file-tool').click()
            rows = page.locator('#file-list .file-row')
            projects = rows.filter(has_text='Projects')
            fieldwork = rows.filter(has_text='Fieldwork')
            notes = rows.filter(has_text=note.name)
            crumbs = page.locator('#file-breadcrumbs')

            arrow = projects.get_by_role('button')
            arrow.dblclick()
            expect(projects).to_have_attribute('aria-expanded', 'false')
            expect(projects).to_have_attribute('aria-selected', 'false')
            expect(crumbs).to_be_hidden()
            expect(page.locator('#add-files')).to_be_disabled()

            projects.click()
            expect(projects).to_have_attribute('aria-selected', 'true')
            expect(projects).to_have_attribute('aria-expanded', 'false')
            arrow.click()
            expect(projects).to_have_attribute('aria-expanded', 'true')
            expect(crumbs).to_be_hidden()
            expect(rows.locator('.file-row-name')).to_have_text(['Projects', 'Fieldwork', 'index.txt'])
            assert (fieldwork.locator('.file-row-name').bounding_box()['x'] >
                    projects.locator('.file-row-name').bounding_box()['x'])
            projects.press('ArrowDown')
            expect(fieldwork).to_be_focused()
            projects.click()
            expect(projects).to_have_attribute('aria-expanded', 'true')
            arrow.click()
            expect(projects).to_have_attribute('aria-expanded', 'false')
            expect(fieldwork).to_be_hidden()

            arrow.click()
            # Honor a browser double-click even when the gap exceeds 200 ms.
            fieldwork.click()
            page.wait_for_timeout(300)
            page.mouse.down(click_count=2)
            page.mouse.up(click_count=2)
            expect(crumbs.locator('button')).to_have_text([root.name, 'Projects', 'Fieldwork'])
            expect(rows.locator('.file-row-name')).to_have_text([note.name])
            crumbs.get_by_role('button', name=root.name, exact=True).click()
            arrow.click()
            fieldwork.click()
            expect(notes).to_be_hidden()
            fieldwork.get_by_role('button').click()
            expect(notes).to_be_visible()

            notes.click(modifiers=['Shift'])
            expect(page.get_by_role('treeitem', selected=True)).to_have_text(['Fieldwork', note.name])
            notes.press('ArrowLeft')
            expect(fieldwork).to_be_focused()
            fieldwork.press('ArrowLeft')
            expect(notes).to_be_hidden()
            expect(page.locator('#add-files')).to_have_text('Add selected')
            fieldwork.press('ArrowRight')
            expect(notes).to_be_visible()

            fieldwork.hover()
            page.mouse.down()
            page.mouse.move(1020, 560, steps=8)
            expect(page.locator('.file-drag-preview.folder')).to_contain_text('Fieldwork')
            page.mouse.up()
            expect(page.locator('#files-dialog')).to_be_visible()
            expect(fieldwork).to_have_attribute('aria-expanded', 'true')
            expect(notes).to_be_visible()
            expect(page.locator('#save-state')).to_have_text('Saved')
            expect(page.locator('.node.folder .file-icon')).to_have_attribute('src', '/icons/folder.svg')
            node, = store.get_board('folders')['nodes']
            assert node['type'] == 'folder' and node['source']['path'] == str(folder)

            notes.click()
            page.locator('#add-files').click()
            expect(page.locator('#save-state')).to_have_text('Saved')
            assert [n['source']['path'] for n in store.get_board('folders')['nodes']] == [str(folder), str(note)]
            assert not errors, errors
            browser.close()
            print(engine.name, 'folder picker checks passed')


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ['chromium', 'webkit']:
            run(getattr(playwright, name))
