'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const UNIT = 24;
  const collapsedSize = {width:10,height:2};
  const numpySize = {width:18,height:12};
  const deckSize = {width:24,height:20};
  const boardName = new URLSearchParams(location.search).get('board') || 'default';
  const canvas = $('canvas'), world = $('world'), nodesElement = $('nodes');
  let board = {nodes: [], revision: 0}, revision = 0, selection = new Set();
  let camera = {x: innerWidth / 2, y: innerHeight / 2, zoom: 1};
  let gesture = null, editing = null, pending = 0, queue = Promise.resolve(), polling = false;
  let activeTool = null, arrowDraft = null, pickedArrow = null;
  let confirmedBoard = {nodes:[],revision:0}, journal = [], saveError = false, initialLoad;
  let spaceHeld = false, previewCache = new Map(), previewOffsets = new Map(), toastTimer, mutationEpoch = 0;
  const activeWorksheets = new Map();
  let nodeClipboard = null, pointer = null;
  const renderedSignatures = new WeakMap();
  const missingSince = new WeakMap();
  let awaitingSources = false;
  // A move can straddle polls. Keep the mounted preview through another
  // lookup, without claiming a missing source is available to an editor.
  function retainPreview(element, node) {
    if (!sourceMissing(node) && node.csv_version !== 'missing') {
      missingSince.delete(element);
      return false;
    }
    if (element.classList.contains('missing')) return false;
    if (!missingSince.has(element)) missingSince.set(element, performance.now());
    return performance.now() - missingSince.get(element) < 3000;
  }
  // Keep the chart and its active gestures mounted across appends and settings changes.
  function contentSignature(node) {
    if (isMetric(node) && !node.collapsed && !sourceMissing(node)) return JSON.stringify([node.type,node.source.path]);
    // Media URLs use node IDs. A path-only move needs no new download.
    const source = !node.collapsed && !sourceMissing(node) && ['image','video'].includes(node.type)
      ? {...node.source, path:undefined, name:undefined} : node.source;
    return JSON.stringify({...node,source,pdf_view:undefined,page:undefined,powerpoint_view:undefined,slide:undefined,x:undefined,y:undefined,width:undefined,height:undefined});
  }
  const svgNS = 'http://www.w3.org/2000/svg';
  const textExtensions = /\.(txt|md|py|js|ts|jsx|tsx|json|csv|log|yaml|yml|toml|ini|cfg|css|html|xml|sh|rs|go|c|cpp|h|sql|r)$/i;
  const apiURL = (path, params = {}) => {
    const url = new URL(path, location.origin);
    url.searchParams.set('board', boardName);
    for (const [key, value] of Object.entries(params)) url.searchParams.set(key, value);
    return url;
  };
  function sourceURL(node, sheet) {
    // New nodes use the workspace path until their add command is acknowledged.
    const params = sheet === undefined ? {} : {sheet};
    if (node.source?.pending) return apiURL('/api/file-preview', {path:node.source.path, ...params});
    if (sheet === undefined) params.revision = node.source?.version || revision;
    return apiURL('/api/source', {id:node.id, ...params});
  }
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
    if(JSON.stringify(board.arrow_style)!==JSON.stringify(next.arrow_style))pickedArrow=null;
    board = next; revision = next.revision;
    if(!pending)confirmedBoard=structuredClone(next);
    selection = new Set([...selection].filter(id => next.nodes.some(n => n.id === id)));
    document.title = `${next.name} · Chalkboard`;
    $('board-name').textContent = next.name;
    $('board-name').title = next.description || 'Edit board description';
    render();
  }
  // Label fitting caches dimensions and growing notes save their measured width.
  // Resolve the bundled face alongside the first board request before measuring.
  const fontReady = document.fonts.load('24px Excalifont').catch(() => toast('Excalifont could not load. Using a system font.'));
  async function loadBoard() {
    try {
      const [next] = await Promise.all([api('/api/board'), fontReady]);
      if(pending){confirmedBoard=structuredClone(next);revision=next.revision;rebase();}else adopt(next);
      if(!pending&&!saveError)saveState('Saved');
    }
    catch (error) { saveState('Disconnected', true); toast(error.message, true); }
  }
  const makeID = prefix => prefix + crypto.randomUUID().replaceAll('-','');
  const isMetric = node => node.type==='tensorboard' || node.type==='wandb';
  function fileSpec(entry,point) {
    const name=entry.name || String(entry.path).split(/[\\/]/).pop(),directory=!!entry.directory;
    const kind=entry.kind||(!directory && Metrics.kind(name))||(directory?'folder':/\.np[yz]$/i.test(name)?'numpy':/\.pdf$/i.test(name)?'pdf':/\.(png|jpe?g|gif|webp|bmp|hei[cf])$/i.test(name)?'image':
      /\.(mp4|m4v|mov|webm)$/i.test(name)?'video':officeKind(name)||(textExtensions.test(name)?'text':'file'));
    const type=['folder','pdf','numpy','powerpoint','image','video','tensorboard','wandb'].includes(kind)?kind:'file';
    return {id:makeID('node_'),type,x:point.x,y:point.y,width:type==='video'?16:10,height:type==='video'?9:directory||kind==='file'?2:8,
      ...(type==='image'?entry.imageSize:{}),
      ...(type==='numpy'?numpySize:{}),
      ...(type==='powerpoint'?{...deckSize,slide:1,powerpoint_view:'slide'}:{}),
      ...(isMetric({type})?{width:22,height:14,metrics:{}}:{}),
      ...(type==='pdf'?{width:18,height:27,page:1,pdf_view:'page'}:{}),
      font_size:24,font_family:'Helvetica',color:Design.colors.ink,fill:'transparent',stroke_width:2,
      collapsed:directory||kind==='file',expandable:!directory&&kind!=='file',
      source:{path:entry.path,workspace_path:entry.workspace_path,name,kind,exists:true,pending:true,version:'pending'}};
  }
  function optimisticNode(spec) {
    if(spec.file || spec.source){
      const path=spec.file || spec.source.path,entry=spec._entry || {path,name:String(path).split(/[\\/]/).pop(),directory:spec.type==='folder'};
      const defaults = fileSpec(entry, {x:spec.x||0, y:spec.y||0});
      return {...defaults, ...spec, source:{...defaults.source, ...spec.source, pending:true}};
    }
    const type=spec.type || 'text';
    if(type==='arrow')return {type,...Arrows.style(spec),double_headed:Arrows.style(spec).heads==='both',bends:[],color:Design.colors.ink,
      stroke_width:2,collapsed:false,...structuredClone(spec)};
    if(type==='graph')return {x:0,y:0,width:18,height:12,collapsed:false,...spec};
    return {type,x:0,y:0,width:type==='shape'?6:1,height:type==='shape'?5:1.4,text:'',font_size:24,
      font_family:'Helvetica',color:Design.colors.ink,font_color:spec.color || Design.colors.ink,border_color:spec.color || (type==='shape'?Design.colors.ink:'transparent'),
      ...(type==='shape'?{shape:'rectangle'}:{}),
      fill:type==='shape' && (!spec.shape || spec.shape==='rectangle') ? Design.colors.white : 'transparent',stroke_width:2,collapsed:false,
      horizontal_align:type==='shape'?'center':'left',vertical_align:type==='shape'?'middle':'top',...spec};
  }
  function prepare(change) {
    const value=structuredClone(change);
    if(value.op==='add')value.node={...value.node,id:value.node.id || makeID('node_')};
    if(value.op==='paste')value.ids ??= value.nodes.map(()=>makeID('node_'));
    if(value.op==='batch')value.commands=value.commands.map(prepare);
    return value;
  }
  function applyNodeChanges(node,changes,original=node) {
    // Match the store for both live resize previews and queued commands.
    if(original.auto_size && !('auto_size' in changes)){
      node.auto_size=(!('width' in changes) || changes.width===original.width) &&
        (!('height' in changes) || changes.height===original.height);
    }
    Object.assign(node,changes);
  }
  function applyLocal(target,change) {
    const find=id=>target.nodes.find(n=>n.id===id),ids=new Set(change.ids||[]);
    if(change.op==='batch'){change.commands.forEach(c=>applyLocal(target,c));return;}
    if(change.op==='paste'){
      const copies=structuredClone(change.nodes),groups=new Map();
      const mapping=new Map(copies.map((node,i)=>[node.id,change.ids[i]]));
      for(const [i,node] of copies.entries()){
        node.id=change.ids[i];
        if(node.type==='arrow')for(const key of Arrows.ends){
          const lock=node[key].lock;
          if(lock)lock.id=mapping.get(lock.id);
        }
      }
      Arrows.refresh(copies);
      const box=bounds(copies);
      const dx=change.x-(box.x+box.width/2), dy=change.y-(box.y+box.height/2);
      for(const node of copies){
        if(node.type==='arrow')Arrows.transform(node,{x:node.x+dx,y:node.y+dy});
        else {node.x+=dx;node.y+=dy;}
        if(node.group_id){
          if(!groups.has(node.group_id))groups.set(node.group_id,'pending-group-'+node.id);
          node.group_id=groups.get(node.group_id);
        }
        if(node.source)node.source.pending=true;
        target.nodes.push(node);
      }
      Arrows.refresh(target.nodes);return;
    }
    if(change.op==='add'){
      if(!find(change.node.id))target.nodes.push(optimisticNode(change.node));
      if(change.node.type==='arrow')target.arrow_style=Arrows.style(change.node);
    }
    else if(change.op==='remove')target.nodes=target.nodes.filter(n=>!ids.has(n.id));
    else if(change.op==='update' && find(change.id)?.type==='arrow'){
      const node=find(change.id),changes=structuredClone(change.changes);
      Arrows.transform(node,changes);
      if('start' in changes||'end' in changes||'snake' in changes)node.bends=[];
      if('heads' in changes)changes.double_headed=changes.heads==='both';
      else if('double_headed' in changes)changes.heads=changes.double_headed?'both':'end';
      Object.assign(node,changes);
      if('heads' in changes || 'snake' in changes || 'head' in changes)target.arrow_style=Arrows.style(node);
    }
    else if(change.op==='update'){const node=find(change.id);if(node){applyNodeChanges(node,change.changes);if('color' in change.changes){if(!('font_color' in change.changes))node.font_color=change.changes.color;if(!('border_color' in change.changes))node.border_color=change.changes.color;}}}
    else if(change.op==='transform')for(const value of change.nodes){const node=find(value.id);if(node?.type==='arrow')Arrows.transform(node,value);else if(node)applyNodeChanges(node,value);}
    else if(change.op==='describe')target.description=change.description;
    else if(change.op==='group'){const group='pending-group-'+[...ids].join('');for(const n of target.nodes)if(ids.has(n.id))n.group_id=group;}
    else if(change.op==='ungroup'){const groups=new Set(target.nodes.filter(n=>ids.has(n.id)).map(n=>n.group_id));for(const n of target.nodes)if(groups.has(n.group_id))delete n.group_id;}
    else if(change.op==='reorder'){
      if(change.direction==='front')target.nodes=[...target.nodes.filter(n=>!ids.has(n.id)),...target.nodes.filter(n=>ids.has(n.id))];
      else if(change.direction==='back')target.nodes=[...target.nodes.filter(n=>ids.has(n.id)),...target.nodes.filter(n=>!ids.has(n.id))];
      else if(change.direction==='up'){for(let i=target.nodes.length-2;i>=0;i--)if(ids.has(target.nodes[i].id)&&!ids.has(target.nodes[i+1].id))[target.nodes[i],target.nodes[i+1]]=[target.nodes[i+1],target.nodes[i]];}
      else if(change.direction==='down'){for(let i=1;i<target.nodes.length;i++)if(ids.has(target.nodes[i].id)&&!ids.has(target.nodes[i-1].id))[target.nodes[i],target.nodes[i-1]]=[target.nodes[i-1],target.nodes[i]];}
    }else if(change.op==='collapse'||change.op==='expand')for(const n of target.nodes.filter(n=>ids.has(n.id))){
      if(change.op==='collapse'&&n.source&&!n.collapsed){
        n.expanded={width:n.width,height:n.height};
        n.x+=(n.width-collapsedSize.width)/2;n.y+=(n.height-collapsedSize.height)/2;
        Object.assign(n,collapsedSize,{collapsed:true});
      }
      else if(change.op==='expand'&&canExpand(n)){
        const saved=n.expanded||(n.type==='powerpoint'?deckSize:n.type==='numpy'?numpySize:isMetric(n)?{width:22,height:14}:{width:12,height:8});
        const width=Math.max(1,saved.width),height=Math.max(1,saved.height);
        n.x+=(n.width-width)/2;n.y+=(n.height-height)/2;
        Object.assign(n,{width,height,collapsed:false});
      }
    }
    Arrows.refresh(target.nodes);
  }
  function rebase() {
    const liveNodes=gesture?.nodes?.map(n=>nodeById(n.id)).filter(Boolean).map(n=>structuredClone(n)) || [];
    const draft=editing && nodeById(editing.id);
    board=structuredClone(confirmedBoard);journal.forEach(entry=>applyLocal(board,entry.change));
    for(const live of liveNodes){const node=nodeById(live.id);if(node)Object.assign(node,live);}
    if(draft && nodeById(editing.id)){
      const node=nodeById(editing.id);
      Object.assign(node,editing.styles,{text:editing.target.innerText});
      if(draft.auto_size)Object.assign(node,{width:draft.width,height:draft.height});
    }
    Arrows.refresh(board.nodes);
    board.revision=revision;selection=new Set([...selection].filter(id=>nodeById(id)));
    renderChange();
  }
  function command(raw, options = {}) {
    const change=prepare(raw),entry={change,epoch:mutationEpoch};journal.push(entry);pending++;
    const previousStyle=board.arrow_style;
    saveError=false;saveState('Saving…');applyLocal(board,change);
    if(board.arrow_style!==previousStyle || change.op==='undo' || change.op==='redo')pickedArrow=null;
    if(options.selectAdded){
      const commands=change.op==='batch'?change.commands:[change];
      selection=new Set(commands.flatMap(c=>c.op==='paste'?c.ids:c.op==='add'?[c.node.id]:[]));
    }
    if(editing&&!nodeById(editing.id)){editing=null;window.getSelection()?.removeAllRanges();}
    if(gesture?.nodes?.some(node=>!nodeById(node.id))){
      gesture.preview?.remove();
      gesture=null;
    }
    renderChange();
    const task=queue.then(async()=>{
      await initialLoad;
      if(entry.epoch!==mutationEpoch)return null;
      // Preview metadata is local only; server commands keep the public schema.
      const wire=structuredClone(change);
      const clean=c=>{
        if(c.op==='batch')return c.commands.forEach(clean);
        if(c.op!=='add'&&c.op!=='paste')return;
        for(const node of c.op==='add'?[c.node]:c.nodes){
          delete node._entry;
          delete node.preview_url;
          // A file copied before its first save only has a picker path.
          if(c.op==='paste'&&node.source&&!node.source.id){
            node.file=node.source.path;
            delete node.source;
          }
        }
      };
      clean(wire);
      const next=await api('/api/command',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...wire,expected_revision:revision})});
      revision=next.revision;confirmedBoard=structuredClone(next);journal=journal.filter(item=>item!==entry);rebase();return next;
    });
    queue=task.catch(async error=>{
      if(entry.epoch!==mutationEpoch)return;
      mutationEpoch++;journal=[];editing=null;gesture?.preview?.remove();clearArrowDraft();pickedArrow=null;gesture=null;activeTool=null;canvas.classList.remove('panning');canvas.style.cursor='';window.getSelection()?.removeAllRanges();
      toast(error.code==='STALE_REVISION'?'This board changed elsewhere. The latest saved layout has been loaded; please retry your change.':error.message,true);
      try{const next=await api('/api/board');confirmedBoard=structuredClone(next);revision=next.revision;}catch(_){/* restore last acknowledged state */}
      board=structuredClone(confirmedBoard);selection.clear();render();saveError=true;saveState('Change not saved',true);
    }).finally(()=>{pending--;if(!pending&&!saveError)saveState('Saved');updateToolbar();});
    return task.catch(()=>null);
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
  function setSelection(ids) {
    selection=expandGroups(ids);
    const single=selection.size===1 && nodeById([...selection][0]);
    if(single?.type==='arrow')pickedArrow=single.id;
    renderSelection();updateToolbar();
  }
  // Use one layout at the maximum zoom. Camera changes only composite that
  // layout, preserving text metrics and native scroll positions across zooms.
  const maxZoom = 4;
  world.style.zoom = maxZoom;
  let settledZoom = 1, cameraFrame = null, zoomTimer = null;
  function paintCamera() {
    cameraFrame = null;
    world.style.transform = `translate(${camera.x / maxZoom}px,${camera.y / maxZoom}px) scale(${camera.zoom / maxZoom})`;
    const label = `${Math.round(camera.zoom * 100)}%`;
    if ($('zoom-level').textContent !== label) $('zoom-level').textContent = label;
    if (!minimap.hidden) paintMinimapViewport();
    if(arrowDraft && pointer)previewArrow(worldPoint(pointer),pointer);
    if (window.Chalkboard?.interactionLocked) updateToolbar();
  }
  function view() {
    clearTimeout(zoomTimer);
    zoomTimer = null;
    if (cameraFrame !== null) cancelAnimationFrame(cameraFrame);
    paintCamera();
    if (settledZoom !== camera.zoom) {
      settledZoom = camera.zoom;
      updateSelectionScale();
    }
  }
  function flushCamera() {
    if (cameraFrame !== null || zoomTimer !== null) view();
  }
  // Commit before hit testing a new drag or edit.
  canvas.addEventListener('pointerdown', flushCamera, true);

  function zoomAt(factor, sx = innerWidth / 2, sy = innerHeight / 2, preview = false) {
    const zoom = Math.max(.12, Math.min(maxZoom, camera.zoom * factor));
    if (zoom === camera.zoom) return;
    const k = zoom / camera.zoom;
    camera.x = sx - (sx - camera.x) * k;
    camera.y = sy - (sy - camera.y) * k;
    camera.zoom = zoom;
    if (!preview) {
      view();
      return;
    }
    // Let the browser rasterize at the displayed scale. Forcing a transform
    // layer here can rasterize the entire visible region at 4x even at 12%.
    scheduleCamera();
  }
  function scheduleCamera() {
    if (cameraFrame === null) cameraFrame = requestAnimationFrame(paintCamera);
    if (settledZoom !== camera.zoom || zoomTimer !== null) {
      clearTimeout(zoomTimer);
      zoomTimer = setTimeout(flushCamera, 140);
    }
  }
  function fittedCamera(minZoom = .12) {
    const b = bounds(board.nodes);
    if (!b) return {x: innerWidth / 2, y: innerHeight / 2, zoom: 1};
    const scale = Math.min((innerWidth - 180) / (b.width * UNIT), (innerHeight - 210) / (b.height * UNIT));
    const zoom = scale > 0 ? Math.min(1.5, Math.max(minZoom, scale)) : .12;
    return {x: innerWidth / 2 - (b.x + b.width / 2) * UNIT * zoom, y: (innerHeight + 40) / 2 - (b.y + b.height / 2) * UNIT * zoom, zoom};
  }
  function fit() {
    camera = fittedCamera();
    view();
  }

  const minimap = $('minimap'), mapCanvas = minimap.querySelector('canvas');
  const mapViewport = $('minimap-viewport');
  let mapCamera, mapFrame = null;
  function scheduleMinimap() {
    if (minimap.hidden || mapFrame !== null) return;
    mapFrame = requestAnimationFrame(paintMinimap);
  }
  function paintMinimap() {
    mapFrame = null;
    if (minimap.hidden) return;
    // Keep the Fit framing, allowing a smaller scale for widely separated nodes.
    mapCamera = fittedCamera(0);
    const scale = Math.min(216 / innerWidth, 156 / innerHeight, .38);
    const width = innerWidth * scale, height = innerHeight * scale;
    mapCanvas.style.width = width + 'px';
    mapCanvas.style.height = height + 'px';
    const w = Math.round(width * devicePixelRatio), h = Math.round(height * devicePixelRatio);
    if (mapCanvas.width !== w) mapCanvas.width = w;
    if (mapCanvas.height !== h) mapCanvas.height = h;
    const ctx = mapCanvas.getContext('2d');
    ctx.setTransform(w / innerWidth, 0, 0, h / innerHeight, 0, 0);
    ctx.clearRect(0, 0, innerWidth, innerHeight);
    ctx.translate(mapCamera.x, mapCamera.y);
    ctx.scale(UNIT * mapCamera.zoom, UNIT * mapCamera.zoom);
    ctx.fillStyle = '#b5b5b5';
    for (const node of board.nodes) {
      if (node.type === 'arrow') continue;
      const {x, y, width, height} = node;
      const cx = x + width / 2, cy = y + height / 2;
      ctx.beginPath();
      if (node.shape === 'ellipse') {
        ctx.ellipse(cx, cy, width / 2, height / 2, 0, 0, 2 * Math.PI);
      } else if (node.shape === 'diamond') {
        ctx.moveTo(cx, y);
        ctx.lineTo(x + width, cy);
        ctx.lineTo(cx, y + height);
        ctx.lineTo(x, cy);
      } else if (node.rounded) {
        ctx.roundRect(x, y, width, height, .15 * Math.min(width, height));
      } else {
        ctx.rect(x, y, width, height);
      }
      ctx.fill();
    }
    paintMinimapViewport();
  }
  function paintMinimapViewport() {
    // Express the live screen in fractions of the fitted screen. Only this
    // overlay changes during pan and zoom, independent of node count.
    const size = mapCamera.zoom / camera.zoom;
    const x = (mapCamera.x - camera.x * size) / innerWidth;
    const y = (mapCamera.y - camera.y * size) / innerHeight;
    const left = Math.max(0, x), right = Math.min(1, x + size);
    const top = Math.max(0, y), bottom = Math.min(1, y + size);
    const outside = right <= left || bottom <= top;
    mapViewport.classList.toggle('offscreen', outside);
    const percent = value => value * 100 + '%';
    if (outside) {
      // Intersect the ray through the viewport center with the map border.
      const dx = x + size / 2 - .5, dy = y + size / 2 - .5;
      const distance = 2 * Math.max(Math.abs(dx), Math.abs(dy));
      Object.assign(mapViewport.style, {left:percent(.5 + dx / distance), top:percent(.5 + dy / distance), width:'', height:''});
    } else {
      Object.assign(mapViewport.style, {left:percent(left), top:percent(top), width:percent(right - left), height:percent(bottom - top)});
    }
  }
  $('minimap-toggle').onclick = event => {
    minimap.hidden = !minimap.hidden;
    $('minimap-toggle').setAttribute('aria-expanded', String(!minimap.hidden));
    if (!minimap.hidden && mapFrame === null) paintMinimap();
    if (event.detail && !editing) canvas.focus({preventScroll:true});
  };
  const scalesProportionally = node => node.type === 'image' || node.type === 'video';
  function sourceMissing(node) { return node.source && node.source.exists === false; }
  function officeKind(name='') {
    if(/\.pptx$/i.test(name))return 'powerpoint';
    if(/\.docx$/i.test(name))return 'word';
    if(/\.xlsx$/i.test(name))return 'excel';
    return null;
  }
  function isPreview(node) { return node.source?.kind === 'text' || textExtensions.test(node.source?.name || ''); }
  const previewMetrics = document.createElement('canvas').getContext('2d');
  previewMetrics.font = '100px monospace';
  canvas.style.setProperty('--preview-min-columns-em', 20 * previewMetrics.measureText('0').width / 100);
  function isTextPreview(node) {
    return node.type==='file'&&!node.collapsed&&!sourceMissing(node)&&isPreview(node);
  }
  function canCrop(items) {
    return items.length === 1 && items[0].type === 'image' && !items[0].collapsed && !sourceMissing(items[0]);
  }
  function canExpand(node) { return node.collapsed && node.expandable === true; }
  function styleNode(element, node) {
    element.style.left = `${node.x * UNIT}px`; element.style.top = `${node.y * UNIT}px`;
    element.style.width = `${node.width * UNIT}px`; element.style.height = `${node.height * UNIT}px`;
    element.style.fontFamily = fontStack(node.font_family);
    element.style.fontSize = `${node.font_size || 24}px`; element.style.color = node.font_color || node.color || Design.colors.ink;
    if (node.type==='arrow')Arrows.draw(element,node);
    if (node.type === 'shape') {
      const svg = element.querySelector('.shape-background');
      const width = node.width * UNIT, height = node.height * UNIT;
      const preview = gesture?.type==='resize' && gesture.moved && selection.has(node.id) && node.fill_style==='cardstock';
      if (svg && (svg.getAttribute('viewBox') !== `0 0 ${width} ${height}` || svg.hasAttribute('data-preview') !== !!preview)) {
        svg.toggleAttribute('data-preview',!!preview);
        Design.drawShape(svg,preview ? {...node,fill_style:'solid'} : node,width,height);
      }
    }
  }
  function styleText(element,node) {
    element.style.fontWeight = node.bold ? 'bold' : 'normal';
    element.style.fontStyle = node.italic ? 'italic' : 'normal';
    element.style.textDecorationLine = [node.underline && 'underline', node.strikethrough && 'line-through'].filter(Boolean).join(' ') || 'none';
  }
  function alignText(wrapper,node) {
    const horizontal = node.horizontal_align || (node.type==='shape'?'center':'left');
    wrapper.style.display='flex'; wrapper.style.textAlign=horizontal;
    wrapper.style.justifyContent=({left:'flex-start',center:'center',right:'flex-end'})[horizontal];
    wrapper.style.alignItems=({top:'flex-start',middle:'center',bottom:'flex-end'})[node.vertical_align || (node.type==='shape'?'middle':'top')];
    if(node.shape==='rectangle')wrapper.style.inset=`${(node.stroke_width ?? 2)+3}px`;
  }
  function fitLabel(wrapper,node) {
    if(!wrapper?.isConnected)return;
    // Reuse fitted labels during moves and unrelated edits. Content and
    // formatting changes replace the wrapper outside an editing session.
    const value=wrapper.querySelector('.node-text-value');if(!value)return;
    if(value.isContentEditable)wrapper.fittedSize=null;
    else {
      if(wrapper.fittedSize?.width===node.width && wrapper.fittedSize.height===node.height)return;
      wrapper.fittedSize={width:node.width,height:node.height};
    }
    const preferred=node.font_size || 24;
    value.style.fontSize=`${preferred}px`;
    if(node.auto_size && value.isContentEditable)return;
    const height=wrapper.clientHeight, width=wrapper.clientWidth;
    const fits=()=>value.scrollHeight<=height+1 && value.scrollWidth<=width+1;
    if(fits())return;
    // Search for the largest fitting size without changing the saved preference.
    let low=1, high=Math.ceil(preferred);
    while(high-low>1){
      const size=Math.floor((low+high)/2);
      value.style.fontSize=`${size}px`;
      if(fits())low=size;else high=size;
    }
    value.style.fontSize=`${low}px`;
  }
  function textContent(node,content) {
    const wrapper=document.createElement('div');wrapper.className='node-text';alignText(wrapper,node);
    const value=document.createElement('span');value.className='node-text-value';value.textContent=node.text || '';
    styleText(value,node);
    wrapper.append(value);content.append(wrapper);
    requestAnimationFrame(()=>fitLabel(wrapper,nodeById(node.id)||node));
  }
  function layoutImage(image,node) {
    if(!image.naturalWidth||!image.naturalHeight)return;
    // Match the store while dragging from the picker or waiting for the add response.
    // A committed node or a pasted frame owns its dimensions independently of reloads.
    if(node._entry && !node._entry.imageSize && !node.crop){
      const ratio=image.naturalWidth/image.naturalHeight;
      const size=ratio>=10/8 ? {width:Math.max(10,ratio),height:Math.max(1,10/ratio)}
                            : {width:Math.max(1,8*ratio),height:Math.max(8,1/ratio)};
      node._entry.imageSize=size;
      Object.assign(node,size);
      styleNode(image.closest('.node'),node);
      if(selection.has(node.id))renderSelection();
    }
    if(!node.crop)return;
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
  function togglePlayback(video) {
    if (video.paused) {
      video.play().catch(error => {
        if (error.name !== 'AbortError' && video.isConnected) toast('Video playback unavailable', true);
      });
    } else {
      video.pause();
    }
  }

  function videoPlayer(node) {
    const video = document.createElement('video');
    video.playsInline = true;
    video.preload = 'auto';
    video.src = sourceURL(node);
    const controls = document.createElement('div');
    controls.className = 'video-controls';
    const toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.innerHTML = `<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M6.75 4.75L19.25 12L6.75 19.25Z" stroke="currentColor" stroke-width="3.5" stroke-linejoin="round"/>
      <g>
        <rect x="5" y="3" width="5" height="18" rx="1.75"/>
        <rect x="14" y="3" width="5" height="18" rx="1.75"/>
      </g>
    </svg>`;
    const icon = toggle.firstElementChild;
    function syncButton() {
      icon.children[0].style.display = video.paused ? '' : 'none';
      icon.children[1].style.display = video.paused ? 'none' : '';
      toggle.setAttribute('aria-label', video.paused ? 'Play' : 'Pause');
    }
    toggle.onclick = () => {
      togglePlayback(video);
      syncButton();
    };
    video.onplay = video.onpause = syncButton;
    syncButton();

    const seek = document.createElement('input');
    seek.type = 'range';
    seek.setAttribute('aria-label', 'Video time');
    seek.step = 'any';
    seek.value = 0;
    seek.disabled = true;
    controls.append(toggle, seek);
    const syncProgress = Design.slider(seek);
    video.ondurationchange = () => {
      seek.disabled = !Number.isFinite(video.duration) || video.duration <= 0;
      if (!seek.disabled) seek.max = video.duration;
      syncProgress();
    };
    video.ontimeupdate = () => { seek.value = video.currentTime; syncProgress(); };
    seek.oninput = () => { video.currentTime = seek.valueAsNumber; syncProgress(); };
    video.onerror = () => {
      if (video.isConnected) {
        renderedSignatures.delete(video.closest('.node'));
        video.parentElement.textContent = 'Video unavailable';
      }
    };
    return [video, controls];
  }

  function fileIcon(name='', type='file') {
    let kind = 'generic';
    if (type === 'folder') return '/icons/folder.svg';
    if (Metrics.kind(name)) return '/icons/metrics.svg';
    if (type === 'numpy' || /\.np[yz]$/i.test(name)) return '/icons/numpy.svg';
    if (type === 'image' || /\.(png|jpe?g|gif|webp|bmp|svg|tiff?|hei[cf]|avif)$/i.test(name)) kind = 'image';
    else if (/\.pptx?$/i.test(name)) return '/icons/powerpoint.svg';
    else if (/\.(docx?|odt|rtf)$/i.test(name)) kind = 'word';
    else if (/\.(xlsx?|ods|csv|tsv)$/i.test(name)) kind = 'excel';
    else if (/\.(py|ipynb|[cm]?js|tsx?|jsx|rs|go|java|[ch]|cpp|cs|rb|php|swift|sh|sql|html?|css|json|ya?ml|toml|xml|r)$/i.test(name)) kind = 'code';
    else if (/\.(txt|md|rst|log|ini|cfg)$/i.test(name) || /^(readme|license|makefile|dockerfile)(\..*)?$/i.test(name)) kind = 'text';
    return `/icons/${kind}.png`;
  }

  function appendFileHeader(content, node) {
    const header = document.createElement('div');
    header.className = 'file-header';
    const glyph = document.createElement('img');
    glyph.className = 'file-icon';
    glyph.alt = '';
    glyph.draggable = false;
    glyph.src = fileIcon(node.source?.name || '', node.type);
    const label = document.createElement('span');
    label.textContent = node.source?.name || 'File';
    header.append(glyph, label);
    content.append(header);
    return header;
  }

  function destroyPreview(element) {
    element.documentView?.destroy();
    element.metrics?.destroy();
    element.numpyView?.destroy();
    element.querySelector('.node-content')?.graphObserver?.disconnect();
  }

  function createNode(node) {
    const element = document.createElement('div'); element.className = `node ${node.type}${node.collapsed ? ' collapsed' : ''}${node.shape ? ' ' + node.shape : ''}${sourceMissing(node) ? ' missing' : ''}`; element.dataset.id = node.id;
    element.classList.toggle('preview-fit', isTextPreview(node));
    element.setAttribute('role', 'group'); element.setAttribute('aria-label', node.source?.name || `${node.type} node`);
    styleNode(element, node);
    if(node.type==='arrow')return element;
    const content = document.createElement('div'); content.className = 'node-content'; element.append(content);
    if (sourceMissing(node)) { content.textContent = `${node.source.name} can’t be found.`; }
    else if (node.collapsed || node.type === 'folder') {
      appendFileHeader(content, node);
    } else if (node.type === 'text') {
      content.style.background=node.fill || 'transparent';content.style.border=`${node.stroke_width ?? 2}px ${node.border_style || 'solid'} ${node.border_color || 'transparent'}`;textContent(node,content);
    } else if (isMetric(node)) {
      element.metrics = Metrics.mount(content, node, metrics =>
        command({op:'update',id:node.id,changes:{metrics}}));
    } else if (node.type === 'graph') {
      Graphs.render(content, node.graph);
    } else if (node.type === 'shape') {
      const svg = document.createElementNS(svgNS,'svg');
      svg.setAttribute('class','shape-background');
      // Paper edges may extend past the node. Keep the label's viewport clipped.
      if (node.fill_style==='cardstock') content.before(svg);
      else content.append(svg);
      Design.drawShape(svg,node,node.width*UNIT,node.height*UNIT);
      textContent(node,content);
    } else if (node.type === 'video') {
      content.append(...videoPlayer(node));
    } else if (node.type === 'image') {
      const image = document.createElement('img'); image.alt = node.source?.name || ''; image.draggable = false;
      image.src = sourceURL(node);
      image.onload=()=>layoutImage(image,nodeById(node.id)||node);
      content.append(image);
      if(image.complete)layoutImage(image,node);
      image.onerror = () => {
        if (!image.isConnected) return;
        // A move can race the initial download. Retry on the next render.
        renderedSignatures.delete(element);
        content.textContent = 'Image unavailable';
        content.classList.add('node-placeholder');
      };
    } else {
      const header = appendFileHeader(content, node);
      if(node.type==='numpy'){
        element.numpyView=NumPy.mount(content,header,node);
        element.previewReady=element.numpyView.ready;
      }else if(node.type==='pdf'||node.type==='powerpoint'){
        element.classList.add('file');
        const slides=node.type==='powerpoint';
        const viewer=slides?window.ChalkboardPowerPoint:window.ChalkboardPDF;
        element.documentView=viewer.mount(content,header,sourceURL(node),number=>
          command({op:'update',id:node.id,changes:slides?{slide:number}:{page:number}}));
      }else{
        const office=officeKind(node.source?.name),preview=document.createElement(office||isMarkdown(node)?'div':'pre');
        preview.className='file-preview';preview.dataset.nodeId=node.id;
        preview.addEventListener('scroll',()=>{if(preview.isConnected&&preview.dataset.loading!=='true')previewOffsets.set(node.id,{left:preview.scrollLeft,top:preview.scrollTop});});
        if(office){
          content.classList.add('office-content');
          element.officeView=window.ChalkboardOffice.mount(content,preview,office,{
            activeSheet:activeWorksheets.get(node.id)||0,
            fetchSheet:sheet=>api(sourceURL(node, sheet)),
            onSheet:(sheet,initial)=>{
              if(!initial||(activeWorksheets.get(node.id)||0)!==sheet)previewOffsets.delete(node.id);
              activeWorksheets.set(node.id,sheet);
            },
            onLoad:()=>restorePreviewScroll(preview),
          });
        }else{
          content.append(preview);
          if(isPreview(node))element.previewReady=loadPreview(node,preview);else preview.textContent='Preview unavailable';
        }
      }
    }
    renderedSignatures.set(element,contentSignature(node));
    return element;
  }
  const isMarkdown = node => node.type==='file' && /\.md$/i.test(node.source?.name || '');
  let markdownEdit = null;

  async function showMarkdown(node, pre, documentData) {
    pre.classList.add('markdown');
    pre.documentData = documentData;
    try {
      await MarkdownPreview.render(node, pre, documentData.text, apiURL);
    } catch {
      pre.textContent = documentData.text;
      pre.classList.remove('markdown');
      pre.classList.add('markdown-plain');
    }
    pre.dataset.loading = 'false';
    restorePreviewScroll(pre);
  }

  function startMarkdown(node, event) {
    find.dismiss();
    const element = event.target.closest('.node');
    const pre = element.querySelector('.file-preview');
    if (!pre || markdownEdit || node.source.pending) return;
    if (!pre.documentData?.version) {
      toast('Editing requires a complete UTF-8 Markdown preview up to 1 MiB.');
      return;
    }
    setSelection([node.id]);
    const input = document.createElement('textarea');
    input.className = 'markdown-source';
    input.setAttribute('aria-label', node.source.name);
    input.spellcheck = false;
    input.value = pre.documentData.text;
    // Pointer capture during board selection can retarget dblclick to the node.
    const hit = document.elementFromPoint(event.clientX, event.clientY);
    const block = pre.contains(hit) ? hit.closest('[data-line]') : null;
    const line = Number(block?.dataset.line || 0);
    const viewRect = pre.getBoundingClientRect();
    const anchor = block ? (block.getBoundingClientRect().top - viewRect.top) / viewRect.height : 0;
    markdownEdit = {input, node, pre, original:input.value, version:pre.documentData.version};
    element.classList.add('editing');
    pre.hidden = true;
    pre.after(input);
    input.focus({preventScroll:true});
    MarkdownPreview.positionEditor(input, line, anchor);
  }

  async function saveMarkdown(exit, discard = false) {
    const session = markdownEdit;
    if (!session) return;
    if (session.busy) {
      if (exit) session.exitAfterSave = true;
      return;
    }
    const {input, node, pre} = session;
    session.busy = true;
    input.readOnly = true;
    try {
      if (!discard && input.value !== session.original) {
        saveState('Saving…');
        const result = await api('/api/markdown?id=' + encodeURIComponent(node.id), {
          method:'POST', headers:{'Content-Type':'application/json'},
          body:JSON.stringify({version:session.version, text:input.value})
        });
        session.original = input.value;
        session.version = result.version;
        previewCache.delete(node.id + ':' + node.source.version);
        saveState('Saved');
      }
      if (!exit && !session.exitAfterSave) return;
      const element = pre.closest('.node');
      session.reload?.remove();
      input.remove();
      pre.hidden = false;
      element.classList.remove('editing');
      markdownEdit = null;
      canvas.focus({preventScroll:true});
      if (discard || pre.documentData.version !== session.version) {
        await loadBoard();
        if (pre.isConnected) {
          previewCache.delete(node.id + ':' + node.source.version);
          await loadPreview(node, pre);
        }
      }
    } catch (error) {
      saveState('Unsaved draft', true);
      toast(error.message, true);
      if (!session.reload) {
        const reload = document.createElement('button');
        reload.textContent = 'Discard draft and reload';
        reload.onclick = () => {
          if (confirm('Discard your unsaved Markdown edits and reload the file?')) saveMarkdown(true, true);
        };
        pre.parentElement.querySelector('.file-header').append(reload);
        session.reload = reload;
      }
      input.focus();
    } finally {
      input.readOnly = false;
      session.exitAfterSave = false;
      session.busy = false;
    }
  }

  function centerResult(node, panel) {
    const mobile = matchMedia('(max-width: 650px)').matches;
    const left = mobile ? 0 : panel.right, top = $('toolbar').getBoundingClientRect().bottom + 12;
    const width = innerWidth - left, height = (mobile ? panel.top : innerHeight - 55) - top;
    const zoom = Math.max(.12, Math.min(1.5, (width-48)/(node.width*UNIT), (height-36)/(node.height*UNIT)));
    camera = {x:left+width/2-(node.x+node.width/2)*UNIT*zoom,
              y:top+height/2-(node.y+node.height/2)*UNIT*zoom, zoom};
    view();
  }

  function expandedPreview(node) {
    const copy = structuredClone(node);
    applyLocal({nodes:[copy]}, {op:'expand',ids:[copy.id]});
    const element = createNode(copy);
    element.classList.add('find-expanded');
    element.hidden = true;
    element.inert = true;
    world.append(element);
    if (element.documentView) element.previewReady = element.documentView.show(copy.slide??copy.page, copy.powerpoint_view??copy.pdf_view);
    return {element, node:copy};
  }

  const find = ChalkboardFind({renderedNodes, renderSelection, centerResult, expandedPreview, fileIcon,
    nodes:()=>board.nodes, zoom:()=>camera.zoom, selection:()=>[...selection], toast});
  window.addEventListener('keydown', event => {
    if (event.isComposing || gesture || window.Chalkboard?.interactionLocked || document.querySelector('dialog[open]')) return;
    if ((event.metaKey || event.ctrlKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase()==='f') {
      event.preventDefault();
      event.stopPropagation();
      finishEdit();
      hideMenu();
      const focused = event.target.closest('.node')?.dataset.id;
      find.open(focused && !selection.has(focused) ? [focused] : [...selection]);
    } else if (find.keydown(event)) {
      event.preventDefault();
      event.stopPropagation();
    }
  }, true);

  document.addEventListener('pointerdown', event => {
    if (!markdownEdit || event.target.closest('#find-panel') || event.target === markdownEdit.input || event.target === markdownEdit.reload) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (find.dismiss()) return;
    saveMarkdown(true);
  }, true);
  document.addEventListener('keydown', event => {
    if (!markdownEdit || event.target.closest('#find-panel') || event.isComposing) return;
    event.stopImmediatePropagation();
    if (event.key === 'Escape' || ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's')) {
      event.preventDefault();
      saveMarkdown(event.key === 'Escape');
    }
  }, true);

  async function loadPreview(node, pre) {
    pre.dataset.loading='true';
    const key = `${node.id}:${node.source?.version || ''}`;
    if (isMarkdown(node) && previewCache.has(key)) return showMarkdown(node, pre, previewCache.get(key));
    if (previewCache.has(key)) { pre.textContent = previewCache.get(key);pre.dataset.loading='false';return; }
    pre.textContent = 'Loading…';
    try {
      const response = await fetch(sourceURL(node), {credentials:'same-origin'});
      if (!response.ok) throw new Error();
      const text = await response.text(); const data = isMarkdown(node) ? {text, version:response.headers.get('X-Markdown-Version')} : text;
      previewCache.set(key, data); if (previewCache.size > 100) previewCache.delete(previewCache.keys().next().value);
      if (isMarkdown(node) && pre.isConnected) return showMarkdown(node, pre, data);
      if(pre.isConnected){pre.textContent=text;pre.dataset.loading='false';restorePreviewScroll(pre);}
    } catch (_) { if(pre.isConnected){pre.textContent='Preview unavailable';pre.dataset.unavailable='true';pre.dataset.loading='false';} }
  }
  function restorePreviewScroll(pre){const offset=previewOffsets.get(pre.dataset.nodeId);if(offset){pre.scrollLeft=offset.left;pre.scrollTop=offset.top;}}
  function renderChange() {
    if (gesture) renderGeometry();
    else if (!editing && !markdownEdit) return render();
    updateToolbar();
  }
  function renderedNodes() {
    return new Map(Array.from(nodesElement.children, element => [element.dataset.id, element]));
  }
  function render() {
    if (editing || markdownEdit) return;
    scheduleMinimap();
    for(const pre of nodesElement.querySelectorAll('.file-preview[data-node-id]'))if(pre.dataset.loading!=='true')previewOffsets.set(pre.dataset.nodeId,{left:pre.scrollLeft,top:pre.scrollTop});
    const existing = renderedNodes();
    const wanted=new Set(board.nodes.map(node=>node.id));
    for(const [id,element] of existing)if(!wanted.has(id)){destroyPreview(element);element.remove();}
    let cursor=nodesElement.firstChild;
    awaitingSources=false;
    for(const node of board.nodes){
      let element=existing.get(node.id);
      const retained=element && retainPreview(element,node);
      if(retained){
        awaitingSources=true;
        styleNode(element,node);
      }else if(!element||(node.type!=='arrow' && renderedSignatures.get(element)!==contentSignature(node))){
        if(element)destroyPreview(element);
        const replacement=createNode(node);
        if(element?.isConnected){if(cursor===element)cursor=element.nextSibling;element.replaceWith(replacement);}
        element=replacement;
      }else{
        styleNode(element,node);
        if(node.source && !node.collapsed && ['image','video'].includes(node.type)){
          element.setAttribute('aria-label',node.source.name);
          const image=element.querySelector('img');
          if(image)image.alt=node.source.name;
        }
        if(node.type==='shape'||node.type==='text')fitLabel(element.querySelector('.node-text'),node);
        if(node.type==='image'&&!node.collapsed){const image=element.querySelector('img');if(image){image.onload=()=>layoutImage(image,nodeById(node.id)||node);layoutImage(image,node);}}
      }
      if(!retained)element.metrics?.show(node);
      if(!retained && element.documentView && !find.visiting(element))
        element.previewReady=element.documentView.show(node.slide??node.page,node.powerpoint_view??node.pdf_view);
      if(element===cursor)cursor=cursor.nextSibling;
      else nodesElement.insertBefore(element,cursor);
    }
    nodesElement.querySelectorAll('.file-preview[data-node-id]').forEach(restorePreviewScroll);
    find.reconcile();
    renderSelection();updateToolbar();
  }
  function renderGeometry() {
    Arrows.refresh(board.nodes);
    scheduleMinimap();
    const existing = renderedNodes();
    for (const node of board.nodes) {
      const element = existing.get(node.id);
      if (element) { styleNode(element,node); if(node.type==='shape'||node.type==='text')fitLabel(element.querySelector('.node-text'),node);if(node.type==='image'){const image=element.querySelector('img');if(image)layoutImage(image,node);} }
    }
    renderSelection();
  }
  function renderSelection() {
    world.querySelectorAll('.selection-outline,.arrow-handle').forEach(el => el.remove());
    for (const el of nodesElement.children) el.classList.toggle('selected', selection.has(el.dataset.id));
    const box = $('selection-box'), b = bounds(); box.hidden = !b || !!editing;
    if (editing) return;
    renderOutlines();
    if (!b) return;
    if(selection.size===1 && selected()[0].type==='arrow'){
      box.hidden=true;
      Arrows.handles(world,selected()[0]);
      updateSelectionScale();
      return;
    }
    Object.assign(box.style, {left:`${b.x*UNIT-4}px`,top:`${b.y*UNIT-4}px`,width:`${b.width*UNIT+8}px`,height:`${b.height*UNIT+8}px`});
    const proportional = selected().every(scalesProportionally);
    const handleLayout = proportional ? 'proportional' : 'free';
    if(box.dataset.handleLayout!==handleLayout){
      // Keep hit targets mounted during movement and asynchronous acknowledgments.
      box.dataset.handleLayout=handleLayout;
      const frame=box.querySelector('.selection-frame');
      frame.replaceChildren();
      if (!proportional) for (const edge of ['n','e','s','w']) {
        const target=document.createElement('div');
        target.className='resize-edge';
        target.dataset.corner=edge;
        frame.append(target);
      }
      for (const corner of (proportional?['nw','ne','sw','se']:['nw','n','ne','e','se','s','sw','w'])) {
        const handle = document.createElement('div');
        handle.className='resize-handle';
        handle.dataset.corner=corner;
        handle.style.left=corner.includes('w')?'0':corner.includes('e')?'100%':'50%';
        handle.style.top=corner.includes('n')?'0':corner.includes('s')?'100%':'50%';
        handle.style.cursor=corner==='n'||corner==='s'?'ns-resize':corner==='e'||corner==='w'?'ew-resize':corner==='nw'||corner==='se'?'nwse-resize':'nesw-resize';
        frame.append(handle);
      }
    }
    updateSelectionScale();
  }
  function renderOutlines() {
    if (!find.hasResults() && selection.size < 2) return;
    for (const n of board.nodes) {
      const matched=find.outlined(n.id);
      if (!matched && !(selection.size > 1 && selection.has(n.id))) continue;
      const outline=document.createElement('div'); outline.className='selection-outline';
      if(matched)outline.classList.add('find-node');
      Object.assign(outline.style,{left:`${n.x*UNIT-2}px`,top:`${n.y*UNIT-2}px`,width:`${n.width*UNIT+4}px`,height:`${n.height*UNIT+4}px`}); world.append(outline);
    }
  }
  // Camera movement leaves selection membership and world bounds unchanged.
  function updateSelectionScale() {
    world.style.setProperty('--screen-px',`${1/camera.zoom}px`);
    for (const outline of world.getElementsByClassName('selection-outline')) {
      if (!outline.classList.contains('find-node')) outline.style.borderWidth = `${.6/camera.zoom}px`;
    }
  }
  function updateToolbar() { document.dispatchEvent(new CustomEvent('chalkboard:state')); }
  function setTool(kind) {
    if(gesture?.type==='draw-arrow')gesture=null;
    finishEdit();clearArrowDraft();activeTool=['text','rectangle','ellipse','diamond','arrow'].includes(kind)?kind:null;
    setSelection([]);canvas.style.cursor=activeTool?'crosshair':'';hideMenu();
  }
  function add(kind,point,dimensions) {
    const note=kind==='text';
    const node={
      id:makeID('node_'),text:'',x:point.x,y:point.y,font_size:24,
      ...(note ? {type:'text',auto_size:!dimensions} : {type:'shape',shape:kind}),
      width:dimensions?.width ?? (note?1:8),height:dimensions?.height ?? (note?1.4:5)
    };
    activeTool=null;canvas.style.cursor='';
    const result=command({op:'add',node},{selectAdded:true});
    if(note){startEdit(node.id);if(editing)editing.created=true;}
    updateToolbar();return result;
  }
  function startEdit(id) {
    const node=nodeById(id);
    if (!node || node.collapsed || !['text','shape'].includes(node.type)) return;
    find.dismiss();
    finishEdit(); setSelection([id]);
    const element=[...nodesElement.children].find(el=>el.dataset.id===id);
    const target=element.querySelector('.node-text-value');
    editing={id,original:node.text || '',target,styles:{}}; element.classList.add('editing'); target.contentEditable='true'; target.spellcheck=false;
    // Keyed nodes can enter editing repeatedly; replace handlers per session.
    const session=editing;
    element.classList.toggle('auto-size',!!node.auto_size);
    target.oninput=()=>{
      const current=nodeById(id);if(!current)return;
      if(!current.auto_size)return fitLabel(target.parentElement,current);
      Object.assign(current,measureText(target.innerText,current));
      styleNode(element,current);
      scheduleMinimap();
      target.scrollLeft=target.scrollTop=element.scrollLeft=element.scrollTop=0;
    };
    target.onblur=()=>setTimeout(()=>{if(editing===session)finishEdit();},0);
    target.onpaste=event=>{event.preventDefault();document.execCommand('insertText',false,event.clipboardData.getData('text/plain'));};
    fitLabel(target.parentElement,node);
    target.focus(); const range=document.createRange();range.selectNodeContents(target);const selectedText=getSelection();selectedText.removeAllRanges();selectedText.addRange(range);
    renderSelection();updateToolbar();
  }
  function measureText(text,node) {
    const measure=document.createElement('span'); Object.assign(measure.style,{position:'absolute',visibility:'hidden',whiteSpace:'pre',fontFamily:fontStack(node.font_family),fontSize:`${node.font_size||24}px`,lineHeight:'1.28'});
    styleText(measure,node);
    measure.textContent=text || ' ';document.body.append(measure);const rect=measure.getBoundingClientRect();measure.remove();
    const inset=2*((node.stroke_width ?? 2)+3)+4;
    return {auto_size:true,width:Math.max(.4,(rect.width+inset)/UNIT),height:Math.max(1,(rect.height+inset)/UNIT)};
  }
  function finishEdit() {
    if (!editing) return;
    const {id,original,target,styles}=editing, node=nodeById(id), text=target.innerText.replace(/\r/g,'').replace(/\n$/,'');
    editing=null;target.contentEditable='false';target.closest('.node')?.classList.remove('editing');window.getSelection()?.removeAllRanges();
    if (!node) return;
    const changes={text,...styles};
    if(node.auto_size && (text!==original || 'bold' in styles || 'italic' in styles))Object.assign(changes,measureText(text,node));
    Object.assign(node,changes);render();
    if(text!==original || Object.keys(styles).length)command({op:'update',id,changes});
  }
  const textFlags = ['bold','italic','underline','strikethrough'];
  const textFields = new Set([...textFlags,'font_family','font_size','font_color','border_color','border_style','color','fill','stroke_width','horizontal_align','vertical_align']);
  function formatTargets() {
    return editing ? [nodeById(editing.id)] : selected().filter(node=>node.type==='text'||node.type==='shape');
  }
  function toggleTextStyle(field) {
    const items = formatTargets();
    if (!items.length) return false;
    updateSelected({[field]:!items.every(node=>node[field])});
    return true;
  }
  function updateSelected(changes) {
    // Keep the contenteditable and its selection alive. Commit the styles with
    // the text so typing and formatting survive pending creation responses.
    if (editing && Object.keys(changes).every(key=>textFlags.includes(key)||key==='font_color')) {
      const node = nodeById(editing.id), target = editing.target;
      Object.assign(editing.styles,changes);
      Object.assign(node,changes);
      styleText(target,node);
      styleNode(target.closest('.node'),node);
      if ('bold' in changes || 'italic' in changes) target.oninput();
      updateToolbar();
      return;
    }
    finishEdit();
    const commands=selected().map(node=>{
      const next=Object.fromEntries(Object.entries(changes).filter(([key])=>{
        if (['head','heads','double_headed','snake','bends'].includes(key)) return node.type==='arrow';
        if (key==='rounded') return node.shape==='rectangle';
        if (key==='fill_style') return node.type==='shape';
        if (key==='fill' && changes.fill_style && changes.fill_style!=='solid') return node.type==='shape';
        if (key==='crop') return node.type==='image';
        return (node.type==='text'||node.type==='shape') && textFields.has(key);
      }));
      if(!Object.keys(next).length)return null;
      if(node.auto_size && ['font_size','font_family','bold','italic','stroke_width'].some(key=>key in next))Object.assign(next,measureText(node.text || '',{...node,...next}));
      return {op:'update',id:node.id,changes:next};
    }).filter(Boolean);
    if(commands.length)return command({op:'batch',commands});
    return Promise.resolve(null);
  }
  function showSnap(point) {
    $('arrow-snap')?.remove();
    if(!point?.lock)return;
    const marker=document.createElement('div');
    marker.id='arrow-snap';
    Object.assign(marker.style,{left:`${point.x*UNIT}px`,top:`${point.y*UNIT}px`});
    world.append(marker);
  }
  function arrowPoint(point,event) {
    const result=event.altKey?point:Arrows.snap(board.nodes,point,camera.zoom);
    showSnap(result);
    return result;
  }
  function clearArrowDraft() {
    arrowDraft?.preview?.remove();
    arrowDraft=null;
    showSnap();
  }
  function previewArrow(point,event) {
    const draft=arrowDraft,end=arrowPoint(point,event);
    const n=optimisticNode({type:'arrow',...draft.style,start:draft.start,end});
    Arrows.layout(n,new Map(board.nodes.map(n=>[n.id,n])));
    if(!draft.preview){
      draft.preview=createNode(n);
      draft.preview.removeAttribute('data-id');
      draft.preview.classList.add('creation-preview');
      world.append(draft.preview);
    }else styleNode(draft.preview,n);
    draft.preview.hidden=Math.hypot(n.start.x-end.x,n.start.y-end.y)<.01;
  }
  function editArrow(g,point,event) {
    const original=g.nodes[0],n=nodeById(original.id);
    g.changes=Arrows.ends.includes(g.part)
      ?{[g.part]:arrowPoint(point,event),bends:[]}
      :{bends:Arrows.dragSegment(original,Number(g.part),point)};
    Object.assign(n,g.changes);
    renderGeometry();
  }
  function addGraph(initial) {
    const center = worldPoint({clientX:innerWidth/2,clientY:innerHeight/2});
    Graphs.edit(null,center,initial);
  }
  function overGraphTool(event) {
    // Pointer capture keeps event.target on the dragged node.
    return $('graph-tool').contains(document.elementFromPoint(event.clientX,event.clientY));
  }
  function previewGraphDrop(g,event) {
    if (!overGraphTool(event)) {
      g.preview?.remove();
      g.preview = null;
      return;
    }
    if (!g.preview) {
      // Leave the captured element and its scroll position intact in the zoomed world.
      const card = createNode({...g.nodes[0],...collapsedSize,collapsed:true});
      card.removeAttribute('data-id');
      card.classList.add('graph-drop-preview');
      card.setAttribute('aria-hidden','true');
      document.body.append(card);
      g.preview = card;
    }
    g.preview.style.left = Math.max(0,Math.min(event.clientX+12,innerWidth-collapsedSize.width*UNIT-8))+'px';
    g.preview.style.top = event.clientY+10+'px';
  }
  // Pointer interactions use the same transforms sent to the CLI/server command path.
  canvas.addEventListener('pointerdown', event => {
    if(markdownEdit||window.Chalkboard?.interactionLocked||event.button===2)return;
    hideMenu();
    if(activeTool!=='arrow' && event.target.closest('.video-controls,.numpy-controls,.numpy-pages,.numpy-view button'))return;
    if(activeTool!=='arrow'&&event.button===0&&event.target.closest('.office-tabs button,.page-controls'))return;
    const preview=event.target.closest('.file-preview,.office-tabs');
    if(activeTool!=='arrow'&&preview){const rect=preview.getBoundingClientRect(),vertical=preview.scrollHeight>preview.clientHeight&&event.clientX>=rect.right-Math.max(8,(preview.offsetWidth-preview.clientWidth)*camera.zoom),horizontal=preview.scrollWidth>preview.clientWidth&&event.clientY>=rect.bottom-Math.max(8,(preview.offsetHeight-preview.clientHeight)*camera.zoom);if(vertical||horizontal)return;}
    const nodeElement=event.target.closest('.node'), node=nodeElement&&nodeById(nodeElement.dataset.id);
    if(!activeTool&&!spaceHeld&&event.button===0&&nodeElement?.metrics){
      if(event.target.closest('button,input,label'))return;
      if(!event.shiftKey&&nodeElement.metrics.beginZoom(event))return;
    }
    if(editing&&node?.id===editing.id)return;
    finishEdit();
    event.preventDefault();window.getSelection()?.removeAllRanges();canvas.focus({preventScroll:true});
    const point=worldPoint(event), handle=event.target.closest('.resize-handle,.resize-edge');
    if(activeTool==='arrow' && event.button===0 && !spaceHeld){
      gesture={type:'draw-arrow',start:point,second:!!arrowDraft};
      if(!arrowDraft){
        const style=Arrows.style(nodeById(pickedArrow)??board.arrow_style??{});
        arrowDraft={start:arrowPoint(point,event),style};
      }
    }else if(event.target.matches('.arrow-handle')&&event.button===0){
      gesture={type:'edit-arrow',part:event.target.dataset.arrow,start:point,nodes:structuredClone(selected())};
    }else if(activeTool&&!spaceHeld&&event.button===0){gesture={type:'create',tool:activeTool,start:point,screen:{x:event.clientX,y:event.clientY},moved:false,preview:null};}
    else if(handle){event.preventDefault();gesture={type:'resize',corner:handle.dataset.corner,start:point,bounds:bounds(),nodes:structuredClone(selected()),moved:false};}
    else if(event.button===1||spaceHeld){event.preventDefault();gesture={type:'pan',start:{x:event.clientX,y:event.clientY},camera:{...camera},moved:false};canvas.classList.add('panning');}
    else if(event.button===0&&node){
      if(event.shiftKey){const next=new Set(selection);if(next.has(node.id)){for(const id of expandGroups([node.id]))next.delete(id);}else next.add(node.id);setSelection(next);}
      else if(!selection.has(node.id))setSelection([node.id]);
      gesture={type:'move',start:point,video:event.shiftKey?null:nodeElement.querySelector('video'),nodes:structuredClone(selected()),moved:false};
      if(selection.size===1 && selection.has(node.id))gesture.graph=Graphs.link(node);
    }else if(event.button===0){
      if(!event.shiftKey)setSelection([]);
      gesture={type:'marquee',start:point,screen:{x:event.clientX,y:event.clientY},initial:new Set(selection),moved:false};
    }
    if(gesture){(nodeElement && nodeElement.isConnected && !handle ? nodeElement : canvas).setPointerCapture(event.pointerId);if(event.target===canvas)canvas.focus();}
  });
  canvas.addEventListener('pointermove',event=>{
    if(!gesture){
      if(arrowDraft)previewArrow(worldPoint(event),event);
      else if(activeTool==='arrow')arrowPoint(worldPoint(event),event);
      return;
    }
    const point=worldPoint(event),g=gesture;
    if(g.type==='pan'){camera.x=g.camera.x+event.clientX-g.start.x;camera.y=g.camera.y+event.clientY-g.start.y;scheduleCamera();return;}
    const dx=point.x-g.start.x,dy=point.y-g.start.y;
    if(Math.hypot(dx,dy)*UNIT*camera.zoom>3)g.moved=true;
    if(!g.moved)return;
    if(g.type==='draw-arrow'){
      previewArrow(point,event);
    }else if(g.type==='edit-arrow')editArrow(g,point,event);
    else if(g.type==='move'){
      if(g.graph)previewGraphDrop(g,event);
      for(const old of g.nodes){
        const node=nodeById(old.id);
        if(old.type==='arrow'){
          Object.assign(node,structuredClone(old));
          const box={x:old.x+dx,y:old.y+dy};
          (g.transforms??=new Map()).set(old.id,box);
          Arrows.transform(node,box);
        }else{node.x=old.x+dx;node.y=old.y+dy;}
      }
      renderGeometry();
    }
    else if(g.type==='resize'){
      const b=g.bounds,west=g.corner.includes('w'),east=g.corner.includes('e'),north=g.corner.includes('n'),south=g.corner.includes('s');
      const anchor={x:west?b.x+b.width:b.x,y:north?b.y+b.height:b.y};
      let sx=west?Math.max(.02,(b.width-dx)/b.width):east?Math.max(.02,(b.width+dx)/b.width):1;
      let sy=north?Math.max(.02,(b.height-dy)/b.height):south?Math.max(.02,(b.height+dy)/b.height):1;
      if(g.nodes.every(scalesProportionally)){const scale=Math.max(.02,((west?-b.width:b.width)*(west?-b.width+dx:b.width+dx)+(north?-b.height:b.height)*(north?-b.height+dy:b.height+dy))/(b.width*b.width+b.height*b.height));sx=sy=scale;}
      for(const old of g.nodes){
        const node=nodeById(old.id);node.x=anchor.x+(old.x-anchor.x)*sx;node.y=anchor.y+(old.y-anchor.y)*sy;
        if(old.type==='arrow'){
          const box={x:node.x,y:node.y,width:Math.max(.01,old.width*sx),height:Math.max(.01,old.height*sy)};
          Object.assign(node,structuredClone(old));
          (g.transforms??=new Map()).set(old.id,box);
          Arrows.transform(node,box);
        }else if(scalesProportionally(old)){const ratio=Math.min(sx,sy);node.width=old.width*ratio;node.height=old.height*ratio;
          if(west)node.x+=old.width*sx-node.width;if(north)node.y+=old.height*sy-node.height;
        }else{
          applyNodeChanges(node,{width:Math.max(.05,old.width*sx),height:Math.max(.05,old.height*sy)},old);
        }
      }
      renderGeometry();updateToolbar();
    }else if(g.type==='marquee'||g.type==='create'){
      const x=Math.min(g.start.x,point.x),y=Math.min(g.start.y,point.y),right=Math.max(g.start.x,point.x),bottom=Math.max(g.start.y,point.y);
      if(g.type==='create' && g.tool!=='text'){
        const value=optimisticNode({type:'shape',shape:g.tool,x,y,width:Math.max(.05,right-x),height:Math.max(.05,bottom-y)});
        if(!g.preview){g.preview=createNode(value);g.preview.removeAttribute('data-id');g.preview.classList.add('creation-preview');g.preview.style.pointerEvents='none';world.append(g.preview);}
        styleNode(g.preview,value);
      }else{
        const left=Math.min(g.screen.x,event.clientX),top=Math.min(g.screen.y,event.clientY);
        Object.assign($('marquee').style,{left:`${left}px`,top:`${top}px`,width:`${Math.abs(event.clientX-g.screen.x)}px`,height:`${Math.abs(event.clientY-g.screen.y)}px`});$('marquee').hidden=false;
        if(g.type==='marquee')setSelection(new Set([...g.initial,...board.nodes.filter(n=>n.x>=x&&n.y>=y&&n.x+n.width<=right&&n.y+n.height<=bottom).map(n=>n.id)]));
      }
    }
  });
  function endGesture(event,cancel=false){
    if(!gesture)return;const g=gesture;gesture=null;if(g.preview)g.preview.remove();canvas.classList.remove('panning');$('marquee').hidden=true;
    if(g.type==='pan'){flushCamera();return;}
    if(g.type==='draw-arrow'){
      if(cancel){setTool(null);return;}
      // A click leaves the draft attached to the pointer. A second
      // click or a continuous drag completes one undoable placement.
      if(!g.second && !g.moved)return;
      const {start,style}=arrowDraft,end=arrowPoint(worldPoint(event),event);
      if(Math.hypot(start.x-end.x,start.y-end.y)<.01)return;
      setTool(null);
      command({op:'add',node:{type:'arrow',...style,start,end}},{selectAdded:true});
      return;
    }
    if(g.type==='edit-arrow'&&!cancel){
      if(g.moved){
        editArrow(g,worldPoint(event),event);
        const n=nodeById(g.nodes[0].id);
        if(Arrows.ends.includes(g.part) && Math.hypot(n.start.x-n.end.x,n.start.y-n.end.y)<.01){
          Object.assign(n,g.nodes[0]);renderGeometry();
        }else command({op:'update',id:n.id,changes:g.changes});
      }
      showSnap();return;
    }
    showSnap();
    if(g.type==='create'){
      if(cancel){setTool(null);return;}
      if(!g.moved){add(g.tool,g.start);return;}
      const end=worldPoint(event);
      const point={x:Math.min(g.start.x,end.x),y:Math.min(g.start.y,end.y)};
      let width=Math.abs(end.x-g.start.x),height=Math.abs(end.y-g.start.y);
      // A horizontal drag sets just the width. Leave room for a line of type
      // when the narrow axis would otherwise disappear under the padding.
      if(g.tool==='text'){
        if(width<.5)width=1;
        if(height<.5)height=1.75;
      }
      add(g.tool,point,{width:Math.max(.2,width),height:Math.max(.2,height)});
      return;
    }
    const linkGraph = !cancel && g.moved && g.graph && overGraphTool(event);
    if((cancel || linkGraph) && g.nodes){
      for(const old of g.nodes)Object.assign(nodeById(old.id),old);
      renderGeometry();updateToolbar();
      if(linkGraph)addGraph(g.graph);
      return;
    }
    if(!cancel && !g.moved && g.video)togglePlayback(g.video);
    if(g.moved&&['move','resize'].includes(g.type)){
      const nodes=g.nodes.map(old=>{
        const {id,x,y,width,height}=nodeById(old.id);
        if(old.type==='arrow'){
          // The final bounds can include a reroute. Commit the original
          // transform of the free endpoints, leaving locks to their targets.
          Object.assign(nodeById(id),old);
          return {id,...g.transforms.get(id)};
        }
        if(g.type==='move')return {id,x,y};
        // The server may know the photo ratio before the browser finishes loading.
        if(old.type==='image' && old._entry && !old._entry.imageSize)return {id,x,y,width};
        return {id,x,y,width,height};
      });
      command({op:'transform',nodes});
    }
    if(g.moved)render();else renderSelection();
  }
  for (const type of ['selectstart', 'dragstart']) canvas.addEventListener(type,event=>{
    if(markdownEdit)return;
    if(!editing || !event.target.closest('[contenteditable="true"]'))event.preventDefault();
  });
  canvas.addEventListener('pointerup',endGesture);canvas.addEventListener('pointercancel',event=>endGesture(event,true));
  async function openFolder(node) {
    // The user may open a folder before the next idle board poll.
    try {
      const source = node.source.pending ? node.source : await api('/api/source-info?id=' + encodeURIComponent(node.id));
      if (!source.exists) return toast(`${source.name} can’t be found.`);
      document.dispatchEvent(new CustomEvent('chalkboard:open-files',{detail:{path:source.path,folderContents:true}}));
    } catch (error) { toast(error.message); }
  }
  canvas.addEventListener('dblclick',event=>{if(markdownEdit)return;event.preventDefault();if(window.Chalkboard?.interactionLocked)return;const el=event.target.closest('.node');if(!el)return;const n=nodeById(el.dataset.id);if(!n)return;if(el.metrics)return el.metrics.choose();if(n.type==='graph')return Graphs.edit(n);if(isMarkdown(n))return startMarkdown(n,event);if(n.type==='folder')openFolder(n);else startEdit(n.id);});
  $('zoom-controls').addEventListener('mousedown',event=>{
    if(editing)event.preventDefault(); // Keep the caret in the active board label.
  });
  canvas.addEventListener('wheel',event=>{
    if(markdownEdit)return;
    if(event.ctrlKey||event.metaKey){
      event.preventDefault();
      zoomAt(Math.exp(-event.deltaY*.008),event.clientX,event.clientY,true);
      return;
    }
    if(editing)return;
    const preview=window.Chalkboard?.interactionLocked?null:event.target.closest('.file-preview,.office-tabs,.metric-legend,.numpy-controls,.numpy-pages');
    if(preview){
      // Trackpads often report small deltas on both axes. Route the gesture
      // according to its dominant axis, including at that scrollbar's limit.
      const vertical=Math.abs(event.deltaY)>=Math.abs(event.deltaX);
      const overflows=vertical?preview.scrollHeight>preview.clientHeight:preview.scrollWidth>preview.clientWidth;
      if(overflows)return;
    }
    event.preventDefault();
    camera.x -= event.deltaX;
    camera.y -= event.deltaY;
    scheduleCamera();
  },{passive:false});
  function hideMenu(){$('menu').hidden=true;}
  // Keep screen coordinates so pan and zoom under a stationary pointer work.
  for(const type of ['pointermove','pointerdown','pointerup']){
    document.addEventListener(type,event=>{
      pointer={clientX:event.clientX,clientY:event.clientY,altKey:event.altKey};
    },true);
  }
  function copySelection(){
    const nodes=selected();
    if(!nodes.length)return;
    nodeClipboard=structuredClone({
      nodes,
      views:nodes.map(n=>({sheet:activeWorksheets.get(n.id),offset:previewOffsets.get(n.id)})),
    });
    hideMenu();
  }
  function pasteSelection(point){
    if(!nodeClipboard)return;
    const {nodes,views}=nodeClipboard;
    const ids=nodes.map(()=>makeID('node_'));
    views.forEach(({sheet,offset},i)=>{
      if(sheet!==undefined)activeWorksheets.set(ids[i],sheet);
      if(offset)previewOffsets.set(ids[i],offset);
    });
    setTool(null);
    canvas.focus({preventScroll:true});
    command({op:'paste',nodes,ids,x:point.x,y:point.y},{selectAdded:true});
  }
  function showMenu(x,y){
    const menu=$('menu');
    menu.hidden=false;
    const rect=menu.getBoundingClientRect();
    menu.style.left=`${Math.max(8,Math.min(x,innerWidth-rect.width-8))}px`;
    menu.style.top=`${Math.max(8,Math.min(y,innerHeight-rect.height-8))}px`;
  }
  function menuAction(label,action,{danger=false,disabled=false}={}){const button=document.createElement('button');button.textContent=label;button.disabled=disabled;button.setAttribute('role','menuitem');if(danger)button.classList.add('danger');button.onclick=()=>{hideMenu();action();};$('menu').append(button);}
  function countLabel(action,items){return selection.size===1?`${action} node`:`${action} ${items.length===selection.size?'all':`${items.length} of ${selection.size}`} nodes`;}
  function openMenu(x,y){
    if(window.Chalkboard?.interactionLocked)return;
    finishEdit();if(!selection.size)return;
    const menu=$('menu');menu.replaceChildren();
    const items=selected(),collapse=items.filter(n=>n.source&&!n.collapsed),expand=items.filter(canExpand);
    menuAction(items.length===1?'Copy':`Copy ${items.length} nodes`,copySelection);
    if(collapse.length)menuAction(countLabel('Collapse',collapse),()=>command({op:'collapse',ids:collapse.map(n=>n.id)}));
    if(expand.length)menuAction(countLabel('Expand',expand),()=>command({op:'expand',ids:expand.map(n=>n.id)}));
    if(canCrop(items))menuAction('Crop image',()=>window.Chalkboard.openCrop?.());
    if(items.length===1&&['pdf','powerpoint'].includes(items[0].type)&&!items[0].collapsed&&!sourceMissing(items[0])){
      const node=items[0], slides=node.type==='powerpoint';
      const field=slides?'powerpoint_view':'pdf_view', unit=slides?'slide':'page';
      const view=node[field]==='scroll'?unit:'scroll';
      menuAction(`View ${slides?'PowerPoint':'PDF'} in ${view} view`,()=>{
        const number=nodesElement.querySelector(`[data-id="${node.id}"]`)?.documentView?.currentPage() ?? node[unit];
        command({op:'update',id:node.id,changes:{[field]:view,[unit]:number}});
      });
    }
    if(items.length>1)menuAction('Group nodes',()=>command({op:'group',ids:items.map(n=>n.id)}));
    if(items.some(n=>n.group_id))menuAction('Ungroup nodes',()=>command({op:'ungroup',ids:items.map(n=>n.id)}));
    if(items.length===1&&items[0].type==='folder')menuAction('View folder contents',()=>openFolder(items[0]));
    for(const [label,direction] of [['Bring forward','up'],['Send backward','down'],['Bring to front','front'],['Send to back','back']])menuAction(label,()=>command({op:'reorder',ids:items.map(n=>n.id),direction}));
    const line=document.createElement('hr');menu.append(line);
    menuAction(`Remove ${items.length===1?'node':`${items.length} nodes`}`,()=>command({op:'remove',ids:items.map(n=>n.id)}),{danger:true});
    showMenu(x,y);
  }
  function toggleMenu(x,y){if(!$('menu').hidden)hideMenu();else openMenu(x,y);}
  canvas.addEventListener('contextmenu',event=>{
    if(markdownEdit||event.target.closest('[contenteditable="true"],input,textarea'))return;
    event.preventDefault();
    if(window.Chalkboard?.interactionLocked)return;
    if(arrowDraft){setTool(null);return;}
    const el=event.target.closest('.node');
    if(el){
      if(!selection.has(el.dataset.id))setSelection([el.dataset.id]);
      openMenu(event.clientX,event.clientY);
    }else{
      finishEdit();
      const point=worldPoint(event);
      $('menu').replaceChildren();
      menuAction('Paste',()=>pasteSelection(point),{disabled:!nodeClipboard});
      showMenu(event.clientX,event.clientY);
    }
  });
  document.addEventListener('pointerdown',event=>{if(!$('menu').contains(event.target)&&!event.target.closest('#more'))hideMenu();});
  function addPaths(paths,point){
    if(!paths.length)return Promise.resolve(null);
    const center=point||worldPoint({clientX:innerWidth/2,clientY:innerHeight/2});
    const commands=paths.map((entry,i)=>{
      entry=typeof entry==='string'?{path:entry}:entry;
      const x = center.x + (i%3)*2, y = center.y + Math.floor(i/3)*2;
      return {op:'add', node:{file:entry.path, x, y, _entry:entry}};
    });
    return command({op:'batch',commands},{selectAdded:true});
  }
  function beginFileDrag(entry,event){
    finishEdit();setTool(null);
    // Keep measured dimensions with this drag through drop and queued redraws.
    entry={...entry};
    const point=worldPoint(event),value={...fileSpec(entry,point),_entry:entry},element=createNode(value);
    element.metrics?.show(value);
    element.documentView?.show(value.slide??value.page);
    element.removeAttribute('data-id');element.classList.add('file-drag-preview');
    Object.assign(element.style,{pointerEvents:'none',opacity:'.85',zIndex:'100'});world.append(element);
    let finished=false;
    const move=event=>{if(finished)return;const point=worldPoint(event);value.x=point.x;value.y=point.y;styleNode(element,value);};
    return {move,drop:event=>{if(finished)return Promise.resolve(null);move(event);finished=true;destroyPreview(element);element.remove();return command({op:'add',node:{id:value.id,file:entry.path,x:value.x,y:value.y,_entry:entry}},{selectAdded:true});},cancel:()=>{finished=true;destroyPreview(element);element.remove();}};
  }
  canvas.addEventListener('dragover',event=>{event.preventDefault();event.dataTransfer.dropEffect='link';});
  canvas.addEventListener('drop',event=>{
    event.preventDefault();const raw=event.dataTransfer.getData('text/uri-list')||event.dataTransfer.getData('text/plain');
    if(!raw||event.dataTransfer.files.length){toast('Use the folder button to choose files on the machine running Chalkboard.');return;}
    const paths=raw.split(/\r?\n/).filter(line=>line.trim()&&!line.startsWith('#')).map(line=>{if(line.startsWith('file://')){try{return decodeURIComponent(new URL(line).pathname);}catch(_){return '';}}return line.trim();}).filter(Boolean);
    addPaths(paths,worldPoint(event));
  });
  document.addEventListener('keydown',event=>{
    const target=event.target,formTarget=target.matches('input,textarea,select,[role=combobox]')||target.isContentEditable;
    if(event.isComposing||target.closest('#find-panel')||window.Chalkboard?.interactionLocked)return;
    if ((event.metaKey||event.ctrlKey) && !event.altKey && !event.shiftKey &&
        (editing || !formTarget) && !markdownEdit && !document.querySelector('dialog[open]')) {
      const key=event.key.toLowerCase();
      if ((key==='b'||key==='i') && toggleTextStyle(key==='b'?'bold':'italic')) {
        event.preventDefault();
        return;
      }
    }
    if(editing){if(event.key==='Escape'||(event.key==='Enter'&&!event.shiftKey&&nodeById(editing.id)?.type==='text')){event.preventDefault();const cancel=event.key==='Escape'&&editing.created&&journal.some(entry=>entry.change.op==='add'&&entry.change.node.id===editing.id),id=editing.id;if(cancel){editing=null;command({op:'remove',ids:[id]});}else finishEdit();canvas.focus();}return;}
    if(formTarget||markdownEdit||document.querySelector('dialog[open]'))return;
    if(!gesture&&(event.metaKey||event.ctrlKey)&&!event.altKey&&!event.shiftKey){
      const key=event.key.toLowerCase();
      if(key==='c'&&selection.size){event.preventDefault();copySelection();return;}
      if(key==='v'&&nodeClipboard){
        event.preventDefault();
        pasteSelection(worldPoint(pointer||{clientX:innerWidth/2,clientY:innerHeight/2}));
        return;
      }
    }
    if(!gesture&&!event.altKey&&!event.metaKey&&!event.ctrlKey&&['PageUp','PageDown'].includes(event.key)){
      const node=selection.size===1 && selected()[0];
      const deck=target.closest('.node.powerpoint') || (node?.type==='powerpoint' &&
        nodesElement.querySelector(`[data-id="${node.id}"]`));
      if(deck?.documentView){event.preventDefault();deck.documentView.step(event.key==='PageDown'?1:-1);return;}
    }
    if(target.closest('.video-controls,.office-tabs,.pdf-controls,.numpy-controls,.numpy-pages,.numpy-view button'))return;
    if(target.closest('.powerpoint-controls')&&!(event.metaKey||event.ctrlKey))return;
    if(target.closest('.metric-card button,#minimap-toggle')&&(event.key==='Enter'||event.code==='Space'))return;
    if(target.closest('.style-tool,.style-panel') && (event.key==='Enter'||event.code==='Space'))return;
    if(event.key==='Enter'&&selection.size===1){
      const node=selected()[0];
      if(node?.type==='shape'||node?.type==='text'){
        event.preventDefault();
        startEdit(node.id);
        return;
      }
    }
    if(event.key==='Escape'){
      nodesElement.querySelectorAll('.node').forEach(el=>el.metrics?.cancelZoom());
      setTool(null);
      if(gesture)endGesture(event,true);
      canvas.focus({preventScroll:true});
      return;
    }
    if(event.code==='Space'){event.preventDefault();spaceHeld=true;canvas.style.cursor='grab';return;}
    if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==='z'){event.preventDefault();command({op:event.shiftKey?'redo':'undo'});return;}
    if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==='a'){event.preventDefault();setSelection(board.nodes.map(n=>n.id));return;}
    if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==='g'&&selection.size){event.preventDefault();command({op:event.shiftKey?'ungroup':'group',ids:[...selection]});return;}
    if((event.key==='Backspace'||event.key==='Delete')&&selection.size){event.preventDefault();command({op:'remove',ids:[...selection]});return;}
    if(event.metaKey||event.ctrlKey||event.altKey)return;
    const key=event.key.toLowerCase();if(key==='t')setTool('text');else if(key==='r')setTool('rectangle');else if(key==='o')setTool('ellipse');else if(key==='d')setTool('diamond');else if(key==='a')setTool('arrow');else if(key==='f'){fit();renderSelection();}
    else if(event.key.startsWith('Arrow')&&selection.size){event.preventDefault();const delta=event.shiftKey?1:.1;const dx=event.key==='ArrowLeft'?-delta:event.key==='ArrowRight'?delta:0,dy=event.key==='ArrowUp'?-delta:event.key==='ArrowDown'?delta:0;const nodes=selected().map(n=>({id:n.id,x:n.x+dx,y:n.y+dy}));command({op:'transform',nodes});}
  });
  document.addEventListener('keyup',event=>{if(event.code==='Space'){spaceHeld=false;canvas.style.cursor=activeTool?'crosshair':'';}});
  window.addEventListener('blur',()=>{spaceHeld=false;canvas.style.cursor=activeTool?'crosshair':'';});
  window.addEventListener('resize',view);
  window.addEventListener('resize',scheduleMinimap);
  window.addEventListener('beforeunload',event=>{if(pending||editing||markdownEdit){event.preventDefault();event.returnValue='';}});
  setInterval(async()=>{
    if(pending||gesture||arrowDraft||editing||markdownEdit||polling||document.querySelector('dialog[open]'))return;
    polling=true;
    try{
      const next=await api('/api/board');
      if(!pending&&!gesture&&!arrowDraft&&!editing&&!markdownEdit){
        const sourceChanged=JSON.stringify(next.nodes.map(n=>[n.source,n.graph?.file,n.csv_version]))!==JSON.stringify(board.nodes.map(n=>[n.source,n.graph?.file,n.csv_version]));
        if(next.revision!==revision||sourceChanged||awaitingSources)adopt(next);if(!saveError)saveState('Saved');
      }
    }catch(_){saveState('Disconnected',true);}finally{polling=false;}
  },2000);
  window.Chalkboard={find:find.api,getState:()=>({board,selection:[...selection],editing:editing?.id || markdownEdit?.node.id,activeTool,pending}),selected,formatTargets,toggleTextStyle,setTool,updateSelected,command,finishEdit,api,apiURL,sourceURL,fileIcon,canCrop,toast,addPaths,beginFileDrag,setSelection,openMenu,toggleMenu,zoomAt,resetZoom:()=>zoomAt(1/camera.zoom),fit};
  $('graph-tool').onclick=()=>addGraph();
  view();initialLoad=loadBoard();
})();
