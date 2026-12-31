"""Exercise shape fills and time the two static noise passes in a real worker."""
import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import record_page_errors, running_viewer


def benchmark(worker):
    # Invoke the shipped routines in their normal execution context. Timings
    # exclude the worker launch, geometry, canvas readback and presentation.
    return worker.evaluate("""() => {
        const results = [];
        for (const [w,h] of [[240,180],[800,600]]) {
            const image = new ImageData(w,h);
            function median(run) {
                const times = [];
                for (let i=0; i<11; i++) {
                    const start = performance.now();
                    run(i);
                    if (i>=2) times.push(performance.now()-start);
                }
                return times.sort((a,b)=>a-b)[4].toFixed(1);
            }
            const warp = median(seed=>displace(image,seed,1));
            const paper = median(seed=>grain(image,seed,1,2));
            results.push(w+'×'+h+' displacement '+warp+' ms, grain '+paper+' ms');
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
                    if (args[0]?.paper_grain !== undefined) window.paperJobs++;
                    return send.apply(this,args);
                }""")
            page.goto(server.url)
            saved = page.locator('#save-state')
            expect(saved).to_have_text('Saved')
            rect = page.locator('.node.rectangle')
            paper = rect.locator('canvas')
            outline = rect.locator('.shape-background path')
            panel = page.locator('#shape-style')
            menu = page.locator('#shape-style-button')
            grain = page.get_by_role('slider', name='Paper grain')

            def texture():
                expect(paper).to_be_attached(timeout=10000)
                return paper.evaluate('canvas => canvas.toDataURL()')

            def jobs():
                return page.evaluate('paperJobs')

            for kind, alpha in [('ellipse', 128), ('diamond', 255)]:
                node = page.locator('.node.'+kind)
                canvas = node.locator('canvas')
                expect(canvas).to_be_attached(timeout=15000)
                # Sample through drawImage so the display canvas can use bitmaprenderer.
                assert canvas.evaluate("""el=>{
                    const ctx = document.createElement('canvas').getContext('2d');
                    ctx.drawImage(el,0,0);
                    return [ctx.getImageData(30,30,1,1).data[3],ctx.getImageData(125,90,1,1).data[3]];
                }""") == [0, alpha]
                expect(node.locator('.shape-background path')).to_have_attribute('stroke-dasharray',
                                                                                 '0 6' if kind=='ellipse' else '8 6')
            if measure:
                for line in benchmark(page.workers[0]):
                    print(engine.name, line, flush=True)

            rect.click()
            menu.click()
            panel.get_by_role('button', name='Striped fill').click()
            expect(rect.locator('pattern path')).to_have_attribute('stroke','#fff2bf')
            expect(grain).to_have_count(0)
            panel.get_by_role('button', name='Cardstock fill').click()
            expect(grain).to_have_value('2')
            expect(panel.locator('output')).to_have_text('2%')
            original = texture()
            path = outline.get_attribute('d')
            assert path.count('L') > 4
            # Grain modifies the raster independently of the creases.
            worker = page.workers[0]
            worker.evaluate('() => { self.lastSheet = Array.from(geometryCache.values()).at(-1); }')
            count = jobs()
            box = grain.bounding_box()
            page.mouse.move(box['x']+15,box['y']+12)
            page.mouse.down()
            page.mouse.move(box['x']+.75*box['width'],box['y']+12,steps=6)
            page.mouse.up()
            expect(saved).to_have_text('Saved')
            assert 70 < store.get_board('fills')['nodes'][0]['paper_grain'] < 90
            assert original != texture()
            assert path == outline.get_attribute('d')
            assert worker.evaluate('lastSheet === Array.from(geometryCache.values()).at(-1)')
            assert jobs() == count+1
            page.keyboard.press('Escape')
            page.locator('#undo').click()
            expect(saved).to_have_text('Saved')
            assert texture() == original
            count = jobs()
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
            panel.get_by_role('button', name='Solid fill').click()
            expect(paper).to_have_count(0)
            expect(rect.locator('.shape-background rect')).to_have_attribute('fill','#fff2bf')
            page.locator('.node.text').click()
            menu.click()
            expect(panel.get_by_role('group', name='Fill type')).to_be_hidden()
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
