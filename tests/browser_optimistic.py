"""Optional deterministic browser checks for slow-server optimistic UI behavior."""
from __future__ import annotations

import copy
from pathlib import Path
import shutil
import sys
import tempfile
import threading

from PIL import Image
from pillow_heif import register_heif_opener

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from chalkboard.store import ChalkboardError, Store
from viewer_helpers import SAMPLE_FILES, record_page_errors, running_viewer


def run():
    from playwright.sync_api import sync_playwright, expect
    with tempfile.TemporaryDirectory(prefix='chalkboard-optimistic-') as temporary:
        root=Path(temporary)
        shutil.copyfile(SAMPLE_FILES/'dog.jpg',root/'dog.jpg')
        register_heif_opener()
        Image.new('RGB',(80,120),'red').save(root/'portrait.HEIC', format='HEIF')
        (root/'notes.md').write_text('Lazy preview source',encoding='utf-8')
        (root/'folder').mkdir()
        shutil.copyfile(root/'dog.jpg',root/'folder'/'dog.jpg')
        store=Store(root);store.init();store.create_board('latency')
        release = threading.Event()
        release.set()
        entered = threading.Event()
        reject = {'next': False}
        requests = []
        with running_viewer(root, 'latency') as server, sync_playwright() as p:
            original = server.store.command

            def gated(*args, **kwargs):
                requests.append(copy.deepcopy(args[1]))
                entered.set()
                if not release.wait(15):
                    raise ChalkboardError('TEST_TIMEOUT', 'Test did not release the command.', 503)
                if reject['next']:
                    reject['next'] = False
                    raise ChalkboardError('TEST_REJECTION', 'Forced save rejection for rollback coverage.', 400)
                return original(*args, **kwargs)

            server.store.command = gated
            try:
                browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
                page=browser.new_page(viewport={'width':1440,'height':1000})
                errors = record_page_errors(page)
                page.goto(server.url)
                expect(page.locator('#save-state')).to_have_text('Saved')
                loc=lambda identifier:page.locator(f'.node[data-id="{identifier}"]')
                state=lambda:store.get_board('latency')
                def saved():expect(page.locator('#save-state')).to_have_text('Saved')
                def arm():entered.clear();release.clear()
                def shape(tool,x,y,width,height):
                    page.get_by_role('button',name='Add '+tool,exact=True).click()
                    page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+width,y+height,steps=5)
                    preview=page.locator('.creation-preview')
                    expect(preview).to_be_visible()
                    assert preview.locator('svg '+{'rectangle':'rect','ellipse':'ellipse','diamond':'polygon'}[tool]).count()==1
                    page.mouse.up()
                    current=page.locator('.node.selected')
                    expect(current).to_be_visible()
                    return current.get_attribute('data-id')
                def drag(element,dx,dy):
                    rect=element.bounding_box();x,y=rect['x']+rect['width']/2,rect['y']+rect['height']/2
                    page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+dx,y+dy,steps=5);page.mouse.up()

                print('Live shape bodies, stable queued client IDs and immediate deletion before acknowledgment')
                arm()
                first=shape('rectangle',250,250,200,100)
                assert entered.wait(2)
                assert not state()['nodes']
                second=shape('ellipse',780,300,180,110)
                assert first!=second and first.startswith('node_') and len(first)==37
                expect(loc(first)).to_be_visible();expect(loc(second)).to_be_visible()
                before=loc(second).bounding_box()
                drag(loc(second),35,25)
                after=loc(second).bounding_box()
                assert abs(after['x']-before['x']-35)<1
                loc(first).click();page.keyboard.press('Delete')
                assert not loc(first).count() and loc(second).count()==1
                assert not state()['nodes']
                page.evaluate('''(id)=>{window.deletedReappeared=false;window.deletionObserver=new MutationObserver(()=>{if(document.querySelector('.node[data-id="'+id+'"]'))window.deletedReappeared=true;});window.deletionObserver.observe(document.getElementById('nodes'),{childList:true,subtree:true});}''',first)
                release.set();saved()
                assert not page.evaluate('()=>{window.deletionObserver.disconnect();return window.deletedReappeared;}'), 'Deleted node flickered back during acknowledgments'
                final=state()['nodes']
                assert len(final)==1 and final[0]['id']==second,final
                assert abs(final[0]['x']*24+720-after['x'])<1
                assert [r['op'] for r in requests]==['add','add','transform','remove'],requests
                assert requests[0]['node']['id']==first and requests[1]['node']['id']==second
                assert requests[2]['nodes'][0]['id']==second and requests[3]['ids']==[first]

                print('Rejected deletion restores acknowledged node and retains failure status')
                arm();reject['next']=True
                loc(second).click();page.keyboard.press('Delete')
                assert entered.wait(2)
                assert not loc(second).count()
                assert state()['nodes'][0]['id']==second
                release.set()
                expect(loc(second)).to_be_visible()
                expect(page.locator('#toast')).to_contain_text('Forced save rejection')
                expect(page.locator('#save-state')).to_have_text('Change not saved')
                page.wait_for_timeout(2200)
                expect(page.locator('#save-state')).to_have_text('Change not saved')

                print('File title, icon and image body appear while add is still waiting on the server')
                page.get_by_role('button',name='Add files or folders',exact=True).click()
                page.get_by_role('treeitem').filter(has_text='notes.md').click()
                arm();page.locator('#add-files').click()
                assert entered.wait(2)
                frame=page.locator('.node.file').filter(has_text='notes.md')
                expect(frame).to_be_visible()
                expect(frame.locator('.file-header img')).to_have_js_property('naturalWidth',64)
                expect(frame.locator('.file-preview')).to_have_text('Lazy preview source')
                assert len(state()['nodes'])==1
                print('Copy a pending file and move its duplicate before either save returns')
                frame.locator('.file-header').click()
                page.keyboard.press('Control+c')
                page.mouse.move(240,760)
                page.keyboard.press('Control+v')
                duplicate=page.locator('.node.file.selected')
                expect(duplicate.locator('.file-preview')).to_have_text('Lazy preview source')
                pasted_id=duplicate.get_attribute('data-id')
                drag(duplicate,48,0)
                assert len(state()['nodes'])==1
                release.set();saved()
                original_file,copy_file=state()['nodes'][-2:]
                assert copy_file['id']==pasted_id and copy_file['source']==original_file['source']
                assert abs((copy_file['x']+copy_file['width']/2)*24+720-288)<1
                page.keyboard.press('Delete');saved()

                print('Picker drag reveals actual photo before drop, restores picker, and cancels without adding')
                page.get_by_role('button',name='Add files or folders',exact=True).click()
                row=page.get_by_role('treeitem').filter(has_text='dog.jpg')
                rect=row.bounding_box()
                arm()
                page.mouse.move(rect['x']+80,rect['y']+rect['height']/2);page.mouse.down()
                page.mouse.move(1030,720,steps=8)
                assert not page.locator('#files-dialog').evaluate('(dialog)=>dialog.open')
                ghost=page.locator('.file-drag-preview')
                expect(ghost).to_be_visible()
                expect(ghost.locator('img')).to_have_js_property('naturalWidth',1500)
                assert len(state()['nodes'])==2
                point=ghost.bounding_box()
                assert abs(point['width']/point['height']-1.5)<.001,point
                assert abs(point['x']-1030)<2 and abs(point['y']-720)<2
                page.mouse.up()
                expect(page.locator('#files-dialog')).to_be_visible()
                assert entered.wait(2)
                assert len(state()['nodes'])==2
                photo=page.locator('.node.image')
                expect(photo).to_be_visible()
                expect(photo.locator('img')).to_have_js_property('naturalWidth',1500)
                release.set();saved()
                saved_photo=photo.bounding_box()
                for axis in ('x','y','width','height'):
                    assert abs(point[axis]-saved_photo[axis])<1,(point,saved_photo)
                assert len(state()['nodes'])==3
                count=len(state()['nodes'])
                row=page.get_by_role('treeitem').filter(has_text='dog.jpg')
                rect=row.bounding_box()
                page.mouse.move(rect['x']+80,rect['y']+rect['height']/2);page.mouse.down();page.mouse.move(1150,800,steps=8)
                expect(page.locator('.file-drag-preview')).to_be_visible()
                page.keyboard.press('Escape');page.mouse.up()
                expect(page.locator('#files-dialog')).to_be_visible()
                assert not page.locator('.file-drag-preview').count()
                assert len(state()['nodes'])==count
                page.keyboard.press('Escape')

                print('Folder-node contents support the same photo drag behavior')
                folder=store.command('latency',{'op':'add','node':{'file':str(root/'folder'),'x':-20,'y':10}})['nodes'][-1]
                page.wait_for_selector(f'.node[data-id="{folder["id"]}"]',timeout=8000)
                loc(folder['id']).dblclick()
                expect(page.get_by_role('treeitem').filter(has_text='dog.jpg')).to_be_visible()
                row=page.get_by_role('treeitem').filter(has_text='dog.jpg');rect=row.bounding_box()
                page.mouse.move(rect['x']+80,rect['y']+rect['height']/2);page.mouse.down();page.mouse.move(1080,850,steps=7)
                expect(page.locator('.file-drag-preview img')).to_have_js_property('naturalWidth',1500)
                page.mouse.up();expect(page.locator('#files-dialog')).to_be_visible()
                saved();assert len(state()['nodes'])==5
                page.locator('#file-breadcrumbs').get_by_role('button',name=root.name,exact=True).click()
                folder_row=page.get_by_role('treeitem').filter(has_text='folder')
                rect=folder_row.bounding_box()
                page.mouse.move(rect['x']+80,rect['y']+rect['height']/2);page.mouse.down();page.mouse.move(1120,780,steps=7)
                expect(page.locator('.file-drag-preview.folder')).to_be_visible()
                expect(page.locator('.file-drag-preview.folder .file-header')).to_contain_text('folder')
                page.mouse.up();expect(page.locator('#files-dialog')).to_be_visible()
                saved();assert len(state()['nodes'])==6
                assert len([node for node in state()['nodes'] if node['type']=='folder'])==2
                page.keyboard.press('Escape')
                print('HEIC preview uses the portrait ratio before and after saving')
                page.get_by_role('button',name='Add files or folders',exact=True).click()
                page.get_by_role('treeitem').filter(has_text='portrait.HEIC').click()
                arm();page.locator('#add-files').click()
                assert entered.wait(2)
                portrait=page.locator('.node.image.selected')
                expect(portrait.locator('img')).to_have_js_property('naturalWidth',80)
                rect=portrait.bounding_box()
                assert abs(rect['width']/rect['height']-2/3)<.001,rect
                release.set();saved()
                expect(portrait.locator('img')).to_have_js_property('naturalHeight',120)
                rect=portrait.bounding_box()
                assert abs(rect['width']/rect['height']-2/3)<.001,rect
                page.keyboard.press('Delete');saved()

                print('Unicode text typing and Enter remain immediate while backend creation is blocked')
                count=len(state()['nodes'])
                request_start=len(requests)
                arm()
                page.get_by_role('button',name='Add text',exact=True).click()
                page.mouse.click(550,860)
                editor=page.locator('.node.editing [contenteditable="true"]')
                expect(editor).to_be_visible()
                assert entered.wait(2)
                draft=page.locator('.node.editing').get_attribute('data-id')
                page.keyboard.insert_text('Latency café 你好')
                page.keyboard.press('Control+b')
                page.keyboard.press('Control+i')
                expect(editor).to_have_css('font-weight','700')
                expect(editor).to_have_css('font-style','italic')
                page.keyboard.press('Backspace')
                page.keyboard.insert_text('好')
                page.keyboard.type(' typed',delay=5)
                expect(editor).to_have_text('Latency café 你好 typed')
                assert len(state()['nodes'])==count
                page.keyboard.press('Enter')
                assert not page.locator('[contenteditable="true"]').count()
                expect(loc(draft)).to_have_text('Latency café 你好 typed')
                assert len(state()['nodes'])==count
                assert [r['op'] for r in requests[request_start:]]==['add']
                release.set();saved()
                assert len(state()['nodes'])==count+1
                committed=next(n for n in state()['nodes'] if n['id']==draft)
                assert committed['text']=='Latency café 你好 typed'
                assert committed['bold'] and committed['italic']
                assert [r['op'] for r in requests[request_start:]]==['add','update']

                print('Rejected creation cancels its dependent queued move and restores saved layout')
                baseline=state()['nodes']
                request_start=len(requests)
                arm();reject['next']=True
                rejected=shape('diamond',320,120,150,85)
                assert entered.wait(2)
                expect(loc(rejected)).to_be_visible()
                drag(loc(rejected),30,15)
                assert len(state()['nodes'])==len(baseline)
                release.set()
                expect(loc(rejected)).to_have_count(0)
                expect(page.locator('#save-state')).to_have_text('Change not saved')
                assert state()['nodes']==baseline
                assert [r['op'] for r in requests[request_start:]]==['add']
                print('Legacy colors and explicit overrides match the server before acknowledgment')
                count=len(state()['nodes'])
                arm()
                page.evaluate("""()=>{void Chalkboard.command({op:'batch',commands:[
                  {op:'add',node:{type:'shape',shape:'rectangle',text:'Legacy style',color:'#cd4237',x:-20,y:-12,width:6,height:3}},
                  {op:'add',node:{type:'shape',shape:'rectangle',text:'Explicit style',color:'#cd4237',font_color:'#ffffff',border_color:'#b65e3c',x:-12,y:-12,width:6,height:3}}
                ]});}""")
                assert entered.wait(2)
                legacy=page.locator('.node.shape').filter(has_text='Legacy style')
                explicit=page.locator('.node.shape').filter(has_text='Explicit style')
                expect(legacy.locator('.shape-background rect')).to_have_attribute('stroke','#cd4237')
                expect(legacy.locator('.node-text-value')).to_have_css('color','rgb(205, 66, 55)')
                expect(explicit.locator('.shape-background rect')).to_have_attribute('stroke','#b65e3c')
                expect(explicit.locator('.node-text-value')).to_have_css('color','rgb(255, 255, 255)')
                legacy_id=legacy.get_attribute('data-id');explicit_id=explicit.get_attribute('data-id')
                assert len(state()['nodes'])==count
                release.set();saved()
                committed={n['id']:n for n in state()['nodes']}
                assert committed[legacy_id]['font_color']=='#cd4237'
                assert committed[legacy_id]['border_color']=='#cd4237'
                assert committed[explicit_id]['font_color']=='#ffffff'
                assert committed[explicit_id]['border_color']=='#b65e3c'
                assert not errors,errors
                browser.close();print('Optimistic browser acceptance checks passed.')
            finally:
                release.set()


if __name__=='__main__':run()
