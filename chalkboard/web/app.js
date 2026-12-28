'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const UNIT = 24;
  const boardName = new URLSearchParams(location.search).get('board') || 'default';
  const canvas = $('canvas'), world = $('world'), nodesElement = $('nodes');
  let board = {nodes: [], revision: 0}, revision = 0, selection = new Set();
  let camera = {x: innerWidth / 2, y: innerHeight / 2, zoom: 1};
  let gesture = null, editing = null, pending = 0, queue = Promise.resolve(), polling = false;
  let spaceHeld = false, picker = null, previewCache = new Map(), toastTimer, mutationEpoch = 0;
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
    camera.x = sx - (sx - camera.x) * k; camera.y = sy - (sy - camera.y) * k; camera.zoom = zoom; view();
  }
  function fit() {
    const b = bounds(board.nodes);
    if (!b) { camera = {x: innerWidth / 2, y: innerHeight / 2, zoom: 1}; view(); return; }
    const zoom = Math.min(1.5, Math.max(.12, Math.min((innerWidth - 180) / (b.width * UNIT), (innerHeight - 210) / (b.height * UNIT))));
    camera = {x: innerWidth / 2 - (b.x + b.width / 2) * UNIT * zoom, y: (innerHeight + 40) / 2 - (b.y + b.height / 2) * UNIT * zoom, zoom}; view();
  }
  function icon(node) { return node.type === 'folder' ? '▱' : node.type === 'image' ? '▧' : /\.xlsx?$/i.test(node.source?.name || '') ? '▦' : /\.docx?$/i.test(node.source?.name || '') ? '▤' : '▥'; }
  function sourceMissing(node) { return node.source && node.source.exists === false; }
  function isPreview(node) { return node.source?.kind === 'text' || textExtensions.test(node.source?.name || ''); }
  function canExpand(node) { return !!node.collapsed && (node.expandable === true || node.type === 'image' || (node.type === 'file' && isPreview(node))); }
  function styleNode(element, node) {
    element.style.left = `${node.x * UNIT}px`; element.style.top = `${node.y * UNIT}px`;
    element.style.width = `${node.width * UNIT}px`; element.style.height = `${node.height * UNIT}px`;
    element.style.fontFamily = fontStack(node.font_family);
    element.style.fontSize = `${node.font_size || 24}px`; element.style.color = node.color || colors[0];
  }
  function shapeBackground(node) {
    const svg = document.createElementNS(svgNS, 'svg'); svg.setAttribute('class', 'shape-background'); svg.setAttribute('viewBox', '0 0 100 100'); svg.setAttribute('preserveAspectRatio', 'none');
    let shape;
    if (node.shape === 'ellipse') { shape = document.createElementNS(svgNS, 'ellipse'); for (const [k,v] of Object.entries({cx:50,cy:50,rx:49,ry:49})) shape.setAttribute(k,v); }
    else if (node.shape === 'diamond') { shape = document.createElementNS(svgNS, 'polygon'); shape.setAttribute('points', '50,1 99,50 50,99 1,50'); }
    else { shape = document.createElementNS(svgNS, 'rect'); for (const [k,v] of Object.entries({x:1,y:1,width:98,height:98,rx:1})) shape.setAttribute(k,v); }
    shape.setAttribute('fill', node.fill || '#ffffff'); shape.setAttribute('stroke', node.color || colors[0]); shape.setAttribute('stroke-width', node.stroke_width ?? 1.5); shape.setAttribute('vector-effect','non-scaling-stroke'); svg.append(shape); return svg;
  }
  function fitShapeText(element, node) {
    if (!element || editing?.id === node.id) return;
    const desired = node.font_size || 24; element.style.fontSize = `${desired}px`;
    // The text box keeps its user-selected target size; only effective rendering shrinks.
    let size = desired;
    while (size > 8 && (element.scrollHeight > element.clientHeight + 1 || element.scrollWidth > element.clientWidth + 1)) { size--; element.style.fontSize = `${size}px`; }
  }
  function createNode(node) {
    const element = document.createElement('div'); element.className = `node ${node.type}${node.collapsed ? ' collapsed' : ''}${node.shape ? ' ' + node.shape : ''}${sourceMissing(node) ? ' missing' : ''}`; element.dataset.id = node.id;
    element.setAttribute('role', 'group'); element.setAttribute('aria-label', node.source?.name || `${node.type} node`);
    styleNode(element, node);
    const content = document.createElement('div'); content.className = 'node-content'; element.append(content);
    if (sourceMissing(node)) { content.textContent = `${node.source.name} can’t be found.`; }
    else if (node.collapsed || node.type === 'folder') {
      const header = document.createElement('div'); header.className = 'file-header';
      const glyph = document.createElement('span'); glyph.className='file-icon'; glyph.textContent=icon(node);
      const label=document.createElement('span'); label.textContent=node.source?.name || 'File'; header.append(glyph,label); content.append(header);
    } else if (node.type === 'text') content.textContent = node.text || '';
    else if (node.type === 'shape') {
      content.append(shapeBackground(node)); const text = document.createElement('div'); text.className = 'node-text'; text.textContent = node.text || ''; content.append(text);
      requestAnimationFrame(() => fitShapeText(text, node));
    } else if (node.type === 'image') {
      const image = document.createElement('img'); image.alt = node.source?.name || ''; image.draggable = false;
      image.src = apiURL('/api/source', {id: node.id, revision: node.source?.version || revision});
      if (node.crop) { const crop = node.crop; image.style.clipPath = `inset(${crop.y * 100}% ${(1 - crop.x - crop.width) * 100}% ${(1 - crop.y - crop.height) * 100}% ${crop.x * 100}%)`; }
      content.append(image);
      image.onerror = () => { if (image.isConnected) { content.textContent = 'Image unavailable'; content.classList.add('node-placeholder'); } };
    } else {
      const header = document.createElement('div'); header.className = 'file-header';
      const glyph = document.createElement('span'); glyph.className='file-icon'; glyph.textContent=icon(node);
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
      if (element) { styleNode(element,node); if (node.type === 'shape') fitShapeText(element.querySelector('.node-text'),node); }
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
    for (const corner of ['nw','ne','sw','se']) {
      const handle = document.createElement('div'); handle.className='resize-handle'; handle.dataset.corner=corner;
      handle.style.left=corner.endsWith('w') ? '0' : '100%'; handle.style.top=corner.startsWith('n') ? '0' : '100%';
      handle.style.width=handle.style.height=`${8/camera.zoom}px`; handle.style.borderWidth=`${1/camera.zoom}px`;
      box.append(handle);
    }
    if (selection.size > 1) for (const n of selected()) {
      const outline=document.createElement('div'); outline.className='selection-outline';
      Object.assign(outline.style,{left:`${n.x*UNIT-2}px`,top:`${n.y*UNIT-2}px`,width:`${n.width*UNIT+4}px`,height:`${n.height*UNIT+4}px`,borderWidth:`${.6/camera.zoom}px`}); world.append(outline);
    }
  }
  function updateToolbar() {
    const items = selected(), textItems=items.filter(n => n.type==='text' || n.type==='shape');
    $('undo').disabled=!board.can_undo || !!pending; $('redo').disabled=!board.can_redo || !!pending;
    $('history').hidden=!!editing;
    $('context-divider').hidden=!items.length; $('more').hidden=!items.length;
    $('collapse').hidden=!items.some(n => n.source && !n.collapsed);
    $('text-controls').hidden=!textItems.length;
    if (textItems.length) {
      if (document.activeElement !== $('font-size')) $('font-size').value=textItems[0].font_size || 24;
      $('font-family').value=textItems[0].font_family || 'Helvetica';
      for (const button of $('palette').children) button.classList.toggle('active',button.dataset.color===(textItems[0].color || colors[0]));
    }
  }
  function add(kind, point) {
    finishEdit();
    const center = point || worldPoint({clientX:innerWidth/2,clientY:innerHeight/2});
    const node = kind==='text' ? {type:'text',text:'Text',x:center.x,y:center.y,width:3,height:1.4,font_size:24} : {type:'shape',shape:kind,text:'',x:center.x-4,y:center.y-2.5,width:8,height:5,font_size:24};
    command({op:'add',node},{selectAdded:true,previousIDs:new Set(board.nodes.map(n=>n.id)),edit:kind==='text'});
  }
  function startEdit(id) {
    const node=nodeById(id);
    if (!node || node.collapsed || !['text','shape'].includes(node.type)) return;
    finishEdit(); setSelection([id]);
    const element=[...nodesElement.children].find(el=>el.dataset.id===id);
    const target=node.type==='shape'?element.querySelector('.node-text'):element.querySelector('.node-content');
    editing={id,original:node.text || '',target}; element.classList.add('editing'); target.contentEditable='true'; target.spellcheck=false;
    if (node.type==='shape') target.style.fontSize=`${node.font_size || 24}px`;
    target.addEventListener('input',()=>{ if(node.type==='text') { const size=measureText(target.innerText,node); element.style.width=`${size.width*UNIT}px`; element.style.height=`${size.height*UNIT}px`; } });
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
    editing=null;target.contentEditable='false';
    if (!node) return;
    const changes={text};if(node.type==='text')Object.assign(changes,measureText(text,node));
    Object.assign(node,changes);render();
    if(text!==original)command({op:'update',id,changes});
  }
  function textStyle(changes) {
    finishEdit();
    const changeset=selected().filter(n=>['text','shape'].includes(n.type)).map(n=>{
      const next={...changes}; if(n.type==='text')Object.assign(next,measureText(n.text || '',{...n,...changes})); Object.assign(n,next);return {op:'update',id:n.id,changes:next};
    });
    if(changeset.length){render();command({op:'batch',commands:changeset});}
  }
  // Pointer interactions use the same transforms sent to the CLI/server command path.
  canvas.addEventListener('pointerdown', event => {
    if(event.button===2)return;
    hideMenu();
    const nodeElement=event.target.closest('.node'), node=nodeElement&&nodeById(nodeElement.dataset.id);
    if(editing&&node?.id===editing.id)return;
    finishEdit();
    const point=worldPoint(event), handle=event.target.closest('.resize-handle');
    if(handle){event.preventDefault();gesture={type:'resize',corner:handle.dataset.corner,start:point,bounds:bounds(),nodes:selected().map(n=>({...n})),moved:false};}
    else if(event.button===1||spaceHeld){event.preventDefault();gesture={type:'pan',start:{x:event.clientX,y:event.clientY},camera:{...camera},moved:false};canvas.classList.add('panning');}
    else if(event.button===0&&node){
      if(event.shiftKey){const next=new Set(selection);if(next.has(node.id)){for(const id of expandGroups([node.id]))next.delete(id);}else next.add(node.id);setSelection(next);}
      else if(!selection.has(node.id))setSelection([node.id]);
      gesture={type:'move',start:point,nodes:selected().map(n=>({...n})),moved:false};
    }else if(event.button===0){
      if(!event.shiftKey)setSelection([]);
      gesture={type:'marquee',start:point,screen:{x:event.clientX,y:event.clientY},initial:new Set(selection),moved:false};
    }
    if(gesture){(nodeElement && !handle ? nodeElement : canvas).setPointerCapture(event.pointerId);if(event.target===canvas)canvas.focus();}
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
      const b=g.bounds,west=g.corner.endsWith('w'),north=g.corner.startsWith('n');
      const anchor={x:west?b.x+b.width:b.x,y:north?b.y+b.height:b.y};
      const initial={x:west?-b.width:b.width,y:north?-b.height:b.height};
      const ratio=Math.max(.02,((initial.x+dx)*initial.x+(initial.y+dy)*initial.y)/(initial.x*initial.x+initial.y*initial.y));
      for(const old of g.nodes){const node=nodeById(old.id);node.x=anchor.x+(old.x-anchor.x)*ratio;node.y=anchor.y+(old.y-anchor.y)*ratio;node.width=Math.max(.05,old.width*ratio);node.height=Math.max(.05,old.height*ratio);if(!old.lock_scale&&old.type!=='image')node.font_size=Math.max(8,Math.min(200,(old.font_size||24)*ratio));}
      renderGeometry();
    }else if(g.type==='marquee'){
      const left=Math.min(g.screen.x,event.clientX),top=Math.min(g.screen.y,event.clientY);
      Object.assign($('marquee').style,{left:`${left}px`,top:`${top}px`,width:`${Math.abs(event.clientX-g.screen.x)}px`,height:`${Math.abs(event.clientY-g.screen.y)}px`});$('marquee').hidden=false;
      const x=Math.min(g.start.x,point.x),y=Math.min(g.start.y,point.y),right=Math.max(g.start.x,point.x),bottom=Math.max(g.start.y,point.y);
      setSelection(new Set([...g.initial,...board.nodes.filter(n=>n.x>=x&&n.y>=y&&n.x+n.width<=right&&n.y+n.height<=bottom).map(n=>n.id)]));
    }
  });
  function endGesture(event,cancel=false){
    if(!gesture)return;const g=gesture;gesture=null;canvas.classList.remove('panning');$('marquee').hidden=true;
    if(cancel&&g.nodes){for(const old of g.nodes)Object.assign(nodeById(old.id),old);renderGeometry();return;}
    if(g.moved&&['move','resize'].includes(g.type))command({op:'transform',nodes:g.nodes.map(old=>{const n=nodeById(old.id);const value={id:n.id,x:n.x,y:n.y,width:n.width,height:n.height};if(n.font_size!==old.font_size)value.font_size=n.font_size;return value;})});
    renderSelection();
  }
  canvas.addEventListener('pointerup',endGesture);canvas.addEventListener('pointercancel',event=>endGesture(event,true));
  canvas.addEventListener('dblclick',event=>{const el=event.target.closest('.node');if(!el)return;const n=nodeById(el.dataset.id);if(n.type==='folder')openFiles(n.source.path,true);else startEdit(n.id);});
  canvas.addEventListener('wheel',event=>{
    if(editing)return;event.preventDefault();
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
    if(items.length===1&&items[0].type==='folder')menuAction('View folder contents',()=>openFiles(items[0].source.path,true));
    const line=document.createElement('hr');menu.append(line);
    menuAction(`Remove ${items.length===1?'node':`${items.length} nodes`}`,()=>command({op:'remove',ids:items.map(n=>n.id)}),{danger:true});
    menu.hidden=false;const rect=menu.getBoundingClientRect();menu.style.left=`${Math.max(8,Math.min(x,innerWidth-rect.width-8))}px`;menu.style.top=`${Math.max(8,Math.min(y,innerHeight-rect.height-8))}px`;
  }
  canvas.addEventListener('contextmenu',event=>{event.preventDefault();const el=event.target.closest('.node');if(el&&!selection.has(el.dataset.id))setSelection([el.dataset.id]);if(!el&&!selection.size)return;openMenu(event.clientX,event.clientY);});
  document.addEventListener('pointerdown',event=>{if(!$('menu').contains(event.target)&&event.target!==$('more'))hideMenu();});
  // The picker browses the server filesystem. It never uploads a browser file.
  async function browse(path){
    $('file-list').replaceChildren();const loading=document.createElement('div');loading.className='loading';loading.textContent='Loading…';$('file-list').append(loading);
    try{
      const response=await fetch(apiURL('/api/files',{path:path||''}),{credentials:'same-origin'});const data=await response.json();if(!response.ok)throw new Error(data.error?.message||'Cannot open this folder.');
      picker.path=data.path;picker.parent=data.parent;picker.entries=data.entries;picker.selected.clear();$('file-path').value=data.path;$('files-up').disabled=!data.parent||data.parent===data.path;renderFiles();
    }catch(error){$('file-list').replaceChildren();const message=document.createElement('div');message.className='empty-folder';message.textContent=error.message;$('file-list').append(message);}
  }
  function renderFiles(){
    $('file-list').replaceChildren();
    for(const entry of picker.entries){
      const row=document.createElement('div');row.className='file-row';row.tabIndex=0;row.setAttribute('role','option');row.setAttribute('aria-selected',picker.selected.has(entry.path));
      const glyph=document.createElement('span');glyph.className='file-row-icon';glyph.textContent=entry.directory?'▱':'▥';
      const name=document.createElement('span');name.className='file-row-name';name.textContent=entry.name;row.append(glyph,name);
      if(entry.directory){const arrow=document.createElement('button');arrow.className='file-row-arrow';arrow.textContent='›';arrow.title='Open folder';arrow.setAttribute('aria-label',`Open ${entry.name}`);arrow.onclick=e=>{e.stopPropagation();browse(entry.path);};row.append(arrow);}
      const toggle=()=>{if(picker.selected.has(entry.path))picker.selected.delete(entry.path);else picker.selected.add(entry.path);renderFiles();};
      row.onclick=toggle;row.ondblclick=()=>{if(entry.directory)browse(entry.path);};row.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();if(entry.directory)browse(entry.path);else toggle();}if(e.key===' '){e.preventDefault();toggle();}};
      $('file-list').append(row);
    }
    if(!picker.entries.length){const empty=document.createElement('div');empty.className='empty-folder';empty.textContent='This folder is empty.';$('file-list').append(empty);}
    $('picker-selected').textContent=picker.selected.size?`${picker.selected.size} selected`:'';$('add-files').disabled=!picker.selected.size;
  }
  async function openFiles(path='',folderContents=false){finishEdit();hideMenu();picker={path:'',parent:null,entries:[],selected:new Set()};$('picker-title').textContent=folderContents?'Folder contents':'Add from this machine';$('files-dialog').showModal();await browse(path);}
  function addPaths(paths,point){
    if(!paths.length)return;
    const center=point||worldPoint({clientX:innerWidth/2,clientY:innerHeight/2});const previousIDs=new Set(board.nodes.map(n=>n.id));
    const commands=paths.map((path,i)=>({op:'add',node:{file:path,x:center.x+(i%3)*2,y:center.y+Math.floor(i/3)*2}}));
    command({op:'batch',commands},{selectAdded:true,previousIDs});
  }
  $('file-tool').onclick=()=>openFiles();$('files-close').onclick=()=>$('files-dialog').close();
  $('files-up').onclick=()=>browse(picker.parent);
  $('path-form').onsubmit=e=>{e.preventDefault();browse($('file-path').value);};
  $('add-files').onclick=()=>{addPaths([...picker.selected]);$('files-dialog').close();};$('add-folder').onclick=()=>{addPaths([picker.path]);$('files-dialog').close();};
  canvas.addEventListener('dragover',event=>{event.preventDefault();event.dataTransfer.dropEffect='link';});
  canvas.addEventListener('drop',event=>{
    event.preventDefault();const raw=event.dataTransfer.getData('text/uri-list')||event.dataTransfer.getData('text/plain');
    if(!raw||event.dataTransfer.files.length){toast('Use the folder button to choose files on the machine running Chalkboard.');return;}
    const paths=raw.split(/\r?\n/).filter(line=>line.trim()&&!line.startsWith('#')).map(line=>{if(line.startsWith('file://')){try{return decodeURIComponent(new URL(line).pathname);}catch(_){return '';}}return line.trim();}).filter(Boolean);
    addPaths(paths,worldPoint(event));
  });
  document.querySelectorAll('[data-add]').forEach(button=>button.onclick=()=>add(button.dataset.add));
  $('undo').onclick=()=>{finishEdit();command({op:'undo'});};$('redo').onclick=()=>{finishEdit();command({op:'redo'});};
  $('collapse').onclick=()=>{finishEdit();command({op:'collapse',ids:selected().filter(n=>n.source&&!n.collapsed).map(n=>n.id)});};
  $('more').onclick=()=>{const rect=$('more').getBoundingClientRect();openMenu(rect.left,rect.bottom+8);};
  $('zoom-in').onclick=()=>{zoomAt(1.2);renderSelection();};$('zoom-out').onclick=()=>{zoomAt(1/1.2);renderSelection();};$('zoom-level').onclick=()=>{zoomAt(1/camera.zoom);renderSelection();};$('fit').onclick=()=>{fit();renderSelection();};
  $('dismiss-help').onclick=()=>{sessionStorage.setItem('chalkboard-hint-dismissed','1');$('help').hidden=true;};
  for(const color of colors){const button=document.createElement('button');button.dataset.color=color;button.title=color;button.setAttribute('aria-label',`Set color ${color}`);const dot=document.createElement('i');dot.style.background=color;button.append(dot);button.onclick=()=>textStyle({color});$('palette').append(button);}
  $('font-family').onchange=()=>textStyle({font_family:$('font-family').value});
  $('font-size').onchange=()=>{const value=Number($('font-size').value);if(Number.isFinite(value)&&value>=8&&value<=200)textStyle({font_size:value});else updateToolbar();};
  $('board-name').onclick=()=>{finishEdit();$('description-name').textContent=board.name;$('description').value=board.description||'';$('description-dialog').showModal();};
  $('save-description').onclick=()=>command({op:'describe',description:$('description').value});
  document.addEventListener('keydown',event=>{
    const target=event.target,formTarget=target.matches('input,textarea,select')||target.isContentEditable;
    if(editing){if(event.key==='Escape'||(event.key==='Enter'&&!event.shiftKey&&nodeById(editing.id)?.type==='text')){event.preventDefault();finishEdit();canvas.focus();}return;}
    if(formTarget||$('files-dialog').open||$('description-dialog').open)return;
    if(event.key==='Escape'){hideMenu();if(gesture)endGesture(event,true);else setSelection([]);return;}
    if(event.code==='Space'){event.preventDefault();spaceHeld=true;canvas.style.cursor='grab';return;}
    if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==='z'){event.preventDefault();command({op:event.shiftKey?'redo':'undo'});return;}
    if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==='a'){event.preventDefault();setSelection(board.nodes.map(n=>n.id));return;}
    if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==='g'&&selection.size){event.preventDefault();command({op:event.shiftKey?'ungroup':'group',ids:[...selection]});return;}
    if((event.key==='Backspace'||event.key==='Delete')&&selection.size){event.preventDefault();command({op:'remove',ids:[...selection]});return;}
    if(event.metaKey||event.ctrlKey||event.altKey)return;
    const key=event.key.toLowerCase();if(key==='t')add('text');else if(key==='r')add('rectangle');else if(key==='o')add('ellipse');else if(key==='d')add('diamond');else if(key==='f'){fit();renderSelection();}
    else if(event.key.startsWith('Arrow')&&selection.size){event.preventDefault();const delta=event.shiftKey?1:.1;const dx=event.key==='ArrowLeft'?-delta:event.key==='ArrowRight'?delta:0,dy=event.key==='ArrowUp'?-delta:event.key==='ArrowDown'?delta:0;const nodes=selected().map(n=>({id:n.id,x:n.x+dx,y:n.y+dy,width:n.width,height:n.height}));for(const n of nodes)Object.assign(nodeById(n.id),n);renderGeometry();command({op:'transform',nodes});}
  });
  document.addEventListener('keyup',event=>{if(event.code==='Space'){spaceHeld=false;canvas.style.cursor='';}});
  window.addEventListener('blur',()=>{spaceHeld=false;canvas.style.cursor='';});
  window.addEventListener('resize',()=>{view();renderSelection();});
  window.addEventListener('beforeunload',event=>{if(pending||editing){event.preventDefault();event.returnValue='';}});
  setInterval(async()=>{
    if(pending||gesture||editing||polling||$('files-dialog').open||$('description-dialog').open)return;
    polling=true;
    try{
      const next=await api('/api/board');
      if(!pending&&!gesture&&!editing){
        const sourceChanged=JSON.stringify(next.nodes.map(n=>n.source))!==JSON.stringify(board.nodes.map(n=>n.source));
        if(next.revision!==revision||sourceChanged)adopt(next);saveState('Saved');
      }
    }catch(_){saveState('Disconnected',true);}finally{polling=false;}
  },2000);
  view();loadBoard();
})();
