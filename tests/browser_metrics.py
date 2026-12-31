"""Real local training logs, chart controls, shared history and live polling."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from training_logs import SOURCE, TENSORBOARD, WANDB
from viewer_helpers import eventually, record_page_errors, running_viewer


def check(browser):
    from playwright.sync_api import expect
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        store = Store(root)
        store.init()
        store.create_board('test')
        logs = {}
        for i, path in enumerate((TENSORBOARD, WANDB)):
            data = (SOURCE / path).read_bytes()
            copy = root / path.name
            copy.write_bytes(data[:-2])
            logs[copy] = data
            store.command('test', {'op': 'add', 'node': {'file': path.name, 'x': i*24-23, 'y': -7}})
        with running_viewer(root, 'test') as server:
            page = browser.new_page()
            page.set_default_timeout(15000)
            page.set_default_navigation_timeout(45000)
            errors = record_page_errors(page)
            page.goto(server.url)
            tb = page.locator('.node.tensorboard')
            wb = page.locator('.node.wandb')
            plot = tb.locator('.metric-chart')
            line = tb.locator('.metric-line').first

            def saved():
                expect(page.locator('#save-state')).to_have_text('Saved')
                return store.get_board('test')

            def settings():
                return saved()['nodes'][0]['metrics']

            # Both SDK files have a partial record. A poll must update both
            # charts without new history entries or a remount.
            for card in (tb, wb):
                expect(card.locator('.metric-line')).to_have_count(1)
                expect(card.locator('.metric-legend label')).to_have_attribute(
                    'title', 'train/reward · Latest raw value at step 1990')
            original = saved()
            element = plot.element_handle()
            for path, data in logs.items():
                with path.open('ab') as stream:
                    stream.write(data[-2:])
            for card in (tb, wb):
                expect(card.locator('.metric-legend label')).to_have_attribute(
                    'title', 'train/reward · Latest raw value at step 2000')
            assert element.evaluate('el => el.isConnected')
            assert saved() == original

            # Ordinary chart drags move the board node. Escape cancels
            # an armed chart zoom without affecting the layout.
            tb.get_by_label('Zoom to range').click()
            page.keyboard.press('Escape')
            expect(tb.get_by_label('Zoom to range')).to_have_attribute('aria-pressed', 'false')
            plot.hover()
            page.mouse.down()
            box = plot.bounding_box()
            page.mouse.move(box['x'] + box['width']/2 + 24, box['y'] + box['height']/2)
            page.mouse.up()
            assert abs(saved()['nodes'][0]['x'] + 22) < .05
            page.locator('#undo').click()
            expect(tb).to_have_css('left', '-552px')
            plot.dblclick()
            dialog = page.get_by_role('dialog', name='Choose metrics')
            dialog.get_by_role('searchbox').fill('eval')
            dialog.get_by_label('eval/return').check()
            dialog.get_by_text('Apply').click()
            expect(tb.locator('.metric-line')).to_have_count(2)
            assert settings()['tags'] == ['train/reward', 'eval/return']
            slider = tb.get_by_label('Smoothing')
            previous = line.get_attribute('d')
            revision = saved()['revision']
            slider.click(position={'x': 44, 'y': 6})
            assert 0 < settings()['smoothing'] < 1
            assert saved()['revision'] == revision + 1
            expect(tb.locator('.metric-raw').first).to_have_attribute('d', previous)
            assert line.get_attribute('d') != previous
            plot.hover()
            expect(tb.locator('.metric-tooltip')).to_contain_text('EMA')
            expect(tb.locator('.metric-tooltip')).to_contain_text('Step')
            tb.get_by_label('Color for train/reward').evaluate("""el => {
                el.value = '#bf4321'; el.dispatchEvent(new Event('change'));
            }""")
            expect(line).to_have_attribute('stroke', '#bf4321')
            assert settings()['colors'] == {'train/reward': '#bf4321'}
            tb.get_by_text('Time', exact=True).click()
            tb.get_by_text('Log Y', exact=True).click()
            assert settings()['x_axis'] == 'elapsed' and settings()['log_y']
            plot.hover()
            expect(tb.locator('.metric-tooltip')).to_contain_text(' s ·')
            tb.get_by_text('Log Y', exact=True).click()
            tb.get_by_text('Step', exact=True).click()

            # Pointer coordinates must be local to the plot at non-unit zoom.
            page.locator('#zoom-out').click()
            tb.get_by_label('Zoom to range').click()
            box = plot.bounding_box()
            y = box['y'] + box['height']/2
            page.mouse.move(box['x'] + box['width']*.8, y)
            page.mouse.down()
            page.mouse.move(box['x'] + box['width']*.3, y, steps=6)
            page.mouse.up()
            lo, hi = settings()['x_range']
            assert 400 < lo < 500 and 1580 < hi < 1690, (lo, hi)
            assert saved()['nodes'][0]['x'] == -23
            page.reload()
            expect(line).to_have_attribute('stroke', '#bf4321')
            tb.get_by_label('Reset zoom').click()
            assert 'x_range' not in settings()
            page.locator('#undo').click()
            expect(tb.get_by_label('Reset zoom')).to_be_enabled()
            assert settings()['x_range'] == [lo, hi]
            page.locator('#redo').click()
            expect(tb.get_by_label('Reset zoom')).to_be_disabled()
            before = saved()
            assert before['nodes'][1]['metrics'] == {}
            for path, data in logs.items():
                assert path.read_bytes() == data

            # Replace a file under the live viewer. Exercise error and missing
            # states followed by recovery, keeping the configured curves.
            source = root / TENSORBOARD.name
            source.write_bytes(b'bad checksum' * 4)
            expect(tb.locator('.metric-message')).to_contain_text('Invalid TensorBoard')
            source.unlink()
            expect(tb).to_contain_text('can’t be found')
            source.write_bytes(logs[source])
            expect(line).to_have_attribute('stroke', '#bf4321')
            assert saved() == before
            # Hold a preview while a newer file version is announced.
            # Exactly one fetch should be in flight for this node, followed
            # by a catch-up read that preserves our presentation.
            page.evaluate("""() => {
              const original = window.fetch;
              window.reads = 0;
              window.fetch = async (...args) => {
                const response = await original(...args);
                if (new URL(response.url).pathname === '/api/source' && ++window.reads === 1) {
                  await new Promise(resolve => window.releaseRead = resolve);
                }
                return response;
              };
            }""")
            source.write_bytes(logs[source][:-2])
            eventually(lambda: page.evaluate('!!window.releaseRead'))
            source.write_bytes(logs[source])
            eventually(lambda: page.evaluate(
                'Chalkboard.getState().board.nodes[0].source.size') == len(logs[source]))
            assert page.evaluate('window.reads') == 1
            page.evaluate('window.releaseRead()')
            eventually(lambda: page.evaluate('window.reads') == 2)
            expect(tb.locator('header small')).to_have_text('Step 2000')
            expect(line).to_have_attribute('stroke', '#bf4321')
            assert saved() == before
            assert not errors, errors
            page.close()


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        for engine in sys.argv[1:] or ('chromium', 'webkit'):
            browser = getattr(pw, engine).launch()
            try:
                check(browser)
                print(engine, 'metrics passed')
            finally:
                browser.close()
