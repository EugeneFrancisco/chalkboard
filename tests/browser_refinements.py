"""Optional Chromium checks for wheel routing, crop reentry, and clean canvas UI."""
from __future__ import annotations

import math
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import threading
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.server import ViewerServer
from chalkboard.store import Store
from browser_smoke import eventually


def portrait_png(path):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
    width, height = 80, 120
    raw = b''.join(b'\0' + bytes((40, y * 2, 120)) * width for y in range(height))
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def run():
    from playwright.sync_api import sync_playwright, expect
    with tempfile.TemporaryDirectory(prefix='chalkboard-refinements-') as temporary:
        root = Path(temporary)
        shutil.copyfile(Path(__file__).resolve().parent / 'fixtures' / 'demo' / 'sample-files' / 'dog.jpg', root / 'dog.jpg')
        portrait_png(root / 'portrait.png')
        (root / 'short.txt').write_text('Fits easily.', encoding='utf-8')
        (root / 'vertical.txt').write_text('\n'.join('short' for _ in range(150)), encoding='utf-8')
        (root / 'horizontal.txt').write_text('Long single line ' * 80, encoding='utf-8')
        store = Store(root)
        store.init()
        ids = {}
        for name in ('short', 'vertical', 'horizontal'):
            board = 'wheel-' + name
            store.create_board(board)
            ids[board] = store.command(board, {'op': 'add', 'node': {'file': str(root / (name + '.txt')), 'x': -8, 'y': -4, 'width': 16, 'height': 8}})['nodes'][0]['id']
        # Short and wide frames used to consume most or all of the label height.
        shapes = [('rectangle', 48), ('diamond', 120), ('ellipse', 96)]
        for kind, height in shapes:
            store.create_board(kind)
            store.command(kind, {'op':'add', 'node':{
                'type':'shape', 'shape':kind, 'x':-5, 'y':-3, 'width':10, 'height':height/24}})
        store.create_board('zoom-text')
        store.command('zoom-text', {'op': 'add', 'node': {
            'file': str(root / 'vertical.txt'), 'x': -10, 'y': -4, 'width': 6, 'height': 5}})
        store.command('zoom-text', {'op': 'add', 'node': {
            'type': 'shape', 'shape': 'rectangle', 'text': 'What should we explore next?',
            'font_size': 25, 'x': -2, 'y': -4, 'width': 12, 'height': 7}})
        crops = [
            ('dog.jpg', 12, 8, {'x': .2, 'y': .15, 'width': .5, 'height': .4}, 1),
            ('dog.jpg', 10, 14, {'x': .1, 'y': .1, 'width': .3, 'height': .75}, .7),
            ('portrait.png', 16, 6, {'x': .2, 'y': .25, 'width': .6, 'height': .5}, 1.3),
        ]
        for index, (file, width, height, crop, zoom) in enumerate(crops):
            board = f'crop-{index}'
            store.create_board(board)
            ids[board] = store.command(board, {'op': 'add', 'node': {'file': str(root / file), 'x': -width / 2, 'y': -height / 2, 'width': width, 'height': height, 'crop': crop}})['nodes'][0]['id']
        first_crops = [('dog.jpg', 10, 14, 1.1), ('portrait.png', 16, 6, .75)]
        for index, (file, width, height, zoom) in enumerate(first_crops):
            board = f'first-crop-{index}'
            store.create_board(board)
            ids[board] = store.command(board, {'op': 'add', 'node': {'file': str(root / file), 'x': -width/2, 'y': -height/2, 'width': width, 'height': height}})['nodes'][0]['id']
        server = ViewerServer(root, 'wheel-short', 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True, args=['--no-sandbox'], ignore_default_args=['--hide-scrollbars'])
                page = browser.new_page(viewport={'width': 1440, 'height': 1000})
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))

                def visit(board):
                    page.goto(server.url.replace('board=wheel-short', 'board=' + board))
                    expect(page.locator('#save-state')).to_have_text('Saved')
                    page.evaluate("()=>{window.wheelCount=0;window.addEventListener('wheel',()=>window.wheelCount++,{capture:true,passive:true});}")

                def camera():
                    return page.evaluate("()=>{const world=document.getElementById('world');const {x,y}=world.getBoundingClientRect();return {x,y,zoom:new DOMMatrix(getComputedStyle(world).transform).a * Number(getComputedStyle(world).zoom)};}")

                def wheel(preview, dx, dy, control=False):
                    box = preview.bounding_box()
                    page.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
                    count = page.evaluate('wheelCount')
                    if control:
                        page.keyboard.down('Control')
                    page.mouse.wheel(dx, dy)
                    if control:
                        page.keyboard.up('Control')
                    page.wait_for_function('(count)=>wheelCount>count', arg=count)
                    page.evaluate('()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')

                print('Wheel routing follows the requested axis; overflow boundaries stay native', flush=True)
                for name, expected_overflow in [('short', (False, False)), ('vertical', (False, True)), ('horizontal', (True, False))]:
                    board = 'wheel-' + name
                    visit(board)
                    original = store.get_board(board)['nodes']
                    preview = page.locator('.file-preview')
                    expect(preview).to_contain_text({'short': 'Fits easily.', 'vertical': 'short', 'horizontal': 'Long single line'}[name])
                    overflow = preview.evaluate('(p)=>[p.scrollWidth>p.clientWidth,p.scrollHeight>p.clientHeight]')
                    assert tuple(overflow) == expected_overflow, (name, overflow)
                    if any(overflow):
                        # Exercise the actual native thumb with headless scrollbars enabled.
                        vertical = overflow[1]
                        gutter = preview.evaluate("""p => [p.offsetWidth - p.clientWidth,
                                                           p.offsetHeight - p.clientHeight]""")
                        assert gutter == ([12, 0] if vertical else [0, 12]), gutter
                        box = preview.bounding_box()
                        x = box['x'] + (box['width'] - 6 if vertical else 8)
                        y = box['y'] + (8 if vertical else box['height'] - 6)
                        page.mouse.move(x, y)
                        page.mouse.down()
                        page.mouse.move(x if vertical else x + 40, y + 40 if vertical else y, steps=5)
                        page.mouse.up()
                        eventually(lambda: preview.evaluate('p=>p.scrollTop' if vertical else 'p=>p.scrollLeft') > 0)
                        assert preview.bounding_box() == box
                        preview.evaluate('p=>p.scrollTo(0, 0)')
                    for axis, dx, dy in [(0, 50, 0), (1, 0, 50)]:
                        before = camera()
                        wheel(preview, dx, dy)
                        after = camera()
                        if expected_overflow[axis]:
                            assert after == before, (name, axis, before, after)
                            eventually(lambda: preview.evaluate('(p)=>p.scrollLeft' if axis == 0 else '(p)=>p.scrollTop') > 0)
                            preview.evaluate('(p)=>{p.scrollLeft=p.scrollWidth;p.scrollTop=p.scrollHeight;}')
                            before = camera()
                            wheel(preview, dx, dy)
                            assert camera() == before, (name, 'scroll boundary should remain native')
                        else:
                            assert math.isclose(after['x'], before['x'] - dx, abs_tol=1), (name, axis, before, after)
                            assert math.isclose(after['y'], before['y'] - dy, abs_tol=1), (name, axis, before, after)
                    before = camera()
                    wheel(preview, 0, -25, control=True)
                    eventually(lambda: camera()['zoom'] > before['zoom'])
                    assert store.get_board(board)['nodes'] == original
                    assert not page.locator('#origin').count()
                    expect(page.locator('#canvas')).to_have_css('background-image', 'none')

                print('Preview edge and corner resizing fit text at the same content thresholds', flush=True)
                board = 'wheel-short'
                visit(board)
                preview = page.locator('.file-preview')
                preview.click()
                current = lambda: store.get_board(board)['nodes'][0]
                font_size = lambda: preview.evaluate('p => parseFloat(getComputedStyle(p).fontSize)')
                base_size = font_size()
                assert base_size == 12

                def resize_node(handle, *, width=None, height=None):
                    before = current()
                    selector = 'resize-edge' if len(handle) == 1 else 'resize-handle'
                    box = page.locator(f'.{selector}[data-corner="{handle}"]').bounding_box()
                    x = box['x'] + box['width'] * (.3 if width is None else .5)
                    y = box['y'] + box['height'] * (.3 if height is None else .5)
                    zoom = camera()['zoom']
                    dx = 0 if width is None else (width - before['width'] * 24) * zoom
                    dy = 0 if height is None else (height - before['height'] * 24) * zoom
                    page.mouse.move(x, y)
                    page.mouse.down()
                    page.mouse.move(x + (-dx if 'w' in handle else dx), y + (-dy if 'n' in handle else dy), steps=6)
                    page.mouse.up()
                    expect(page.locator('#save-state')).to_have_text('Saved')
                    after = current()
                    for dimension, position, target, reverse in [('width', 'x', width, 'w'), ('height', 'y', height, 'n')]:
                        if target is None:
                            assert after[dimension] == before[dimension]
                        else:
                            assert abs(after[dimension] * 24 - target) < 1
                        if reverse in handle:
                            assert math.isclose(after[position] + after[dimension], before[position] + before[dimension], abs_tol=.01)
                        else:
                            assert after[position] == before[position]

                resize_node('e', width=240)
                assert font_size() == base_size
                resize_node('e', width=130)
                fitted_size = font_size()
                assert fitted_size < base_size
                resize_node('w', width=280)
                assert font_size() == base_size
                page.evaluate('Chalkboard.zoomAt(1.25)')
                resize_node('w', width=130)
                assert math.isclose(font_size(), fitted_size, abs_tol=.1)
                assert current()['font_size'] == 24
                visit(board)
                expect(preview).to_have_css('font-size', f'{fitted_size:g}px')
                preview.click()
                resize_node('e', width=240)
                resize_node('s', height=160)
                assert font_size() == base_size
                resize_node('s', height=110)
                height_fitted_size = font_size()
                assert height_fitted_size < base_size
                resize_node('nw', width=260, height=185)
                assert font_size() == base_size
                resize_node('se', width=210, height=165)
                assert font_size() == base_size
                resize_node('nw', width=130, height=152)
                assert math.isclose(font_size(), fitted_size, abs_tol=.1)
                resize_node('se', width=220, height=110)
                assert math.isclose(font_size(), height_fitted_size, abs_tol=.1)
                assert current()['font_size'] == 24
                resize_node('s', height=85)
                assert font_size() < height_fitted_size
                resize_node('s', height=160)
                assert font_size() == base_size
                assert current()['font_size'] == 24

                print('First-entry shape labels fit at the same size before and after resizing')
                for kind, height in shapes:
                    board = kind
                    visit(board)
                    shape = page.locator('.node.shape')
                    label = shape.locator('.node-text-value')
                    shape.dblclick()
                    page.keyboard.type('M')
                    expect(label).to_have_css('font-size', '24px')
                    page.keyboard.type('onday')
                    expect(label).to_have_css('font-size', '24px')
                    page.keyboard.press('Escape')
                    expect(page.locator('#save-state')).to_have_text('Saved')
                    expect(label).to_have_css('font-size', '24px')
                    if kind == 'rectangle':
                        # A short label should still fit with a small horizontal gap.
                        resize_node('e', width=label.bounding_box()['width']+16)
                        expect(label).to_have_css('font-size', '24px')
                    resize_node('s', height=240)
                    resize_node('s', height=height)
                    expect(label).to_have_css('font-size', '24px')
                    resize_node('s', height=28)
                    assert label.evaluate('e=>parseFloat(getComputedStyle(e).fontSize)') < 24
                    assert current()['font_size'] == 24
                    resize_node('s', height=height)
                    expect(label).to_have_css('font-size', '24px')
                    shape.dblclick()
                    expect(label).to_have_css('font-size', '24px')
                    page.keyboard.press('Escape')

                print('Zoom preserves fitted preview text and shape wrapping')
                visit('zoom-text')
                page.wait_for_selector('.file-preview')
                page.evaluate('document.fonts.ready')
                def text_geometry():
                    return page.evaluate("""()=>{
                        const label = document.querySelector('.node-text-value');
                        const preview = document.querySelector('.file-preview');
                        const range = document.createRange();
                        range.selectNodeContents(label);
                        return [range.getClientRects().length, label.clientHeight,
                                getComputedStyle(preview).fontSize, preview.scrollWidth, preview.scrollHeight];
                    }""")
                # Pan and zoom must leave fitted text and selection elements mounted.
                page.evaluate("""() => {
                    Chalkboard.setSelection(Chalkboard.getState().board.nodes.map(n => n.id));
                    window.outlines = [...document.querySelectorAll('.selection-outline')];
                }""")
                before = camera()
                page.mouse.move(100, 250)
                page.mouse.down(button='middle')
                page.mouse.move(165, 275, steps=5)
                page.mouse.up(button='middle')
                after = camera()
                assert after['x'] == before['x'] + 65 and after['y'] == before['y'] + 25
                original_geometry = text_geometry()
                for scale in (.5, .33, .12, 1.4, 4):
                    page.evaluate('(z)=>{Chalkboard.resetZoom(); Chalkboard.zoomAt(z)}', scale)
                    assert math.isclose(camera()['zoom'], scale, abs_tol=.001)
                    resolution = page.locator('#world').evaluate('w => Number(getComputedStyle(w).zoom)')
                    assert resolution == 4
                    assert text_geometry() == original_geometry
                    assert page.evaluate('outlines.length === 2 && outlines.every(el => el.isConnected)')

                print('First crop preserves actual contained image pixels with portrait and landscape letterboxing', flush=True)
                for index, (file, width, height, zoom) in enumerate(first_crops):
                    board = f'first-crop-{index}'
                    visit(board)
                    image = page.locator(f'.node[data-id="{ids[board]}"] .node-content img')
                    eventually(lambda: image.evaluate('(image)=>image.complete&&image.naturalWidth>0'))
                    page.evaluate('(zoom)=>Chalkboard.zoomAt(zoom)', zoom)
                    page.evaluate('(id)=>Chalkboard.setSelection([id])', ids[board])
                    before = store.get_board(board)['nodes'][0]
                    source_bytes = (root/file).read_bytes()
                    element = image.bounding_box()
                    natural = image.evaluate('(image)=>({width:image.naturalWidth,height:image.naturalHeight})')
                    scale = min(element['width']/natural['width'],element['height']/natural['height'])
                    full = {'x':element['x']+(element['width']-natural['width']*scale)/2,'y':element['y']+(element['height']-natural['height']*scale)/2,'width':natural['width']*scale,'height':natural['height']*scale}
                    page.get_by_role('button',name='Crop image',exact=True).click()
                    eventually(lambda:page.locator('#crop-source').evaluate('(image)=>image.complete&&image.naturalWidth>0'))
                    tool = page.locator('#crop-source').bounding_box()
                    for axis in ('x','y','width','height'):
                        assert abs(tool[axis]-full[axis])<1.5,(index,'uncropped contain pixels changed',axis,tool,full)
                    handle = page.locator('#crop-region [data-crop-corner=se]').bounding_box()
                    x,y = handle['x']+handle['width']/2,handle['y']+handle['height']/2
                    page.mouse.move(x,y)
                    page.mouse.down()
                    page.mouse.move(x-full['width']*.2,y-full['height']*.25,steps=5)
                    page.mouse.up()
                    target = page.locator('#crop-region').bounding_box()
                    page.locator('#apply-crop').click()
                    eventually(lambda:bool(store.get_board(board)['nodes'][0].get('crop')))
                    expect(page.locator('#save-state')).to_have_text('Saved')
                    eventually(lambda:image.evaluate('(image)=>image.complete&&image.naturalWidth>0'))
                    final = image.bounding_box()
                    crop = store.get_board(board)['nodes'][0]['crop']
                    visible = {'x':final['x']+crop['x']*final['width'],'y':final['y']+crop['y']*final['height'],'width':crop['width']*final['width'],'height':crop['height']*final['height']}
                    for axis in ('x','y','width','height'):
                        assert abs(final[axis]-full[axis])<2,(index,'first apply changed source scale',axis,final,full)
                        assert abs(visible[axis]-target[axis])<2,(index,'first apply moved ROI',axis,visible,target)
                    assert (root/file).read_bytes()==source_bytes
                    page.get_by_role('button',name='Undo',exact=True).click()
                    eventually(lambda:store.get_board(board)['nodes'][0]==before)
                    expect(page.locator('#save-state')).to_have_text('Saved')

                print('Crop reentry preserves visible source region and pixel scale across aspect ratios and zooms', flush=True)
                for index, (file, width, height, value, zoom) in enumerate(crops):
                    board = f'crop-{index}'
                    visit(board)
                    image = page.locator(f'.node[data-id="{ids[board]}"] .node-content img')
                    eventually(lambda: image.evaluate('(image)=>image.complete&&image.naturalWidth>0'))
                    page.evaluate('(zoom)=>Chalkboard.zoomAt(zoom)', zoom)
                    page.evaluate('(id)=>Chalkboard.setSelection([id])', ids[board])
                    source_bytes = (root / file).read_bytes()
                    before = store.get_board(board)
                    for reopen in range(2):
                        full = image.bounding_box()
                        visible = {'x': full['x'] + value['x'] * full['width'], 'y': full['y'] + value['y'] * full['height'], 'width': full['width'] * value['width'], 'height': full['height'] * value['height']}
                        if reopen == 0:
                            page.locator(f'.node[data-id="{ids[board]}"]').click(button='right')
                            page.get_by_role('menuitem', name='Crop image', exact=True).click()
                        else:
                            page.get_by_role('button', name='Crop image', exact=True).click()
                        expect(page.locator('#crop-source')).to_be_visible()
                        eventually(lambda: page.locator('#crop-source').evaluate('(image)=>image.complete&&image.naturalWidth>0'))
                        tool_full = page.locator('#crop-source').bounding_box()
                        tool_region = page.locator('#crop-region').bounding_box()
                        for axis in ('x', 'y', 'width', 'height'):
                            assert abs(full[axis] - tool_full[axis]) < 1.5, (index, reopen, 'full source changed scale/position', axis, full, tool_full)
                            assert abs(visible[axis] - tool_region[axis]) < 1.5, (index, reopen, 'crop region jumped', axis, visible, tool_region)
                        assert tool_full['width'] > tool_region['width'] and tool_full['height'] > tool_region['height']
                        if index == 0 and reopen == 0:
                            before_pan = camera()
                            wheel(page.locator('#crop-region'), 40, 20)
                            assert camera() == {'x': before_pan['x'] - 40, 'y': before_pan['y'] - 20, 'zoom': before_pan['zoom']}
                            wheel(page.locator('#crop-region'), -40, -20)
                            page.get_by_role('button', name='Zoom out', exact=True).click()
                            assert page.locator('#crop-source').bounding_box()['width'] < tool_full['width']
                            page.get_by_role('button', name='Zoom in', exact=True).click()
                            assert all(abs(page.locator('#crop-region').bounding_box()[axis] - tool_region[axis]) < 1.5 for axis in ('x', 'y', 'width', 'height'))
                        page.keyboard.press('Escape')
                        expect(page.locator('#crop-overlay')).not_to_be_visible()
                        assert store.get_board(board) == before
                        after = image.bounding_box()
                        for axis in ('x', 'y', 'width', 'height'):
                            assert abs(after[axis] - full[axis]) < 1.5
                        assert (root / file).read_bytes() == source_bytes
                    if index == 0:
                        # A newly exposed source margin outside the old node's
                        # rectangle is a real crop surface, not dead canvas.
                        old_frame = page.locator(f'.node[data-id="{ids[board]}"]').bounding_box()
                        page.get_by_role('button', name='Crop image', exact=True).click()
                        eventually(lambda: page.locator('#crop-source').evaluate('(image)=>image.complete&&image.naturalWidth>0'))
                        source_rect = page.locator('#crop-source').bounding_box()
                        region = page.locator('#crop-region').bounding_box()
                        x = (source_rect['x']+old_frame['x'])/2
                        y = region['y']+region['height']/2
                        assert source_rect['x']<x<old_frame['x']-5
                        page.mouse.move(x,y)
                        page.mouse.down()
                        page.mouse.move(x+40,y+30,steps=5)
                        page.mouse.up()
                        drawn = page.locator('#crop-region').bounding_box()
                        for actual, expected in [(drawn['x'],x),(drawn['y'],y),(drawn['width'],40),(drawn['height'],30)]:
                            assert abs(actual-expected)<2, ('exposed source margin did not start crop',drawn,x,y)
                        page.keyboard.press('Escape')
                        assert store.get_board(board) == before
                    # Opening then applying without an edit must not create a
                    # transaction or change geometry, even with letterboxing.
                    page.get_by_role('button', name='Crop image', exact=True).click()
                    expect(page.locator('#apply-crop')).to_be_enabled()
                    page.locator('#apply-crop').click()
                    expect(page.locator('#crop-overlay')).not_to_be_visible()
                    assert store.get_board(board) == before
                    # Reset reveals the complete source at the frozen entry
                    # pixel scale; it must not refit the source into the old box.
                    page.get_by_role('button', name='Crop image', exact=True).click()
                    eventually(lambda: page.locator('#crop-source').evaluate('(image)=>image.complete&&image.naturalWidth>0'))
                    frozen = page.locator('#crop-source').bounding_box()
                    page.get_by_role('button', name='Reset crop', exact=True).click()
                    reset = page.locator('#crop-region').bounding_box()
                    for axis in ('x', 'y', 'width', 'height'):
                        assert abs(reset[axis] - frozen[axis]) < 1.5, (index, 'reset changed source scale', axis, reset, frozen)
                    page.keyboard.press('Escape')
                    assert store.get_board(board) == before
                    # Apply an actual pointer edit. Both the visible ROI and
                    # full source pixel mapping must survive the transition.
                    page.get_by_role('button', name='Crop image', exact=True).click()
                    eventually(lambda: page.locator('#crop-source').evaluate('(image)=>image.complete&&image.naturalWidth>0'))
                    frozen = page.locator('#crop-source').bounding_box()
                    region = page.locator('#crop-region').bounding_box()
                    handle = page.locator('#crop-region [data-crop-corner=se]').bounding_box()
                    x, y = handle['x'] + handle['width']/2, handle['y'] + handle['height']/2
                    page.mouse.move(x, y)
                    page.mouse.down()
                    page.mouse.move(x-region['width']*.15, y-region['height']*.1, steps=5)
                    page.mouse.up()
                    target = page.locator('#crop-region').bounding_box()
                    page.locator('#apply-crop').click()
                    eventually(lambda: store.get_board(board)['nodes'][0]['crop'] != value)
                    expect(page.locator('#save-state')).to_have_text('Saved')
                    eventually(lambda: image.evaluate('(image)=>image.complete&&image.naturalWidth>0'))
                    applied = store.get_board(board)['nodes'][0]
                    final = image.bounding_box()
                    actual = {'x': final['x'] + applied['crop']['x']*final['width'], 'y': final['y'] + applied['crop']['y']*final['height'], 'width': applied['crop']['width']*final['width'], 'height': applied['crop']['height']*final['height']}
                    for axis in ('x', 'y', 'width', 'height'):
                        assert abs(final[axis]-frozen[axis])<2, (index, 'apply changed source scale', axis, final, frozen)
                        assert abs(actual[axis]-target[axis])<2, (index, 'apply moved ROI', axis, actual, target)
                    assert (root / file).read_bytes() == source_bytes
                    page.get_by_role('button', name='Undo', exact=True).click()
                    eventually(lambda: store.get_board(board)['nodes'][0] == before['nodes'][0])
                    expect(page.locator('#save-state')).to_have_text('Saved')

                print('Crop action is single-image-only; folder dialog has an accessible close control', flush=True)
                board = 'crop-0'
                visit(board)
                (root / 'folder').mkdir()
                folder = store.command(board, {'op': 'add', 'node': {'file': str(root / 'folder'), 'x': -16, 'y': -10}})['nodes'][-1]['id']
                extra = store.command(board, {'op': 'add', 'node': {'file': str(root / 'dog.jpg'), 'x': 10, 'y': 4}})['nodes'][-1]['id']
                text = store.command(board, {'op': 'add', 'node': {'type': 'text', 'text': 'Mixed selection', 'x': -20, 'y': 8}})['nodes'][-1]['id']
                page.wait_for_selector(f'.node[data-id="{text}"]', timeout=8000)
                image_node = page.locator(f'.node[data-id="{ids[board]}"]')
                for selection in ([ids[board], extra], [ids[board], text]):
                    page.evaluate('(ids)=>Chalkboard.setSelection(ids)', selection)
                    image_node.click(button='right')
                    expect(page.get_by_role('menuitem', name='Group nodes', exact=True)).to_be_visible()
                    assert not page.get_by_role('menuitem', name='Crop image', exact=True).count()
                    page.keyboard.press('Escape')
                page.locator(f'.node[data-id="{text}"]').click(button='right')
                expect(page.get_by_role('menuitem', name='Remove node', exact=True)).to_be_visible()
                assert not page.get_by_role('menuitem', name='Crop image', exact=True).count()
                page.keyboard.press('Escape')
                page.get_by_role('button', name='Add files or folders', exact=True).click()
                close = page.get_by_role('button', name='Close folder window', exact=True)
                expect(close).to_be_visible()
                expect(close).to_have_css('outline-style', 'none')
                expect(close).to_have_css('background-color', 'rgba(0, 0, 0, 0)')
                close.hover()
                expect(close).to_have_css('background-color', 'rgb(241, 243, 240)')
                close.click()
                expect(page.locator('#files-dialog')).not_to_be_visible()
                page.locator(f'.node[data-id="{folder}"]').dblclick()
                expect(page.locator('#file-breadcrumbs')).to_contain_text('folder')
                close.click()
                expect(page.locator('#files-dialog')).not_to_be_visible()
                assert not errors, errors
                browser.close()
                print('Focused refinement browser checks passed.', flush=True)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == '__main__':
    run()
