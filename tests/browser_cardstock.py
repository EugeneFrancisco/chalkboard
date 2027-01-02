"""Exercise shape fills and time vector generation in a real worker."""
import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import record_page_errors, running_viewer


def benchmark(worker):
    # Time a new sheet, including geometry and SVG generation but excluding
    # worker startup, message transfer and presentation.
    return worker.evaluate("""() => {
        const results = [];
        for (const [width,height] of [[240,180],[800,600]]) {
            const times = [];
            for (let i=0; i<11; i++) {
                const start = performance.now();
                render({id:'benchmark-'+i,width,height,shape:'rectangle',inset:1,fill:'#fff2bf'});
                if (i>=2) times.push(performance.now()-start);
            }
            const ms = times.sort((a,b)=>a-b)[4].toFixed(1);
            results.push(width+'×'+height+' vector generation '+ms+' ms');
        }
        return results;
    }""")


def check(engine, measure):
    from playwright.sync_api import expect
    with tempfile.TemporaryDirectory(prefix='chalkboard-fills-') as tmp:
        root = Path(tmp)
        store = Store(root)
        store.init()
        store.create_board('fills')
        nodes = [
            dict(type='shape', shape='rectangle', x=-19, y=0, width=10, height=7.5,
                 fill='#fff2bf', font_family='Excalifont', text='Fold'),
            dict(type='shape', shape='ellipse', x=-5, y=0, width=10, height=7.5,
                 fill='#58ac7880', fill_style='cardstock', border_style='dotted'),
            dict(type='shape', shape='diamond', x=9, y=0, width=10, height=7.5,
                 fill='#fcb', fill_style='cardstock', border_style='dashed'),
            dict(type='text', x=8, y=-8, width=6, height=3, text='Note'),
        ]
        store.command('fills', {'op':'batch', 'commands':[{'op':'add', 'node':n} for n in nodes]})
        with running_viewer(root, 'fills') as server:
            browser = engine.launch()
            page = browser.new_page(viewport={'width':1440,'height':900})
            errors = record_page_errors(page)
            page.add_init_script("""window.paperJobs = 0;
                const send = Worker.prototype.postMessage;
                Worker.prototype.postMessage = function(...args) {
                    if (args[0]?.key && args[0]?.shape) window.paperJobs++;
                    return send.apply(this,args);
                }""")
            page.goto(server.url)
            saved = page.locator('#save-state')
            expect(saved).to_have_text('Saved')
            rect = page.locator('.node.rectangle')
            paper = rect.locator('img.cardstock')
            outline = rect.locator('.shape-background path')
            panel = page.locator('#shape-style')
            menu = page.locator('#shape-style-button')
            swatches = panel.locator('.fill-grid')
            solid = panel.get_by_role('group', name='Fill color')
            stripes = panel.get_by_role('group', name='Striped fill')
            cardstock = panel.get_by_role('group', name='Cardstock fill')

            def texture():
                expect(paper).to_be_attached(timeout=10000)
                return paper.evaluate('async el => { await el.decode(); return el.src; }')

            def jobs():
                return page.evaluate('paperJobs')

            for kind, alpha in [('ellipse', 128), ('diamond', 255)]:
                node = page.locator('.node.'+kind)
                image = node.locator('img.cardstock')
                expect(image).to_be_attached(timeout=15000)
                assert image.evaluate("""async el=>{
                    await el.decode();
                    const ctx = document.createElement('canvas').getContext('2d');
                    ctx.drawImage(el,0,0,246,186);
                    return [ctx.getImageData(30,30,1,1).data[3],ctx.getImageData(125,90,1,1).data[3]];
                }""") == [0, alpha]
                expect(node.locator('.shape-background path')).to_have_attribute('stroke-dasharray',
                                                                                 '0 6' if kind=='ellipse' else '8 6')
            if measure:
                for line in benchmark(page.workers[0]):
                    print(engine.name, line, flush=True)

            rect.click()
            menu.click()
            expect(swatches.locator('button')).to_have_count(22)
            for group, size in [(solid,8), (stripes,7), (cardstock,7)]:
                expect(group.locator('button')).to_have_count(size)
                expect(group.locator('button').first).to_have_class('custom-color')
                assert group.locator('button').first.bounding_box()['x'] == solid.locator('button').first.bounding_box()['x']
            assert cardstock.locator('button').evaluate_all("""buttons=>buttons.every(b=>
                !b.textContent && getComputedStyle(b,'::after').backgroundImage.includes('/icons/cardstock.svg'))""")
            stripes.get_by_role('button', name='Cadmium Yellow').click()
            expect(rect.locator('pattern path')).to_have_attribute('stroke','#fff2bf')
            cardstock.get_by_role('button', name='Cadmium Yellow').click()
            expect(cardstock.locator('[aria-pressed=true]')).to_have_count(1)
            expect(swatches.locator('[aria-pressed=true]')).to_have_count(1)
            expect(menu.locator('pattern image')).to_have_attribute('href','/icons/cardstock.svg')
            original = texture()
            assert original.startswith('data:image/svg+xml')
            path = outline.get_attribute('d')
            assert path.count('L') > 4
            worker = page.workers[0]
            worker.evaluate('() => { self.lastSheet = Array.from(geometryCache.values()).at(-1); }')
            count = jobs()
            cardstock.get_by_role('button', name='Ultramarine Blue').click()
            expect(saved).to_have_text('Saved')
            assert original != texture()
            assert path == outline.get_attribute('d')
            assert worker.evaluate('lastSheet === Array.from(geometryCache.values()).at(-1)')
            assert jobs() == count+1
            stripes.get_by_role('button', name='Black').click()
            expect(saved).to_have_text('Saved')
            state = store.get_board('fills')['nodes'][0]
            assert (state['fill'],state['fill_style']) == ('#e1e2e1','striped')
            page.keyboard.press('Escape')
            page.locator('#undo').click()
            expect(saved).to_have_text('Saved')
            state = store.get_board('fills')['nodes'][0]
            assert (state['fill'],state['fill_style']) == ('#dedfff','cardstock')
            page.locator('#undo').click()
            expect(saved).to_have_text('Saved')
            assert texture() == original
            count = jobs()
            # The same paths scale through the entire zoom range without a bitmap or a new job.
            page.evaluate('Chalkboard.zoomAt(4,380,520)')
            expect(page.locator('#zoom-level')).to_have_text('400%')
            assert texture() == original
            assert paper.bounding_box()['width'] >= 960
            assert paper.evaluate("""el => {
                const xml = atob(el.src.split(',')[1]);
                return xml.includes('<linearGradient') && xml.includes('<path') && !xml.includes('<image');
            }""")
            page.evaluate('Chalkboard.zoomAt(.25,380,520)')
            # Moving and live resize do no texture work. Only release queues a job.
            rect.hover()
            page.mouse.down()
            page.mouse.move(430,560,steps=3)
            page.mouse.up()
            expect(saved).to_have_text('Saved')
            assert texture() == original
            handle = page.locator('.resize-handle[data-corner=se]')
            box = handle.bounding_box()
            handle.hover()
            page.mouse.down()
            page.mouse.move(box['x']+70,box['y']+80,steps=6)
            expect(paper).to_have_count(0)
            expect(rect.locator('.shape-background rect')).to_have_attribute('fill','#fff2bf')
            assert jobs() == count
            page.mouse.up()
            expect(saved).to_have_text('Saved')
            resized = texture()
            assert resized != original and jobs() == count+1
            expect(rect.locator('.node-text-value')).to_have_text('Fold')
            page.reload()
            expect(saved).to_have_text('Saved')
            assert texture() == resized
            rect.click()
            menu.click()
            panel.get_by_role('button', name='Rounded corners').click()
            expect(paper).to_be_attached()
            assert 'C' in outline.get_attribute('d')
            solid.get_by_role('button', name='Cadmium Yellow').click()
            expect(paper).to_have_count(0)
            expect(rect.locator('.shape-background rect')).to_have_attribute('fill','#fff2bf')
            page.keyboard.press('Escape')
            page.locator('.node.text').click()
            menu.click()
            expect(cardstock).to_be_hidden()
            expect(stripes).to_be_hidden()
            page.keyboard.press('Escape')
            rect.click(modifiers=['Shift'])
            menu.click()
            cardstock.get_by_role('button', name='Black').click()
            expect(saved).to_have_text('Saved')
            shape, _, _, note = store.get_board('fills')['nodes']
            assert shape['fill_style'] == 'cardstock' and shape['fill'] == '#e1e2e1'
            assert 'fill_style' not in note and note['fill'] == 'transparent'
            assert not errors, errors
            browser.close()
            print(engine.name, 'shape fills passed', flush=True)


if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    parser = argparse.ArgumentParser()
    parser.add_argument('engines', nargs='*', default=['chromium','webkit'])
    parser.add_argument('--benchmark', action='store_true')
    args = parser.parse_args()
    with sync_playwright() as playwright:
        for name in args.engines:
            check(getattr(playwright,name),args.benchmark)
