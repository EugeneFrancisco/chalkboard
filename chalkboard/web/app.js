'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const UNIT = 24;
  const boardName = new URLSearchParams(location.search).get('board') || 'default';
  const canvas = $('canvas'), world = $('world'), nodesElement = $('nodes');
  let board = {nodes: [], revision: 0}, revision = 0, selection = new Set();
  let camera = {x: innerWidth / 2, y: innerHeight / 2, zoom: 1};
  let gesture = null, editing = null, pending = 0, queue = Promise.resolve(), polling = false;
  let activeTool = null, placement = null;
  let spaceHeld = false, previewCache = new Map(), toastTimer, mutationEpoch = 0;
  const svgNS = 'http://www.w3.org/2000/svg';
  const colors = ['#292d2a', '#ffffff', '#b65e3c', '#cd4237', '#e8bc42'];
  const textExtensions = /\.(txt|md|py|js|ts|jsx|tsx|json|csv|log|yaml|yml|toml|ini|cfg|css|html|xml|sh|rs|go|c|cpp|h|sql|r)$/i;
  const apiURL = (path, params = {}) => {
    const url = new URL(path, location.origin);
    url.searchParams.set('board', boardName);
    for (const [key, value] of Object.entries(params)) url.searchParams.set(key, value);
    return url;
  };
  async function api(path, options = {}) {
    const response = await fetch(apiURL(path), {credentials: 'same-origin', ...options});
    let result;
    try { result = await response.json(); } catch (_) { throw new Error('The server returned an unreadable response.'); }
    if (!response.ok) {
      const error = new Error(result.error?.message || 'The operation could not be completed.');
      error.code = result.error?.code; throw error;
    }
    return result;
  }
  function toast(message, long = false) {
    clearTimeout(toastTimer); $('toast').textContent = message; $('toast').hidden = false;
    toastTimer = setTimeout(() => { $('toast').hidden = true; }, long ? 12000 : 5500);
  }
  $('toast').onclick = () => { $('toast').hidden = true; };
  function saveState(message, error = false) { $('save-state').textContent = message; $('save-state').classList.toggle('error', error); }
  function adopt(next) {
    board = next; revision = next.revision;
    selection = new Set([...selection].filter(id => next.nodes.some(n => n.id === id)));
    document.title = `${next.name} · Chalkboard`;
    $('board-name').textContent = next.name;
    $('board-name').title = next.description || 'Edit board description';
    render();
  }
  async function loadBoard() {
    try { adopt(await api('/api/board')); saveState('Saved'); }
    catch (error) { saveState('Disconnected', true); toast(error.message, true); }
  }
  function command(change, options = {}) {
    pending++; saveState('Saving…');
    const epoch = mutationEpoch;
    const task = queue.then(async () => {
      if (epoch !== mutationEpoch) { const error = new Error('Queued change cancelled.'); error.cancelled = true; throw error; }
      const next = await api('/api/command', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({...change, expected_revision: revision})});
      revision = next.revision;
      if (pending === 1 && !gesture && !editing) adopt(next);
      else { board.revision = next.revision; board.can_undo = next.can_undo; board.can_redo = next.can_redo; }
      if (options.selectAdded) {
        // The caller supplies its pre-command IDs because adopt may have run already.
        const added = next.nodes.filter(n => !options.previousIDs.has(n.id));
        if (added.length) selection = new Set(added.map(n => n.id));
        if (pending === 1 && !gesture && !editing) { adopt(next); if (options.edit && added.length === 1) startEdit(added[0].id); }
      }
      return next;
    });
    queue = task.catch(async error => {
      if (error.cancelled) return;
      mutationEpoch++;
      toast(error.code === 'STALE_REVISION' ? 'This board changed elsewhere. The latest saved layout has been loaded; please retry your change.' : error.message, true);
      if (!gesture && !editing) {
        try { adopt(await api('/api/board')); } catch (_) { /* keep the last visible state */ }
      }
      saveState('Change not saved', true);
    }).finally(() => { pending--; if (!pending) { if (!$('save-state').classList.contains('error')) saveState('Saved'); updateToolbar(); } });
    // Keep errors observable to callers without an unhandled rejection.
    return task.catch(() => null);
  }
  const fontStack = family => !family || family === 'Helvetica' ? 'Helvetica, Arial, sans-serif' : family;
  const nodeById = id => board.nodes.find(n => n.id === id);
  const selected = () => board.nodes.filter(n => selection.has(n.id));
  const worldPoint = event => ({x: (event.clientX - camera.x) / (camera.zoom * UNIT), y: (event.clientY - camera.y) / (camera.zoom * UNIT)});
  function bounds(nodes = selected()) {
    if (!nodes.length) return null;
    const x = Math.min(...nodes.map(n => n.x)), y = Math.min(...nodes.map(n => n.y));
    return {x, y, width: Math.max(...nodes.map(n => n.x + n.width)) - x, height: Math.max(...nodes.map(n => n.y + n.height)) - y};
  }
  function expandGroups(ids) {
    const result = new Set(ids);
    const groups = new Set(board.nodes.filter(n => result.has(n.id) && n.group_id).map(n => n.group_id));
    for (const n of board.nodes) if (groups.has(n.group_id)) result.add(n.id);
    return result;
  }
  function setSelection(ids) { selection = expandGroups(ids); renderSelection(); updateToolbar(); }
  function view() {
    world.style.transform = `translate(${camera.x}px,${camera.y}px) scale(${camera.zoom})`;
    const grid = UNIT * camera.zoom;
    canvas.style.backgroundSize = `${grid}px ${grid}px`;
    canvas.style.backgroundPosition = `${camera.x}px ${camera.y}px`;
    $('zoom-level').textContent = `${Math.round(camera.zoom * 100)}%`;
  }
  function zoomAt(factor, sx = innerWidth / 2, sy = innerHeight / 2) {
    const zoom = Math.max(.12, Math.min(4, camera.zoom * factor));
    const k = zoom / camera.zoom;
    camera.x = sx - (sx - camera.x) * k; camera.y = sy - (sy - camera.y) * k; camera.zoom = zoom; view();renderSelection();
  }
  function fit() {
    const b = bounds(board.nodes);
    if (!b) { camera = {x: innerWidth / 2, y: innerHeight / 2, zoom: 1}; view(); return; }
    const zoom = Math.min(1.5, Math.max(.12, Math.min((innerWidth - 180) / (b.width * UNIT), (innerHeight - 210) / (b.height * UNIT))));
    camera = {x: innerWidth / 2 - (b.x + b.width / 2) * UNIT * zoom, y: (innerHeight + 40) / 2 - (b.y + b.height / 2) * UNIT * zoom, zoom}; view();renderSelection();
  }
  function sourceMissing(node) { return node.source && node.source.exists === false; }
  function isPreview(node) { return node.source?.kind === 'text' || textExtensions.test(node.source?.name || ''); }
  function canExpand(node) { return !!node.collapsed && (node.expandable === true || node.type === 'image' || (node.type === 'file' && isPreview(node))); }
  function styleNode(element, node) {
    element.style.left = `${node.x * UNIT}px`; element.style.top = `${node.y * UNIT}px`;
    element.style.width = `${node.width * UNIT}px`; element.style.height = `${node.height * UNIT}px`;
    element.style.fontFamily = fontStack(node.font_family);
    element.style.fontSize = `${node.font_size || 24}px`; element.style.color = node.font_color || node.color || colors[0];
  }
  function shapeBackground(node) {
    const svg = document.createElementNS(svgNS, 'svg'); svg.setAttribute('class', 'shape-background'); svg.setAttribute('viewBox', '0 0 100 100'); svg.setAttribute('preserveAspectRatio', 'none');
    let shape;
    if (node.shape === 'ellipse') { shape = document.createElementNS(svgNS, 'ellipse'); for (const [k,v] of Object.entries({cx:50,cy:50,rx:49,ry:49})) shape.setAttribute(k,v); }
    else if (node.shape === 'diamond') { shape = document.createElementNS(svgNS, 'polygon'); shape.setAttribute('points', '50,1 99,50 50,99 1,50'); }
    else { shape = document.createElementNS(svgNS, 'rect'); for (const [k,v] of Object.entries({x:1,y:1,width:98,height:98,rx:1})) shape.setAttribute(k,v); }
    shape.setAttribute('fill', node.fill || '#ffffff'); shape.setAttribute('stroke', node.border_color || node.color || colors[0]); shape.setAttribute('stroke-width', node.stroke_width ?? 1.5); shape.setAttribute('vector-effect','non-scaling-stroke'); svg.append(shape); return svg;
  }
  function alignText(wrapper,node) {
    wrapper.style.display='flex'; wrapper.style.textAlign=node.horizontal_align || (node.type==='shape'?'center':'left');
    wrapper.style.justifyContent=({left:'flex-start',center:'center',right:'flex-end'})[node.horizontal_align || (node.type==='shape'?'center':'left')];
    wrapper.style.alignItems=({top:'flex-start',middle:'center',bottom:'flex-end'})[node.vertical_align || (node.type==='shape'?'middle':'top')];
    if(node.type==='text')wrapper.style.padding='0';
  }
  function fitShapeText(wrapper,node) {
    if(!wrapper)return;
    const value=wrapper.querySelector('.node-text-value');if(!value)return;
    let size=node.font_size || 24;value.style.fontSize=`${size}px`;
    const style=getComputedStyle(wrapper),availableHeight=wrapper.clientHeight-parseFloat(style.paddingTop)-parseFloat(style.paddingBottom);
    while(size>8&&(value.scrollHeight>availableHeight+1||value.scrollWidth>wrapper.clientWidth-parseFloat(style.paddingLeft)-parseFloat(style.paddingRight)+1)){value.style.fontSize=`${--size}px`;}
  }
  function textContent(node,content) {
    const wrapper=document.createElement('div');wrapper.className='node-text';alignText(wrapper,node);
    const value=document.createElement('span');value.className='node-text-value';value.textContent=node.text || '';value.style.whiteSpace='pre-wrap';value.style.overflowWrap='anywhere';value.style.maxWidth='100%';value.style.minWidth='1px';value.style.outline='none';
    wrapper.append(value);content.append(wrapper);
    if(node.type==='shape')requestAnimationFrame(()=>fitShapeText(wrapper,node));
  }
  function layoutCroppedImage(image,node) {
    if(!node.crop||!image.naturalWidth||!image.naturalHeight)return;
    const crop=node.crop,content=image.closest('.node-content');if(!content)return;
    let viewport=image.parentElement;
    if(!viewport.classList.contains('image-crop-viewport')){
      viewport=document.createElement('div');viewport.className='image-crop-viewport';
      content.append(viewport);viewport.append(image);
    }
    const width=node.width*UNIT,height=node.height*UNIT;
    const cropWidth=image.naturalWidth*crop.width,cropHeight=image.naturalHeight*crop.height;
    const scale=Math.min(width/cropWidth,height/cropHeight);
    Object.assign(viewport.style,{position:'absolute',overflow:'hidden',
      width:`${cropWidth*scale}px`,height:`${cropHeight*scale}px`,
      left:`${(width-cropWidth*scale)/2}px`,top:`${(height-cropHeight*scale)/2}px`});
    // Crop coordinates belong to source pixels, not to an object-fit image box
    // that may contain letterboxing when source and node aspect ratios differ.
    Object.assign(image.style,{position:'absolute',width:`${image.naturalWidth*scale}px`,
      height:`${image.naturalHeight*scale}px`,maxWidth:'none',
      left:`${-crop.x*image.naturalWidth*scale}px`,top:`${-crop.y*image.naturalHeight*scale}px`,
      objectFit:'fill'});
  }
  function createNode(node) {
    const element = document.createElement('div'); element.className = `node ${node.type}${node.collapsed ? ' collapsed' : ''}${node.shape ? ' ' + node.shape : ''}${sourceMissing(node) ? ' missing' : ''}`; element.dataset.id = node.id;
    element.setAttribute('role', 'group'); element.setAttribute('aria-label', node.source?.name || `${node.type} node`);
    styleNode(element, node);
    const content = document.createElement('div'); content.className = 'node-content'; element.append(content);
    if (sourceMissing(node)) { content.textContent = `${node.source.name} can’t be found.`; }
    else if (node.collapsed || node.type === 'folder') {
      const header = document.createElement('div'); header.className = 'file-header';
      const glyph=document.createElement('img');glyph.className='file-icon';glyph.alt='';glyph.draggable=false;const kind=node.type==='folder'?'folder':node.type==='image'?'image':/\.docx?$/i.test(node.source?.name || '')?'word':/\.xlsx?$/i.test(node.source?.name || '')?'excel':isPreview(node)?'text':'generic';glyph.src=window.Chalkboard?.fileIcon?window.Chalkboard.fileIcon(node.source?.name || '',node.type):`/icons/${kind}.png`;
      const label=document.createElement('span'); label.textContent=node.source?.name || 'File'; header.append(glyph,label); content.append(header);
    } else if (node.type === 'text') {
      content.style.background=node.fill || 'transparent';content.style.border=`${node.stroke_width || 0}px solid ${node.border_color || 'transparent'}`;textContent(node,content);
    } else if (node.type === 'shape') {
      content.append(shapeBackground(node));textContent(node,content);
    } else if (node.type === 'image') {
      const image = document.createElement('img'); image.alt = node.source?.name || ''; image.draggable = false;
      image.src = apiURL('/api/source', {id: node.id, revision: node.source?.version || revision});
      image.onload=()=>layoutCroppedImage(image,node);
      content.append(image);
      if(image.complete)layoutCroppedImage(image,node);
      image.onerror = () => { if (image.isConnected) { content.textContent = 'Image unavailable'; content.classList.add('node-placeholder'); } };
    } else {
      const header = document.createElement('div'); header.className = 'file-header';
      const glyph=document.createElement('img');glyph.className='file-icon';glyph.alt='';glyph.draggable=false;const kind=node.type==='folder'?'folder':node.type==='image'?'image':/\.docx?$/i.test(node.source?.name || '')?'word':/\.xlsx?$/i.test(node.source?.name || '')?'excel':isPreview(node)?'text':'generic';glyph.src=window.Chalkboard?.fileIcon?window.Chalkboard.fileIcon(node.source?.name || '',node.type):`/icons/${kind}.png`;
      const label=document.createElement('span'); label.textContent=node.source?.name || 'File'; header.append(glyph,label); content.append(header);
      const pre=document.createElement('pre'); pre.className='file-preview'; content.append(pre);
      if (isPreview(node)) loadPreview(node, pre); else pre.textContent='Preview unavailable';
    }
    return element;
  }
  async function loadPreview(node, pre) {
    const key = `${node.id}:${node.source?.version || ''}`;
    if (previewCache.has(key)) { pre.textContent = previewCache.get(key); return; }
    pre.textContent = 'Loading…';
    try {
      const response = await fetch(apiURL('/api/source', {id:node.id, revision:node.source?.version || revision}), {credentials:'same-origin'});
      if (!response.ok) throw new Error();
      const text = await response.text(); previewCache.set(key, text); if (previewCache.size > 100) previewCache.delete(previewCache.keys().next().value);
      if (pre.isConnected) pre.textContent = text;
    } catch (_) { if (pre.isConnected) pre.textContent = 'Preview unavailable'; }
  }
  function render() {
    if (editing) return;
    nodesElement.replaceChildren(...board.nodes.map(createNode)); renderSelection(); updateToolbar();
    $('help').hidden = true;
  }
  function renderGeometry() {
    for (const node of board.nodes) {
      const element = [...nodesElement.children].find(el => el.dataset.id === node.id);
      if (element) { styleNode(element,node); if (node.type === 'shape') fitShapeText(element.querySelector('.node-text'),node);if(node.type==='image'){const image=element.querySelector('img');if(image)layoutCroppedImage(image,node);} }
    }
    renderSelection();
  }
  function renderSelection() {
    world.querySelectorAll('.selection-outline').forEach(el => el.remove());
    for (const el of nodesElement.children) el.classList.toggle('selected', selection.has(el.dataset.id));
    const box = $('selection-box'), b = bounds(); box.hidden = !b || !!editing;
    if (!b || editing) return;
    Object.assign(box.style, {left:`${b.x*UNIT-4}px`,top:`${b.y*UNIT-4}px`,width:`${b.width*UNIT+8}px`,height:`${b.height*UNIT+8}px`,borderWidth:`${1/camera.zoom}px`});
    box.replaceChildren();
    // The whole selected border is a resize target, rather than only a tiny
    // midpoint handle. Image selections retain proportional corner handles.
    if (!selected().every(n=>n.type==='image')) for (const edge of ['n','e','s','w']) {
      const target=document.createElement('div');target.className='resize-edge';target.dataset.corner=edge;
      const vertical=edge==='e'||edge==='w',thickness=8/camera.zoom;
      Object.assign(target.style,{position:'absolute',pointerEvents:'auto',zIndex:'1',
        cursor:vertical?'ew-resize':'ns-resize',width:vertical?`${thickness}px`:'100%',
        height:vertical?'100%':`${thickness}px`,left:edge==='e'?'100%':'0',
        top:edge==='s'?'100%':'0',transform:vertical?'translateX(-50%)':'translateY(-50%)'});
      box.append(target);
    }
    for (const corner of (selected().every(n=>n.type==='image')?['nw','ne','sw','se']:['nw','n','ne','e','se','s','sw','w'])) {
      const handle = document.createElement('div'); handle.className='resize-handle'; handle.dataset.corner=corner;
      handle.style.left=corner.includes('w')?'0':corner.includes('e')?'100%':'50%';handle.style.top=corner.includes('n')?'0':corner.includes('s')?'100%':'50%';handle.style.cursor=corner==='n'||corner==='s'?'ns-resize':corner==='e'||corner==='w'?'ew-resize':corner==='nw'||corner==='se'?'nwse-resize':'nesw-resize';
      handle.style.zIndex='2';
      handle.style.width=handle.style.height=`${8/camera.zoom}px`; handle.style.borderWidth=`${1/camera.zoom}px`;
      box.append(handle);
    }
    if (selection.size > 1) for (const n of selected()) {
      const outline=document.createElement('div'); outline.className='selection-outline';
      Object.assign(outline.style,{left:`${n.x*UNIT-2}px`,top:`${n.y*UNIT-2}px`,width:`${n.width*UNIT+4}px`,height:`${n.height*UNIT+4}px`,borderWidth:`${.6/camera.zoom}px`}); world.append(outline);
    }
  }
  function updateToolbar() { document.dispatchEvent(new CustomEvent('chalkboard:state')); }
  function setTool(kind) {
    if(placement&&!placement.finished)endPlacement();
    finishEdit();activeTool=['text','rectangle','ellipse','diamond'].includes(kind)?kind:null;
    setSelection([]);canvas.style.cursor=activeTool?'crosshair':'';hideMenu();updateToolbar();
  }
  function placementText(current) {
    return current.target.innerText.replace(/\r/g,'').replace(/\n$/,'');
  }
  function endPlacement(cancel=false) {
    if(!placement)return;
    placement.cancelled=cancel;placement.finished=true;
    placement.target.contentEditable='false';placement.element.classList.remove('editing');
    window.getSelection()?.removeAllRanges();canvas.focus({preventScroll:true});
    if(cancel)placement.element.remove();
    updateToolbar();
  }
  function beginPlacement(point) {
    const node={type:'text',x:point.x,y:point.y,width:1,height:1.4,font_size:24,text:''};
    const element=createNode(node);element.removeAttribute('data-id');element.classList.add('editing','pending-placement');
    world.append(element);
    const target=element.querySelector('.node-text-value');target.contentEditable='true';target.spellcheck=false;
    const current={element,target,point,finished:false,cancelled:false};placement=current;
    target.addEventListener('input',()=>{
      const size=measureText(placementText(current),node);element.style.width=`${size.width*UNIT}px`;element.style.height=`${size.height*UNIT}px`;
    });
    target.addEventListener('paste',event=>{event.preventDefault();document.execCommand('insertText',false,event.clipboardData.getData('text/plain'));});
    target.focus();updateToolbar();return current;
  }
  function add(kind,point,dimensions) {
    const node=kind==='text'?{type:'text',text:'',x:point.x,y:point.y,width:1,height:1.4,font_size:24}:{type:'shape',shape:kind,text:'',x:point.x,y:point.y,width:dimensions?.width || 8,height:dimensions?.height || 5,font_size:24};
    activeTool=null;canvas.style.cursor='';
    const previousIDs=new Set(board.nodes.map(n=>n.id)),current=kind==='text'?beginPlacement(point):null;
    command({op:'add',node},{selectAdded:true,previousIDs}).then(next=>{
      if(!current)return;
      const added=next?.nodes[next.nodes.length-1];
      const text=placementText(current);current.element.remove();
      if(placement===current)placement=null;
      if(!added){updateToolbar();return;}
      if(current.cancelled){command({op:'remove',ids:[added.id]});return;}
      // A new editable target exists immediately while the source command is in
      // flight. Transfer its native text/IME/paste input exactly once on ack.
      if(!nodeById(added.id))board.nodes.push(added);
      if(current.finished){
        const changes={text,...measureText(text,added)};Object.assign(nodeById(added.id),changes);render();
        if(text)command({op:'update',id:added.id,changes});
        return;
      }
      render();startEdit(added.id);
      if(editing?.id===added.id){
        editing.target.textContent=text;const size=measureText(text,added),element=editing.target.closest('.node');
        element.style.width=`${size.width*UNIT}px`;element.style.height=`${size.height*UNIT}px`;
        const range=document.createRange();range.selectNodeContents(editing.target);range.collapse(false);
        const cursor=getSelection();cursor.removeAllRanges();cursor.addRange(range);
      }
    });updateToolbar();
  }
  function startEdit(id) {
    const node=nodeById(id);
    if (!node || node.collapsed || !['text','shape'].includes(node.type)) return;
    finishEdit(); setSelection([id]);
    const element=[...nodesElement.children].find(el=>el.dataset.id===id);
    const target=element.querySelector('.node-text-value');
    editing={id,original:node.text || '',target}; element.classList.add('editing'); target.contentEditable='true'; target.spellcheck=false;
    target.addEventListener('input',()=>{ if(node.type==='text') { const size=measureText(target.innerText,node); element.style.width=`${size.width*UNIT}px`; element.style.height=`${size.height*UNIT}px`; }else fitShapeText(element.querySelector('.node-text'),node); });
    target.addEventListener('blur',()=>setTimeout(()=>{if(editing?.target===target) finishEdit();},0),{once:true});
    target.addEventListener('paste', event => { event.preventDefault(); document.execCommand('insertText', false, event.clipboardData.getData('text/plain')); });
    target.focus(); const range=document.createRange();range.selectNodeContents(target);const selectedText=getSelection();selectedText.removeAllRanges();selectedText.addRange(range);
    renderSelection();updateToolbar();
  }
  function measureText(text,node) {
    const measure=document.createElement('span'); Object.assign(measure.style,{position:'absolute',visibility:'hidden',whiteSpace:'pre',fontFamily:fontStack(node.font_family),fontSize:`${node.font_size||24}px`,lineHeight:'1.28'});
    measure.textContent=text || ' ';document.body.append(measure);const rect=measure.getBoundingClientRect();measure.remove();
    return {width:Math.max(.4,(rect.width+3)/UNIT),height:Math.max(1,rect.height/UNIT)};
  }
  function finishEdit() {
    if (!editing) return;
    const {id,original,target}=editing, node=nodeById(id), text=target.innerText.replace(/\r/g,'').replace(/\n$/,'');
    editing=null;target.contentEditable='false';window.getSelection()?.removeAllRanges();
    if (!node) return;
    const changes={text};if(node.type==='text'&&text!==original)Object.assign(changes,measureText(text,node));
    Object.assign(node,changes);render();
    if(text!==original)command({op:'update',id,changes});
  }
  function updateSelected(changes) {
    finishEdit();
    const textFields=new Set(['font_family','font_size','font_color','border_color','color','fill','stroke_width','horizontal_align','vertical_align']);
    const commands=selected().map(node=>{
      const next=Object.fromEntries(Object.entries(changes).filter(([key])=>['text','shape'].includes(node.type)?textFields.has(key):node.type==='image'&&key==='crop'));
      if(!Object.keys(next).length)return null;
      if(node.type==='text'&&('font_size' in next||'font_family' in next))Object.assign(next,measureText(node.text || '',{...node,...next}));
      Object.assign(node,next);return {op:'update',id:node.id,changes:next};
    }).filter(Boolean);
    if(commands.length){render();return command({op:'batch',commands});}return Promise.resolve(null);
  }
  // Pointer interactions use the same transforms sent to the CLI/server command path.
  canvas.addEventListener('pointerdown', event => {
    if(event.button===2)return;
    hideMenu();
    if(placement&&!placement.finished){if(placement.element.contains(event.target))return;endPlacement();}
    if(event.target.closest('.file-preview')){finishEdit();window.getSelection()?.removeAllRanges();const file=event.target.closest('.node');if(file&&!selection.has(file.dataset.id))setSelection([file.dataset.id]);return;}
    const nodeElement=event.target.closest('.node'), node=nodeElement&&nodeById(nodeElement.dataset.id);
    if(editing&&node?.id===editing.id)return;
    finishEdit();
    event.preventDefault();window.getSelection()?.removeAllRanges();canvas.focus({preventScroll:true});
    const point=worldPoint(event), handle=event.target.closest('.resize-handle,.resize-edge');
    if(activeTool&&event.button===0){if(activeTool==='text'){add('text',point);return;}gesture={type:'create',tool:activeTool,start:point,screen:{x:event.clientX,y:event.clientY},moved:false};}
    else if(handle){event.preventDefault();gesture={type:'resize',corner:handle.dataset.corner,start:point,bounds:bounds(),nodes:selected().map(n=>({...n})),moved:false};}
    else if(event.button===1||spaceHeld){event.preventDefault();gesture={type:'pan',start:{x:event.clientX,y:event.clientY},camera:{...camera},moved:false};canvas.classList.add('panning');}
    else if(event.button===0&&node){
      if(event.shiftKey){const next=new Set(selection);if(next.has(node.id)){for(const id of expandGroups([node.id]))next.delete(id);}else next.add(node.id);setSelection(next);}
      else if(!selection.has(node.id))setSelection([node.id]);
      gesture={type:'move',start:point,nodes:selected().map(n=>({...n})),moved:false};
    }else if(event.button===0){
      if(!event.shiftKey)setSelection([]);
      gesture={type:'marquee',start:point,screen:{x:event.clientX,y:event.clientY},initial:new Set(selection),moved:false};
    }
    if(gesture){(nodeElement && nodeElement.isConnected && !handle ? nodeElement : canvas).setPointerCapture(event.pointerId);if(event.target===canvas)canvas.focus();}
  });
  canvas.addEventListener('pointermove',event=>{
    if(!gesture)return;
    const point=worldPoint(event),g=gesture;
    if(g.type==='pan'){camera.x=g.camera.x+event.clientX-g.start.x;camera.y=g.camera.y+event.clientY-g.start.y;view();return;}
    const dx=point.x-g.start.x,dy=point.y-g.start.y;
    if(Math.hypot(dx,dy)*UNIT*camera.zoom>3)g.moved=true;
    if(!g.moved)return;
    if(g.type==='move'){for(const old of g.nodes){const node=nodeById(old.id);node.x=old.x+dx;node.y=old.y+dy;}renderGeometry();}
    else if(g.type==='resize'){
      const b=g.bounds,west=g.corner.includes('w'),east=g.corner.includes('e'),north=g.corner.includes('n'),south=g.corner.includes('s');
      const anchor={x:west?b.x+b.width:b.x,y:north?b.y+b.height:b.y};
      let sx=west?Math.max(.02,(b.width-dx)/b.width):east?Math.max(.02,(b.width+dx)/b.width):1;
      let sy=north?Math.max(.02,(b.height-dy)/b.height):south?Math.max(.02,(b.height+dy)/b.height):1;
      if(g.nodes.every(n=>n.type==='image')){const scale=Math.max(.02,((west?-b.width:b.width)*(west?-b.width+dx:b.width+dx)+(north?-b.height:b.height)*(north?-b.height+dy:b.height+dy))/(b.width*b.width+b.height*b.height));sx=sy=scale;}
      for(const old of g.nodes){
        const node=nodeById(old.id);node.x=anchor.x+(old.x-anchor.x)*sx;node.y=anchor.y+(old.y-anchor.y)*sy;
        if(old.type==='image'){const ratio=Math.min(sx,sy);node.width=old.width*ratio;node.height=old.height*ratio;
          if(west)node.x+=old.width*sx-node.width;if(north)node.y+=old.height*sy-node.height;
        }else{node.width=Math.max(.05,old.width*sx);node.height=Math.max(.05,old.height*sy);if(!old.lock_scale)node.font_size=Math.max(1,Math.min(10000,(old.font_size||24)*Math.min(sx,sy)));}
      }
      renderGeometry();
    }else if(g.type==='marquee'||g.type==='create'){
      const left=Math.min(g.screen.x,event.clientX),top=Math.min(g.screen.y,event.clientY);
      Object.assign($('marquee').style,{left:`${left}px`,top:`${top}px`,width:`${Math.abs(event.clientX-g.screen.x)}px`,height:`${Math.abs(event.clientY-g.screen.y)}px`});$('marquee').hidden=false;
      const x=Math.min(g.start.x,point.x),y=Math.min(g.start.y,point.y),right=Math.max(g.start.x,point.x),bottom=Math.max(g.start.y,point.y);
      if(g.type==='marquee')setSelection(new Set([...g.initial,...board.nodes.filter(n=>n.x>=x&&n.y>=y&&n.x+n.width<=right&&n.y+n.height<=bottom).map(n=>n.id)]));
    }
  });
  function endGesture(event,cancel=false){
    if(!gesture)return;const g=gesture;gesture=null;canvas.classList.remove('panning');$('marquee').hidden=true;
    if(cancel&&g.type==='create'){setTool(null);return;}
    if(!cancel&&g.type==='create'){const end=worldPoint(event);add(g.tool,g.moved?{x:Math.min(g.start.x,end.x),y:Math.min(g.start.y,end.y)}:g.start,g.moved?{width:Math.max(.2,Math.abs(end.x-g.start.x)),height:Math.max(.2,Math.abs(end.y-g.start.y))}:null);return;}
    if(cancel&&g.nodes){for(const old of g.nodes)Object.assign(nodeById(old.id),old);renderGeometry();return;}
    if(g.moved&&['move','resize'].includes(g.type))command({op:'transform',nodes:g.nodes.map(old=>{const n=nodeById(old.id);const value={id:n.id,x:n.x,y:n.y,width:n.width,height:n.height};if(n.font_size!==old.font_size)value.font_size=n.font_size;return value;})});
    renderSelection();
  }
  canvas.addEventListener('selectstart',event=>{
    if(!(editing||placement&&!placement.finished) || !event.target.closest('[contenteditable="true"]'))event.preventDefault();
  });
  canvas.addEventListener('dragstart',event=>{
    if(!(editing||placement&&!placement.finished) || !event.target.closest('[contenteditable="true"]'))event.preventDefault();
  });
  canvas.addEventListener('pointerup',endGesture);canvas.addEventListener('pointercancel',event=>endGesture(event,true));
  canvas.addEventListener('dblclick',event=>{const el=event.target.closest('.node');if(!el)return;const n=nodeById(el.dataset.id);if(!n)return;if(n.type==='folder')document.dispatchEvent(new CustomEvent('chalkboard:open-files',{detail:{path:n.source.path,folderContents:true}}));else startEdit(n.id);});
  canvas.addEventListener('wheel',event=>{
    if(editing||event.target.closest('.file-preview'))return;event.preventDefault();
    if(event.ctrlKey||event.metaKey){zoomAt(Math.exp(-event.deltaY*.008),event.clientX,event.clientY);renderSelection();}
    else{camera.x-=event.deltaX;camera.y-=event.deltaY;view();}
  },{passive:false});
  function hideMenu(){$('menu').hidden=true;}
  function menuAction(label,action,{danger=false,disabled=false}={}){const button=document.createElement('button');button.textContent=label;button.disabled=disabled;button.setAttribute('role','menuitem');if(danger)button.classList.add('danger');button.onclick=()=>{hideMenu();action();};$('menu').append(button);}
  function countLabel(action,items){return `${action} ${items.length===selection.size?'all':`${items.length} of ${selection.size}`} ${selection.size===1?'node':'nodes'}`;}
  function openMenu(x,y){
    finishEdit();if(!selection.size)return;
    const menu=$('menu');menu.replaceChildren();
    const items=selected(),collapse=items.filter(n=>n.source&&!n.collapsed),expand=items.filter(canExpand),scalable=items.filter(n=>n.type!=='image');
    if(collapse.length)menuAction(countLabel('Collapse',collapse),()=>command({op:'collapse',ids:collapse.map(n=>n.id)}));
    if(expand.length)menuAction(countLabel('Expand',expand),()=>command({op:'expand',ids:expand.map(n=>n.id)}));
    if(scalable.length){const lock=!scalable.every(n=>n.lock_scale);menuAction(`${lock?'Lock':'Unlock'} scale on ${scalable.length===selection.size?'all nodes':`${scalable.length} of ${selection.size} nodes`}`,()=>command({op:'batch',commands:scalable.map(n=>({op:'update',id:n.id,changes:{lock_scale:lock}}))}));}
    if(items.length>1)menuAction('Group nodes',()=>command({op:'group',ids:items.map(n=>n.id)}));
    if(items.some(n=>n.group_id))menuAction('Ungroup nodes',()=>command({op:'ungroup',ids:items.map(n=>n.id)}));
    if(items.length===1&&items[0].type==='folder')menuAction('View folder contents',()=>document.dispatchEvent(new CustomEvent('chalkboard:open-files',{detail:{path:items[0].source.path,folderContents:true}})));
    for(const [label,direction] of [['Bring forward','up'],['Send backward','down'],['Bring to front','front'],['Send to back','back']])menuAction(label,()=>command({op:'reorder',ids:items.map(n=>n.id),direction}));
    const line=document.createElement('hr');menu.append(line);
    menuAction(`Remove ${items.length===1?'node':`${items.length} nodes`}`,()=>command({op:'remove',ids:items.map(n=>n.id)}),{danger:true});
    menu.hidden=false;const rect=menu.getBoundingClientRect();menu.style.left=`${Math.max(8,Math.min(x,innerWidth-rect.width-8))}px`;menu.style.top=`${Math.max(8,Math.min(y,innerHeight-rect.height-8))}px`;
  }
  canvas.addEventListener('contextmenu',event=>{event.preventDefault();const el=event.target.closest('.node');if(el&&!selection.has(el.dataset.id))setSelection([el.dataset.id]);if(!el&&!selection.size)return;openMenu(event.clientX,event.clientY);});
  document.addEventListener('pointerdown',event=>{if(!$('menu').contains(event.target)&&event.target!==$('more'))hideMenu();});
  function addPaths(paths,point){
    if(!paths.length)return;
    const center=point||worldPoint({clientX:innerWidth/2,clientY:innerHeight/2});const previousIDs=new Set(board.nodes.map(n=>n.id));
    const commands=paths.map((path,i)=>({op:'add',node:{file:path,x:center.x+(i%3)*2,y:center.y+Math.floor(i/3)*2}}));
    command({op:'batch',commands},{selectAdded:true,previousIDs});
  }
  canvas.addEventListener('dragover',event=>{event.preventDefault();event.dataTransfer.dropEffect='link';});
  canvas.addEventListener('drop',event=>{
    event.preventDefault();const raw=event.dataTransfer.getData('text/uri-list')||event.dataTransfer.getData('text/plain');
    if(!raw||event.dataTransfer.files.length){toast('Use the folder button to choose files on the machine running Chalkboard.');return;}
    const paths=raw.split(/\r?\n/).filter(line=>line.trim()&&!line.startsWith('#')).map(line=>{if(line.startsWith('file://')){try{return decodeURIComponent(new URL(line).pathname);}catch(_){return '';}}return line.trim();}).filter(Boolean);
    addPaths(paths,worldPoint(event));
  });
  document.addEventListener('keydown',event=>{
    const target=event.target,formTarget=target.matches('input,textarea,select')||target.isContentEditable;
    if(event.isComposing)return;
    if(placement&&!placement.finished){
      if(event.key==='Escape'){event.preventDefault();endPlacement(true);return;}
      if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();endPlacement();return;}
      if(placement.element.contains(target))return;
    }
    if(editing){if(event.key==='Escape'||(event.key==='Enter'&&!event.shiftKey&&nodeById(editing.id)?.type==='text')){event.preventDefault();finishEdit();canvas.focus();}return;}
    if(formTarget||document.querySelector('dialog[open]'))return;
    if(event.key==='Escape'){hideMenu();setTool(null);if(gesture)endGesture(event,true);else setSelection([]);return;}
    if(event.code==='Space'){event.preventDefault();spaceHeld=true;canvas.style.cursor='grab';return;}
    if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==='z'){event.preventDefault();command({op:event.shiftKey?'redo':'undo'});return;}
    if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==='a'){event.preventDefault();setSelection(board.nodes.map(n=>n.id));return;}
    if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==='g'&&selection.size){event.preventDefault();command({op:event.shiftKey?'ungroup':'group',ids:[...selection]});return;}
    if((event.key==='Backspace'||event.key==='Delete')&&selection.size){event.preventDefault();command({op:'remove',ids:[...selection]});return;}
    if(event.metaKey||event.ctrlKey||event.altKey)return;
    const key=event.key.toLowerCase();if(key==='t')setTool('text');else if(key==='r')setTool('rectangle');else if(key==='o')setTool('ellipse');else if(key==='d')setTool('diamond');else if(key==='f'){fit();renderSelection();}
    else if(event.key.startsWith('Arrow')&&selection.size){event.preventDefault();const delta=event.shiftKey?1:.1;const dx=event.key==='ArrowLeft'?-delta:event.key==='ArrowRight'?delta:0,dy=event.key==='ArrowUp'?-delta:event.key==='ArrowDown'?delta:0;const nodes=selected().map(n=>({id:n.id,x:n.x+dx,y:n.y+dy,width:n.width,height:n.height}));for(const n of nodes)Object.assign(nodeById(n.id),n);renderGeometry();command({op:'transform',nodes});}
  });
  document.addEventListener('keyup',event=>{if(event.code==='Space'){spaceHeld=false;canvas.style.cursor=activeTool?'crosshair':'';}});
  window.addEventListener('blur',()=>{spaceHeld=false;canvas.style.cursor=activeTool?'crosshair':'';});
  window.addEventListener('resize',()=>{view();renderSelection();});
  window.addEventListener('beforeunload',event=>{if(pending||editing){event.preventDefault();event.returnValue='';}});
  setInterval(async()=>{
    if(pending||gesture||editing||polling||document.querySelector('dialog[open]'))return;
    polling=true;
    try{
      const next=await api('/api/board');
      if(!pending&&!gesture&&!editing){
        const sourceChanged=JSON.stringify(next.nodes.map(n=>n.source))!==JSON.stringify(board.nodes.map(n=>n.source));
        if(next.revision!==revision||sourceChanged)adopt(next);saveState('Saved');
      }
    }catch(_){saveState('Disconnected',true);}finally{polling=false;}
  },2000);
  window.Chalkboard={getState:()=>({board,selection:[...selection],editing:editing?.id || (placement&&!placement.finished?'pending':undefined),activeTool,pending}),selected,setTool,updateSelected,command,finishEdit,api,apiURL,toast,addPaths,setSelection,openMenu,zoomAt,fit};
  view();loadBoard();
})();
