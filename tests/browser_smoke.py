"""Optional real Chromium acceptance checks using disposable files and boards.

Install Playwright separately as described in tests/README.md. No browser tooling
is needed by Chalkboard itself or normal unittest discovery.
"""
from __future__ import annotations

import argparse
from html import escape
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import SAMPLE_FILES, eventually, record_page_errors, running_viewer


def run(headed=False, screenshot=None):
    try:
        from playwright.sync_api import sync_playwright, expect
    except ImportError:
        raise SystemExit('Optional browser checks require Playwright. See tests/README.md.')
    with tempfile.TemporaryDirectory(prefix='chalkboard-browser-') as temporary:
        root = Path(temporary)
        source = root / 'notes.txt'
        source.write_text('Original source text\n' + '\n'.join(f'Row {i:03} ' + 'wide text ' * 28 for i in range(120)), encoding='utf-8')
        csv = root / 'results.csv'
        csv.write_text('run,score,notes\n' + '\n'.join(f'{i},0.{i:02},' + 'sample,' * 30 for i in range(100)), encoding='utf-8')
        (root / 'report.doc').write_bytes(b'unsupported fixture; never edited')
        (root / 'folder').mkdir()
        (root / 'folder' / 'nested.txt').write_text('Nested text', encoding='utf-8')
        shutil.copyfile(SAMPLE_FILES / 'dog.jpg', root / 'dog.jpg')
        store = Store(root)
        store.init()
        store.create_board('browser')
        state = lambda: store.get_board('browser')
        node = lambda identifier: next(n for n in state()['nodes'] if n['id'] == identifier)
        with running_viewer(root, 'browser') as server:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=not headed, args=['--no-sandbox'])
                page = browser.new_page(viewport={'width':1440,'height':1000})
                errors = record_page_errors(page)
                # A cross-site link must survive cookie bootstrap + redirect.
                page.route('http://preview-link.test/', lambda route: route.fulfill(
                    content_type='text/html', body='<a id="preview-link" href="' + escape(server.url, quote=True) + '">Open</a>'))
                page.goto('http://preview-link.test/')
                page.click('#preview-link')
                expect(page.locator('#save-state')).to_have_text('Saved')
                assert 'token=' not in page.url
                assert not page.locator('.node').count()

                def saved():
                    expect(page.locator('#save-state')).to_have_text('Saved')

                def locator(identifier):
                    return page.locator(f'.node[data-id="{identifier}"]')

                def drag(element, dx, dy):
                    rectangle = element.bounding_box()
                    x, y = rectangle['x'] + rectangle['width']/2, rectangle['y'] + rectangle['height']/2
                    page.mouse.move(x, y)
                    page.mouse.down()
                    page.mouse.move(x+dx, y+dy, steps=8)
                    page.mouse.up()

                def selected(identifier):
                    # Public bridge only selects when an object has been deliberately
                    # moved offscreen by another regression; actual mutations remain UI.
                    page.evaluate('(id)=>window.Chalkboard.setSelection([id])', identifier)

                def add_fixture(filename, x, y, width=12, height=8):
                    result = store.command('browser', {'op':'add','node':{'file':str(root/filename), 'x':x,'y':y,'width':width,'height':height}})
                    identifier = result['nodes'][-1]['id']
                    page.wait_for_selector(f'.node[data-id="{identifier}"]', timeout=8000)
                    return identifier

                def color(group, swatch):
                    tool = 'Text style' if group=='Font color' else 'Shape style'
                    page.get_by_role('button', name=tool, exact=True).click()
                    palette = page.get_by_role('group', name=group, exact=True)
                    palette.get_by_role('button', name=swatch, exact=True).click()
                    page.keyboard.press('Escape')
                    saved()

                print('Placement tools, text editing, integrated typography and independent colors')
                page.get_by_role('button', name='Add text', exact=True).click()
                assert not state()['nodes']  # Arming a tool must not create an object.
                expect(page.locator('#canvas')).to_have_css('cursor','crosshair')
                # Delay the add response while actual typing continues. A remote
                # viewer must preserve early characters before a server ID arrives.
                page.evaluate('''() => {
                  const original=window.fetch;
                  window.fetch=async (...args)=>{
                    const result=await original(...args);
                    const options=args[1];
                    if(options?.body){try{const command=JSON.parse(options.body);
                      if(command.op==='add'&&command.node.type==='text')await new Promise(resolve=>setTimeout(resolve,650));
                    }catch(_){}}
                    return result;
                  };
                }''')
                page.mouse.click(270,260)
                expect(page.locator('.node.editing [contenteditable="true"]')).to_be_visible()
                page.keyboard.type('Prototype draft text',delay=5)
                page.keyboard.insert_text(' café')
                page.keyboard.press('Backspace')
                page.keyboard.insert_text('é')
                page.keyboard.press('Enter')
                text_id = eventually(lambda: state()['nodes'] and state()['nodes'][0].get('text') == 'Prototype draft text café' and state()['nodes'][0]['id'])
                saved()
                expect(locator(text_id)).to_have_css('font-family','Helvetica, Arial, sans-serif')
                assert page.locator('#toolbar #text-controls').count() == 1
                bar, controls = page.locator('#toolbar').bounding_box(), page.locator('#text-controls').bounding_box()
                assert bar['y'] <= controls['y'] and controls['y']+controls['height'] <= bar['y']+bar['height']+1
                print('Appending and pasting text keeps the complete prefix visible at several zoom levels')
                for zoom in (.75,1.25,1):
                    page.evaluate('(factor)=>window.Chalkboard.zoomAt(factor)',zoom)
                    locator(text_id).dblclick()
                    page.keyboard.insert_text('Hello')
                    page.keyboard.press('Control+End')
                    page.keyboard.type('World')
                    assert locator(text_id).locator('[contenteditable=true]').count()==1,page.evaluate('({state:Chalkboard.getState(),focus:document.activeElement.outerHTML})')
                    assert locator(text_id).locator('[contenteditable=true]').inner_text()=='HelloWorld'
                    pasted=' résumé 你好 ' + 'Readable prefix and suffix ' * 12
                    locator(text_id).locator('[contenteditable=true]').evaluate('''(target,text)=>{
                      const data=new DataTransfer();data.setData('text/plain',text);
                      target.dispatchEvent(new ClipboardEvent('paste',{clipboardData:data,bubbles:true,cancelable:true}));
                    }''',pasted)
                    editor=locator(text_id).locator('[contenteditable=true]')
                    actual=editor.inner_text()
                    assert actual=='HelloWorld'+pasted,{'expected':'HelloWorld'+pasted,'actual':actual,'focus':page.evaluate('document.activeElement.outerHTML'),'state':page.evaluate('Chalkboard.getState()')}
                    geometry=editor.evaluate('(target)=>({left:target.scrollLeft,top:target.scrollTop,width:target.clientWidth,scrollWidth:target.scrollWidth})')
                    assert geometry['left']==0 and geometry['top']==0,geometry
                    assert geometry['scrollWidth']<=geometry['width']+1,geometry
                    page.keyboard.press('Enter')
                    saved()
                page.locator('#zoom-level').click()
                assert page.evaluate('new DOMMatrix(getComputedStyle(document.getElementById("world")).transform).a * Number(getComputedStyle(document.getElementById("world")).zoom)')==1
                locator(text_id).dblclick()
                page.keyboard.insert_text('A note with two lines')
                page.keyboard.press('Shift+Enter')
                page.keyboard.insert_text('Second line')
                page.keyboard.press('Enter')
                eventually(lambda: node(text_id)['text'] == 'A note with two lines\nSecond line')
                page.get_by_role('spinbutton', name='Font size').fill('30')
                page.get_by_role('spinbutton', name='Font size').press('Enter')
                eventually(lambda: node(text_id)['font_size'] == 30)
                page.get_by_role('combobox',name='Font family').click()
                selected_font = page.get_by_role('option',name='Helvetica',selected=True)
                expect(selected_font).to_have_css('background-color','rgb(237, 240, 255)')
                assert selected_font.evaluate("el => getComputedStyle(el, '::after').content") == 'none'
                selected_font.hover()
                expect(selected_font).to_have_css('background-color','rgb(237, 240, 255)')
                page.keyboard.press('ArrowDown')
                expect(selected_font).to_have_css('background-color','rgb(237, 240, 255)')
                expect(page.get_by_role('option',name='Georgia')).to_have_css('outline-style','solid')
                page.get_by_role('option',name='Georgia').click()
                eventually(lambda: node(text_id)['font_family'] == 'Georgia, serif')
                color('Font color','Ultramarine Blue')
                color('Border color','Ultramarine Blue')
                color('Fill color','Ultramarine Blue')
                assert (node(text_id)['font_color'],node(text_id)['border_color'],node(text_id)['fill']) == ('#120a8f','#120a8f','#dedfff')
                color('Font color','Cadmium Red')
                color('Border color','Burnt Sienna')
                color('Fill color','Cadmium Yellow')
                eventually(lambda: (node(text_id)['font_color'],node(text_id)['border_color'],node(text_id)['fill']) == ('#cd4237','#b65e3c','#fff2bf'))
                before = node(text_id)
                drag(locator(text_id),25,20)
                eventually(lambda: node(text_id)['x'] != before['x'])
                assert page.evaluate('getSelection().toString()') == ''

                print('Drag-created shapes, stable edit alignment and independent corner/edge resizing')
                page.get_by_role('button',name='Add rectangle',exact=True).click()
                count = len(state()['nodes'])
                expect(page.locator('#canvas')).to_have_css('cursor','crosshair')
                assert len(state()['nodes']) == count
                page.mouse.move(760,300)
                page.mouse.down()
                page.mouse.move(1060,480,steps=8)
                page.mouse.up()
                shape_id = eventually(lambda: next((n['id'] for n in state()['nodes'] if n['type']=='shape'),None))
                saved()
                assert abs(node(shape_id)['width']-12.5)<.01
                assert abs(node(shape_id)['height']-7.5)<.01
                print('Live shape style icon, capped aspect ratio, corners and border patterns')
                add_icon = page.locator('[data-add=rectangle] rect')
                assert add_icon.get_attribute('width') == add_icon.get_attribute('height')
                icon = page.locator('#shape-style-button svg')
                def check_icon(ratio):
                    expect(icon.locator(':scope > *')).to_have_count(1)
                    w,h,stroke = icon.locator('rect').evaluate('''r => [
                        r.getBBox().width, r.getBBox().height, Number(r.getAttribute('stroke-width'))
                    ]''')
                    assert stroke == 2
                    assert w+stroke == round(20*min(1,ratio))
                    assert h+stroke == round(20*min(1,1/ratio))
                check_icon(300/180)
                initial_box = icon.bounding_box()
                initial_pixels = page.locator('#shape-style-button').screenshot()
                edge = page.locator('.resize-handle[data-corner=e]').bounding_box()
                x,y = edge['x']+edge['width']/2,edge['y']+edge['height']/2
                page.mouse.move(x,y)
                page.mouse.down()
                for dx,ratio in [(60,2),(300,3),(-270,1/3),(0,300/180)]:
                    page.mouse.move(x+dx,y,steps=6)
                    assert icon.bounding_box() == initial_box
                    check_icon(ratio)
                assert page.locator('#shape-style-button').screenshot() == initial_pixels
                page.mouse.up()
                saved()
                page.locator('#shape-style-button').click()
                panel = page.locator('#shape-style')
                expect(panel.get_by_role('group',name='Fill color').get_by_role('button')).to_have_count(7)
                panel.get_by_role('button',name='Rounded corners').click()
                panel.get_by_role('button',name='Dashed').click()
                rect = locator(shape_id).locator('.shape-background rect')
                expect(rect).to_have_attribute('stroke-dasharray','8 6')
                expect(icon.locator('rect')).to_have_attribute('stroke-dasharray','4 3')
                panel.get_by_role('button',name='Dotted').click()
                for element in (rect, icon.locator('rect')):
                    assert float(element.get_attribute('rx'))>0
                    expect(element).to_have_attribute('stroke-linecap','round')
                page.keyboard.press('Escape')
                saved()
                assert node(shape_id)['rounded'] and node(shape_id)['border_style']=='dotted'
                page.keyboard.press('Meta+b')
                page.keyboard.press('Enter')
                page.keyboard.insert_text('Hel')
                page.keyboard.press('Meta+i')
                page.locator('#font-color-button').click()
                for option in ('Underline','Strikethrough'):
                    page.get_by_role('button',name=option,exact=True).click()
                editor = locator(shape_id).locator('.node-text-value')
                expect(editor).to_be_focused()
                expect(editor).to_have_css('font-weight','700')
                expect(editor).to_have_css('font-style','italic')
                expect(editor).to_have_css('text-decoration-line','underline line-through')
                page.keyboard.insert_text('lo')
                page.keyboard.press('Escape')  # Close text style while keeping the editor.
                expect(editor).to_be_focused()
                page.keyboard.press('Escape')
                eventually(lambda: node(shape_id)['text']=='Hello')
                saved()
                assert all(node(shape_id)[key] for key in ('bold','italic','underline','strikethrough'))
                label_before = locator(shape_id).locator('.node-text-value').bounding_box()
                locator(shape_id).dblclick()
                label_edit = locator(shape_id).locator('.node-text-value').bounding_box()
                for axis in ('x','y','width','height'):
                    assert abs(label_before[axis]-label_edit[axis])<1,(axis,label_before,label_edit)
                page.keyboard.press('Escape')
                page.get_by_role('button',name='Align right',exact=True).click()
                page.get_by_role('button',name='Align bottom',exact=True).click()
                eventually(lambda:(node(shape_id)['horizontal_align'],node(shape_id)['vertical_align'])==('right','bottom'))
                label_before = locator(shape_id).locator('.node-text-value').bounding_box()
                locator(shape_id).dblclick()
                label_edit = locator(shape_id).locator('.node-text-value').bounding_box()
                assert abs(label_before['x']-label_edit['x'])<1 and abs(label_before['y']-label_edit['y'])<1
                page.keyboard.press('Escape')
                saved()
                before=node(shape_id)
                drag(page.locator('.resize-handle[data-corner="se"]'),65,10)
                eventually(lambda:node(shape_id)['width']>before['width'])
                sx,sy=node(shape_id)['width']/before['width'],node(shape_id)['height']/before['height']
                assert abs(sx-sy)>.05,(sx,sy)
                assert node(shape_id)['font_size']==before['font_size']
                before=node(shape_id)
                drag(page.locator('.resize-handle[data-corner="e"]'),35,0)
                eventually(lambda:node(shape_id)['width']>before['width'])
                assert node(shape_id)['height']==before['height']
                before=node(shape_id)
                # Real side borders, not merely their center handle, accept resizing.
                edge=page.locator('.resize-edge[data-corner="s"]')
                drag(edge,0,22)
                eventually(lambda:node(shape_id)['height']>before['height'])
                assert node(shape_id)['width']==before['width']
                assert node(shape_id)['font_size']==before['font_size']
                assert page.evaluate('getSelection().toString()') == ''

                print('Marquee containment, grouped transforms and layer order preserving relative order')
                rectangle=locator(text_id).bounding_box()
                page.mouse.move(rectangle['x']-10,rectangle['y']-10)
                page.mouse.down()
                page.mouse.move(rectangle['x']+rectangle['width']/2,rectangle['y']+rectangle['height']+10,steps=6)
                page.mouse.up()
                assert page.locator('.node.selected').count()==0
                page.mouse.move(rectangle['x']-10,rectangle['y']-10)
                page.mouse.down()
                page.mouse.move(rectangle['x']+rectangle['width']+10,rectangle['y']+rectangle['height']+10,steps=6)
                page.mouse.up()
                assert page.locator('.node.selected').count()==1
                locator(shape_id).click(modifiers=['Shift'])
                assert page.locator('.node.selected').count()==2
                page.keyboard.press('Control+g')
                eventually(lambda:node(text_id).get('group_id')==node(shape_id).get('group_id') and node(text_id).get('group_id'))
                before={n['id']:n for n in state()['nodes']}
                drag(page.locator('.resize-handle[data-corner="se"]'),25,5)
                eventually(lambda:node(shape_id)['width']!=before[shape_id]['width'])
                sx=node(shape_id)['width']/before[shape_id]['width'];sy=node(shape_id)['height']/before[shape_id]['height']
                assert abs(node(text_id)['width']/before[text_id]['width']-sx)<1e-6
                assert abs(node(text_id)['height']/before[text_id]['height']-sy)<1e-6
                for identifier in (text_id,shape_id):
                    assert node(identifier)['font_size']==before[identifier]['font_size']
                expect(locator(text_id).locator('.node-content')).to_have_css('overflow', 'hidden')
                saved()
                page.evaluate('window.Chalkboard.setSelection([])')
                inserted=store.command('browser',{'op':'add','node':{'type':'text','text':'Other layer','x':-23,'y':9}})
                third_id=inserted['nodes'][-1]['id']
                page.wait_for_selector(f'.node[data-id="{third_id}"]',timeout=8000)
                locator(shape_id).click(button='right')
                page.get_by_role('menuitem',name='Bring to front',exact=True).click()
                eventually(lambda:state()['nodes'][-1]['id']==shape_id)
                assert [n['id'] for n in state()['nodes'] if n['id'] in (text_id,shape_id)]==[text_id,shape_id]
                page.get_by_role('button',name='Undo',exact=True).click()
                eventually(lambda:state()['nodes'][-1]['id']==third_id)
                page.get_by_role('button',name='Redo',exact=True).click()
                eventually(lambda:state()['nodes'][-1]['id']==shape_id)
                saved()

                print('Finder workspace navigation, one add action and dedicated file and folder icons')
                page.get_by_role('button',name='Add files or folders',exact=True).click()
                expect(page.locator('#picker-title')).to_have_text(root.name)
                assert not page.locator('#file-path,#files-up,#path-form,#add-folder,#picker-note').count()
                expect(page.get_by_role('button',name='Close folder window',exact=True)).to_be_visible()
                assert page.locator('#files-dialog .dialog-footer button').count()==1
                assert not page.get_by_role('button',name='Go',exact=True).count()
                folder=page.get_by_role('treeitem').filter(has_text='folder')
                folder.dblclick()
                expect(page.get_by_role('treeitem').filter(has_text='nested.txt')).to_be_visible()
                expect(page.locator('#picker-title')).to_have_text(root.name)
                page.locator('#file-breadcrumbs').get_by_role('button',name=root.name,exact=True).click()
                page.get_by_role('treeitem').filter(has_text='notes.txt').click()
                icons=page.locator('#file-list .file-row-icon')
                expect(folder.locator('img')).to_have_attribute('src', '/icons/folder.svg')
                assert all(icons.evaluate_all('(xs)=>xs.map(x=>x.complete&&x.naturalWidth>0)'))
                page.get_by_role('button',name='Add selected',exact=True).click()
                source_id=eventually(lambda:next((n['id'] for n in state()['nodes'] if n.get('source',{}).get('name')=='notes.txt'),None))
                saved()
                # Position the reference away from text/shapes, without source writes.
                store.command('browser',{'op':'update','id':source_id,'changes':{'x':-24,'y':3,'width':13,'height':8}})
                eventually(lambda:locator(source_id).get_attribute('style') and 'left: -576px' in locator(source_id).get_attribute('style'))
                pre=locator(source_id).locator('.file-preview')
                expect(pre).to_contain_text('Original source text')
                before=node(source_id)
                box=pre.bounding_box()
                page.mouse.move(box['x']+40,box['y']+35)
                page.mouse.wheel(0,180)
                eventually(lambda:pre.evaluate('(p)=>p.scrollTop')>0)
                page.mouse.wheel(200,0)
                eventually(lambda:pre.evaluate('(p)=>p.scrollLeft')>0)
                # Pinching over a scrollable preview zooms the board; ordinary
                # wheel events above still scroll its native content instead.
                zoom_before=page.evaluate('new DOMMatrix(getComputedStyle(document.getElementById("world")).transform).a * Number(getComputedStyle(document.getElementById("world")).zoom)')
                page.keyboard.down('Control')
                page.mouse.wheel(0,-45)
                page.keyboard.up('Control')
                eventually(lambda:page.evaluate('new DOMMatrix(getComputedStyle(document.getElementById("world")).transform).a * Number(getComputedStyle(document.getElementById("world")).zoom)')>zoom_before)
                assert (node(source_id)['x'],node(source_id)['y'])==(before['x'],before['y'])
                page.locator('#zoom-level').click()
                box=pre.bounding_box()
                # Native scrollbar gutter interaction must never start a node move.
                page.mouse.move(box['x']+box['width']-2,box['y']+20)
                page.mouse.down();page.mouse.move(box['x']+box['width']-2,box['y']+70,steps=5);page.mouse.up()
                assert (node(source_id)['x'],node(source_id)['y'])==(before['x'],before['y'])
                assert page.evaluate('getSelection().toString()')==''
                # The preview body remains a drag surface; only scrollbar gutters
                # and wheel gestures keep their native scrolling behavior.
                before_body=node(source_id)
                scroll_before=pre.evaluate('(p)=>({top:p.scrollTop,left:p.scrollLeft})')
                drag(pre,18,12)
                eventually(lambda:node(source_id)['x']!=before_body['x'])
                assert abs(node(source_id)['x']-before_body['x']-18/24)<.02
                assert abs(node(source_id)['y']-before_body['y']-12/24)<.02
                saved()
                scroll_after=pre.evaluate('(p)=>({top:p.scrollTop,left:p.scrollLeft})')
                assert abs(scroll_after['top']-scroll_before['top'])<1,(scroll_before,scroll_after)
                assert abs(scroll_after['left']-scroll_before['left'])<1,(scroll_before,scroll_after)
                original_source=source.read_bytes()
                locator(source_id).locator('.file-header').click(button='right')
                page.get_by_role('menuitem',name='Collapse node',exact=True).click()
                eventually(lambda:node(source_id)['collapsed'])
                locator(source_id).click(button='right')
                page.get_by_role('menuitem',name='Expand node',exact=True).click()
                eventually(lambda:not node(source_id)['collapsed'])
                assert source.read_bytes()==original_source
                saved()

                print('Folder selection and CSV scrolling use the same workspace picker')
                page.get_by_role('button',name='Add files or folders',exact=True).click()
                page.get_by_role('treeitem').filter(has_text='folder').click()
                page.get_by_role('treeitem').filter(has_text='results.csv').click(modifiers=['Control'])
                page.locator('#add-files').click()
                csv_id=eventually(lambda:next((n['id'] for n in state()['nodes'] if n.get('source',{}).get('name')=='results.csv'),None))
                folder_id=eventually(lambda:next((n['id'] for n in state()['nodes'] if n['type']=='folder'),None))
                assert node(folder_id)['collapsed']
                saved()
                store.command('browser',{'op':'update','id':csv_id,'changes':{'x':-24,'y':12,'width':13,'height':5}})
                eventually(lambda:'top: 288px' in (locator(csv_id).get_attribute('style') or ''))
                csv_pre=locator(csv_id).locator('.file-preview')
                expect(csv_pre).to_contain_text('run,score,notes')
                csv_before=node(csv_id)
                csv_box=csv_pre.bounding_box()
                page.mouse.move(csv_box['x']+40,csv_box['y']+25)
                page.mouse.wheel(140,130)
                eventually(lambda:csv_pre.evaluate('(p)=>p.scrollTop')>0 and csv_pre.evaluate('(p)=>p.scrollLeft')>0)
                assert (node(csv_id)['x'],node(csv_id)['y'])==(csv_before['x'],csv_before['y'])

                print('Image proportional resize, crop UI, source integrity and undo')
                image_id=add_fixture('dog.jpg',7,5,10,8)
                # Earlier pinch/reset changes pan; frame the board so crop handles
                # are real on-screen pointer targets rather than offscreen geometry.
                page.get_by_role('button',name='Fit all nodes',exact=True).click()
                selected(image_id)
                assert not page.locator('.resize-handle[data-corner="e"]').count()
                expect(locator(image_id).locator('img')).to_have_js_property('naturalWidth',1500)
                before=node(image_id)
                drag(page.locator('.resize-handle[data-corner="se"]'),35,8)
                eventually(lambda:node(image_id)['width']>before['width'])
                assert abs(node(image_id)['width']/node(image_id)['height']-before['width']/before['height'])<1e-6
                image_source=(root/'dog.jpg').read_bytes()
                page.get_by_role('button',name='Crop image',exact=True).click()
                expect(page.locator('#crop-source')).to_be_visible()
                assert not page.locator('#crop-dialog').count()
                assert page.locator('#toolbar #crop-actions').count()==1
                eventually(lambda:page.locator('#crop-source').evaluate('(p)=>p.naturalWidth')>0)
                expect(page.locator('#crop-region')).to_be_visible()
                crop_box=page.locator('#crop-source').bounding_box()
                # Start a new crop by resetting and dragging a corner inward.
                page.get_by_role('button',name='Reset crop',exact=True).click()
                handle=page.locator('#crop-region [data-crop-corner="se"]')
                drag(handle,-crop_box['width']*.25,-crop_box['height']*.2)
                page.get_by_role('button',name='Apply crop',exact=True).click()
                eventually(lambda:node(image_id).get('crop',{}).get('width',1)<.9)
                assert (root/'dog.jpg').read_bytes()==image_source
                cropped=node(image_id)['crop']
                expect(page.locator('#crop-overlay')).not_to_be_visible()
                expect(locator(image_id).locator('.image-crop-viewport')).to_be_visible()
                eventually(lambda:locator(image_id).locator('img').evaluate('(image)=>image.complete&&image.naturalWidth===1500'))
                assert 0<=cropped['x']<1 and 0<cropped['width']<1
                # The crop coordinates refer to source pixels, not the node's
                # letterboxed image element. Use a 3:2 photo in a 5:4 node.
                image_box=locator(image_id).locator('img').bounding_box()
                viewport=locator(image_id).locator('.node-content').bounding_box()
                expected_scale=min(viewport['width']/(1500*cropped['width']),viewport['height']/(1000*cropped['height']))
                assert abs(image_box['width']/image_box['height']-1.5)<.005,image_box
                assert abs(image_box['width']-1500*expected_scale)<2,(image_box,viewport,cropped)
                visible_left=image_box['x']+cropped['x']*image_box['width']
                visible_top=image_box['y']+cropped['y']*image_box['height']
                visible_width=image_box['width']*cropped['width']
                visible_height=image_box['height']*cropped['height']
                assert visible_left>=viewport['x']-1 and visible_top>=viewport['y']-1
                assert visible_left+visible_width<=viewport['x']+viewport['width']+1
                assert visible_top+visible_height<=viewport['y']+viewport['height']+1
                page.get_by_role('button',name='Undo',exact=True).click()
                eventually(lambda:not node(image_id).get('crop'))
                page.get_by_role('button',name='Redo',exact=True).click()
                eventually(lambda:node(image_id).get('crop')==cropped)
                assert (root/'dog.jpg').read_bytes()==image_source
                saved()

                print('Single and mixed context eligibility, repeated More toggles, and layer steps')
                selected(shape_id)
                page.keyboard.press('Control+Shift+g')
                eventually(lambda:not node(shape_id).get('group_id'))
                saved()
                selected(source_id)
                page.locator('#more').click()
                expect(page.get_by_role('menuitem',name='Collapse node',exact=True)).to_be_visible()
                assert 'scale' not in page.locator('#menu').inner_text().lower()
                assert 'all node' not in page.locator('#menu').inner_text()
                page.locator('#more').click()
                expect(page.locator('#menu')).not_to_be_visible()
                # Exercise a nested icon target, not only the button's own box.
                page.locator('#more').evaluate('''(button)=>{const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 24 24');const circle=document.createElementNS(svg.namespaceURI,'circle');circle.setAttribute('cx','12');circle.setAttribute('cy','12');circle.setAttribute('r','3');svg.append(circle);button.replaceChildren(svg);}''')
                for _ in range(2):
                    page.locator('#more svg').click()
                    expect(page.locator('#menu')).to_be_visible()
                    page.locator('#more svg').click()
                    expect(page.locator('#menu')).not_to_be_visible()
                page.evaluate('(ids)=>window.Chalkboard.setSelection(ids)', [image_id,source_id])
                before_preview, before_image = node(source_id), node(image_id)
                drag(page.locator('.resize-handle[data-corner="se"]'),35,15)
                eventually(lambda:node(source_id)['width']>before_preview['width'])
                after_preview, after_image = node(source_id), node(image_id)
                assert after_preview['font_size']==before_preview['font_size']
                assert after_image['width']>before_image['width']
                assert abs(after_image['width']/after_image['height']-before_image['width']/before_image['height'])<1e-6
                saved()
                unsupported_id=add_fixture('report.doc',-24,-15,10,2)
                selected(image_id)
                page.locator('#more').click()
                page.get_by_role('menuitem',name='Collapse node',exact=True).click()
                eventually(lambda:node(image_id)['collapsed'])
                saved()
                page.evaluate('(ids)=>window.Chalkboard.setSelection(ids)',[image_id,source_id,unsupported_id,shape_id])
                page.locator('#more').click()
                expect(page.get_by_role('menuitem',name='Collapse 1 of 4 nodes',exact=True)).to_be_visible()
                expect(page.get_by_role('menuitem',name='Expand 1 of 4 nodes',exact=True)).to_be_visible()
                assert 'scale' not in page.locator('#menu').inner_text().lower()
                page.get_by_role('menuitem',name='Collapse 1 of 4 nodes',exact=True).click()
                eventually(lambda:node(source_id)['collapsed'])
                assert not node(shape_id)['collapsed']
                page.locator('#more').click()
                expect(page.get_by_role('menuitem',name='Expand 2 of 4 nodes',exact=True)).to_be_visible()
                page.get_by_role('menuitem',name='Expand 2 of 4 nodes',exact=True).click()
                eventually(lambda:not node(source_id)['collapsed'] and not node(image_id)['collapsed'])
                assert node(unsupported_id)['collapsed']
                saved()
                # Up/down move one level; the selected pair's internal order stays fixed.
                pair=[source_id,shape_id]
                page.evaluate('(ids)=>window.Chalkboard.setSelection(ids)',pair)
                before_order=[n['id'] for n in state()['nodes']]
                relative=[identifier for identifier in before_order if identifier in pair]
                page.locator('#more').click()
                page.get_by_role('menuitem',name='Bring forward',exact=True).click()
                saved()
                assert [n['id'] for n in state()['nodes'] if n['id'] in pair]==relative
                page.locator('#more').click()
                page.get_by_role('menuitem',name='Send backward',exact=True).click()
                saved()
                assert [n['id'] for n in state()['nodes'] if n['id'] in pair]==relative
                selected(shape_id)
                page.locator('#canvas').focus();page.keyboard.press('Enter')
                expect(locator(shape_id).locator('[contenteditable=true]')).to_be_visible()
                assert page.evaluate('getSelection().toString()')=='Hello'
                page.keyboard.press('Escape')

                print('Source refresh, metadata, persistence and stale mutation rejection')
                source.write_text('Changed outside Chalkboard\n',encoding='utf-8')
                expect(locator(source_id).locator('.file-preview')).to_have_text('Changed outside Chalkboard\n',timeout=8000)
                source.unlink()
                page.wait_for_selector(f'.node[data-id="{source_id}"].missing',timeout=8000)
                page.locator('#board-name').click()
                page.get_by_role('textbox',name='Board description',exact=True).fill('A disposable acceptance board')
                page.get_by_role('button',name='Save',exact=True).click()
                eventually(lambda:state()['description']=='A disposable acceptance board')
                saved()
                page.reload()
                saved()
                assert locator(text_id).inner_text()=='A note with two lines\nSecond line'
                assert locator(shape_id).inner_text()=='Hello'
                expect(locator(shape_id).locator('.node-text-value')).to_have_css('text-decoration-line','underline line-through')
                expect(locator(shape_id).locator('.shape-background rect')).to_have_attribute('stroke-linecap','round')
                assert (root/'report.doc').read_bytes()==b'unsupported fixture; never edited'
                store.command('browser',{'op':'update','id':third_id,'changes':{'x':-20,'y':-14}})
                eventually(lambda:'top: -336px' in (locator(third_id).get_attribute('style') or ''))
                before=node(third_id)
                drag_box=locator(third_id).bounding_box()
                page.mouse.move(drag_box['x']+8,drag_box['y']+8)
                page.mouse.down();page.mouse.move(drag_box['x']+50,drag_box['y']+25,steps=6)
                store.command('browser',{'op':'describe','description':'Changed by another client'})
                page.mouse.up()
                expect(page.locator('#toast')).to_contain_text('changed elsewhere',timeout=8000)
                assert node(third_id)['x']==before['x'] and node(third_id)['y']==before['y']
                print('Escape cancels text placement before acknowledgment')
                count=len(state()['nodes'])
                page.get_by_role('button',name='Add text',exact=True).click()
                page.mouse.click(1180,850)
                expect(page.locator('.node.editing [contenteditable="true"]')).to_be_visible()
                page.keyboard.insert_text('Discard this draft')
                page.keyboard.press('Escape')
                eventually(lambda:len(state()['nodes'])==count and page.locator('.node.editing').count()==0)
                saved()
                assert not errors,f'Browser errors: {errors}'
                if screenshot:
                    page.screenshot(path=str(screenshot))
                print('Shape menu follows ellipses and diamonds and filters mixed corner edits')
                store.create_board('shapes')
                for x,kind in [(-14,'rectangle'),(-4,'ellipse'),(6,'diamond')]:
                    store.command('shapes', {'op':'add', 'node':{
                        'type':'shape', 'shape':kind, 'x':x, 'y':-2, 'width':8, 'height':4}})
                page.goto(server.url.split('?')[0] + '?board=shapes')
                for kind,tag in [('ellipse','ellipse'),('diamond','polygon')]:
                    page.locator('.node.'+kind).click()
                    page.locator('#shape-style-button').click()
                    expect(icon.locator(tag)).to_be_visible()
                    expect(panel.locator('[data-field=rounded]')).to_be_hidden()
                    panel.get_by_role('button',name='Dashed').click()
                    expect(page.locator('.node.'+kind+' svg '+tag)).to_have_attribute('stroke-dasharray','8 6')
                    expect(icon.locator(tag)).to_have_attribute('stroke-dasharray','4 3')
                page.locator('.node.rectangle').click(modifiers=['Shift'])
                page.locator('#shape-style-button').click()
                panel.get_by_role('button',name='Rounded corners').click()
                saved()
                rectangle,ellipse,diamond = store.get_board('shapes')['nodes']
                assert rectangle['rounded'] and 'rounded' not in diamond and 'rounded' not in ellipse

                # Repeated paragraphs must resolve by source position even after wrapping.
                store.create_board('paragraphs')
                paragraph = 'Repeated **words** ' + 'wrapped text ' * 30
                (root / 'repeat.md').write_text('\n\n'.join([paragraph] * 40), encoding='utf-8')
                store.command('paragraphs', {'op':'add', 'node':{
                    'file':'repeat.md', 'x':-9, 'y':-9, 'width':18, 'height':18}})
                page.goto(server.url.split('?')[0] + '?board=paragraphs')
                target = page.locator('.markdown p').nth(20)
                target.evaluate('p => p.scrollIntoView({block:"center"})')
                preview = page.locator('.markdown')
                offset = preview.evaluate('p => p.scrollTop')
                assert offset > 0
                for delta in (-100, 100):
                    preview.dispatch_event('wheel', {'ctrlKey': True, 'deltaY': delta,
                                                     'clientX': 640, 'clientY': 360})
                    expect(page.locator('#world')).to_have_css('will-change', 'auto')
                    assert preview.evaluate('p => p.scrollTop') == offset
                target.dblclick()
                editor = page.locator('.markdown-source')
                expect(editor).to_have_js_property('selectionStart', 20 * (len(paragraph) + 2))
                assert editor.evaluate('e => e.scrollTop > e.scrollHeight * .3')
                editor.press('Escape')
                expect(editor).to_have_count(0)
                assert not errors, errors
                # Signed domains move zero independently of the axis title.
                store.create_board('axes')
                store.command('axes', {'op':'add', 'node':{
                    'type':'graph', 'x':-9, 'y':-6,
                    'graph':{'kind':'scatter', 'x':'Wind', 'y':'Drift', 'title':'Wind' * 36,
                             'rows':[{'Wind':-20,'Drift':-10},{'Wind':4,'Drift':30}]}}})
                page.goto(server.url.split('?')[0] + '?board=axes')
                chart = page.locator('.graph svg')
                expect(chart.locator('circle')).to_have_count(2)
                assert chart.evaluate("""svg => {
                    const host = svg.parentElement;
                    const title = host.querySelector('strong');
                    const range = document.createRange();
                    range.selectNodeContents(title);
                    const bounds = selector => svg.querySelector(selector).getBoundingClientRect();
                    return range.getClientRects().length > 1 &&
                        range.getBoundingClientRect().bottom + 3 <= svg.getBoundingClientRect().top &&
                        bounds('[aria-label="x-axis tick"]').bottom + 2 <= bounds('[aria-label="x-axis tick label"]').top &&
                        bounds('[aria-label="x-axis label"]').bottom <= host.getBoundingClientRect().bottom;
                }""")
                for axis, title in [('x','Wind'), ('y','Drift')]:
                    label = chart.locator(f'[aria-label="{axis}-axis label"] text')
                    expect(label).to_have_text(title)
                    assert label.evaluate("""(text, axis) => {
                        const bounds = text.getBoundingClientRect();
                        const center = b => axis === 'x' ? b.x+b.width/2 : b.y+b.height/2;
                        const dots = [...text.ownerSVGElement.querySelectorAll('circle')];
                        const [a,b] = dots.map(dot => center(dot.getBoundingClientRect()));
                        return Math.abs(center(bounds)-(a+b)/2) < 2 &&
                            (axis === 'y' ? bounds.height > bounds.width : bounds.width > bounds.height);
                    }""", axis)
                assert not errors, errors
                # Opening a modal must not outline its frame, title or first button.
                for trigger in ('#file-tool', '#graph-tool', '#board-name', '.graph'):
                    if trigger == '.graph':
                        page.locator(trigger).dblclick()
                    else:
                        page.click(trigger)
                    dialog = page.locator('dialog[open]')
                    expect(dialog).to_be_focused()
                    expect(dialog).to_have_css('outline-style', 'none')
                    page.keyboard.press('Tab')
                    close = dialog.locator('.close-button')
                    expect(close).to_be_focused()
                    expect(close).to_have_css('outline-style', 'solid')
                    page.keyboard.press('Escape')
                    expect(dialog).to_have_count(0)
                assert not errors, errors
                browser.close()
                print('Browser acceptance checks passed (isolated temporary board).')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--headed',action='store_true')
    parser.add_argument('--screenshot',type=Path)
    arguments=parser.parse_args()
    run(headed=arguments.headed,screenshot=arguments.screenshot)
