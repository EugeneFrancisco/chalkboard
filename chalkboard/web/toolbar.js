'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const board = window.Chalkboard;
  if (!board) return;
  let styleTrigger = null, stylePanel = null;
  let pickerAnchor = null, pickerRequest = 0, crop = null, pickerDrag = null, suspendedCloses = 0, suppressPickerClick = false;
  const clamp = (number, lower, upper) => Math.max(lower, Math.min(upper, number));

  function closeStyles() {
    if (!stylePanel) return;
    stylePanel.hidden = true;
    styleTrigger.setAttribute('aria-expanded','false');
    styleTrigger = stylePanel = null;
  }
  function positionStyles() {
    if (!stylePanel) return;
    const rect = styleTrigger.getBoundingClientRect();
    const width = stylePanel.offsetWidth;
    const top = Math.min(innerHeight-60, $('toolbar').getBoundingClientRect().bottom+6);
    stylePanel.style.left = `${clamp(rect.left + rect.width/2 - width/2,8,innerWidth-width-8)}px`;
    stylePanel.style.top = `${top}px`;
    stylePanel.style.maxHeight = `${innerHeight-top-8}px`;
  }
  const styleValues = {
    font_color: node => node.font_color || node.color || Design.colors.ink,
    border_color: node => node.border_color || (node.type==='text' ? 'transparent' : node.color || Design.colors.ink),
    fill: node => node.fill || (node.type==='text' ? 'transparent' : Design.colors.white),
    border_style: node => node.border_style || 'solid',
    rounded: node => !!node.rounded
  };
  function refreshStyles(items) {
    const first = items[0], font = $('font-color-button'), shape = $('shape-style-button');
    font.style.setProperty('--tool-color',styleValues.font_color(first));
    font.classList.toggle('is-mixed',items.some(node=>styleValues.font_color(node)!==styleValues.font_color(first)));
    shape.classList.toggle('is-mixed',items.some(node=>node.shape!==first.shape ||
      ['border_color','fill','border_style','rounded'].some(field=>styleValues[field](node)!==styleValues[field](first))));
    const svg = shape.querySelector('svg');
    // Keep a legible short side for extreme aspect ratios, in either direction.
    const size = svg.viewBox.baseVal.width;
    const ratio = clamp(first.width/first.height,1/3,3);
    const width = Math.round(size*Math.min(1,ratio)), height = Math.round(size*Math.min(1,1/ratio));
    Design.drawShape(svg,first,width,height,size);
    const borderless = first.stroke_width===0 || styleValues.border_color(first)==='transparent';
    shape.classList.toggle('empty-frame', borderless && styleValues.fill(first)==='transparent');
    if (!stylePanel) return;
    for (const group of stylePanel.querySelectorAll('[data-field]')) {
      const field = group.dataset.field;
      const targets = field==='rounded' ? items.filter(node=>node.shape==='rectangle') : items;
      group.hidden = !targets.length;
      for (const button of group.children) {
        const active = targets.every(node=>String(styleValues[field](node))===button.dataset.value);
        button.setAttribute('aria-pressed',String(active));
      }
    }
    for (const button of stylePanel.querySelectorAll('[data-format]')) {
      const count = items.filter(node=>node[button.dataset.format]).length;
      button.setAttribute('aria-pressed',count===items.length ? 'true' : count ? 'mixed' : 'false');
    }
  }
  for (const group of document.querySelectorAll('.style-panel .palette')) {
    const field = group.dataset.field;
    const colors = Design.palette.map(({name,value,fill})=>({name,value:field==='fill'?fill:value}));
    if (field!=='font_color') colors.push({name:field==='fill'?'Transparent':'No border',value:'transparent'});
    for (const {name,value} of colors) {
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.value = value;
      button.title = name;
      button.setAttribute('aria-label',name);
      button.style.setProperty('--swatch-color',value);
      group.append(button);
    }
  }
  for (const button of document.querySelectorAll('.style-panel [data-value]')) {
    const field = button.parentElement.dataset.field;
    button.onclick = ()=>board.updateSelected({[field]:field==='rounded' ? button.dataset.value==='true' : button.dataset.value});
  }
  for (const button of document.querySelectorAll('[data-format]')) {
    button.onclick = ()=>board.toggleTextStyle(button.dataset.format);
  }
  // Pointer choices keep keyboard input on the board or in the active label.
  for (const element of document.querySelectorAll('.style-tool,.style-panel')) {
    element.onmousedown = event=>{
      event.preventDefault();
      if (!stylePanel && !board.getState().editing) $('canvas').focus({preventScroll:true});
    };
  }
  for (const trigger of document.querySelectorAll('.style-tool')) {
    trigger.onclick = event=>{
      if (trigger===styleTrigger) return closeStyles();
      closeStyles();
      if (trigger===$('shape-style-button') && board.getState().editing) { board.finishEdit(); $('canvas').focus(); }
      styleTrigger = trigger;
      stylePanel = $(trigger.getAttribute('aria-controls'));
      stylePanel.hidden = false;
      trigger.setAttribute('aria-expanded','true');
      refreshStyles(board.formatTargets());
      positionStyles();
      if (event.detail===0) stylePanel.querySelector('button').focus();
    };
  }
  function refresh() {
    const state = board.getState(), items = board.selected(), texts = board.formatTargets();
    $('history').hidden = !!state.editing || !!crop;
    $('undo').disabled = !state.board.can_undo || !!state.pending;
    $('redo').disabled = !state.board.can_redo || !!state.pending;
    document.querySelectorAll('[data-add]').forEach(button => {
      const active = button.dataset.add === state.activeTool;
      button.classList.toggle('active',active); button.setAttribute('aria-pressed',String(active));
    });
    $('context-divider').hidden = !items.length;
    $('more').hidden = !items.length;
    $('collapse').hidden = !items.some(node => node.source && !node.collapsed);
    $('text-controls').hidden = !texts.length;
    $('image-controls').hidden = !board.canCrop(items);
    $('crop-actions').hidden=!crop;
    $('crop-image').hidden=!!crop;
    for(const id of ['fit','file-tool','more','collapse'])$(id).disabled=!!crop;
    for(const button of document.querySelectorAll('[data-add]'))button.disabled=!!crop;
    if(crop)drawCrop();
    if (!texts.length) closeStyles();
    else {
      const first = texts[0];
      $('font-family').value = first.font_family || 'Helvetica';
      Design.sync($('font-family'));
      if (document.activeElement !== $('font-size')) $('font-size').value = first.font_size || 24;
      refreshStyles(texts);
      for (const button of document.querySelectorAll('[data-horizontal-align]')) {
        const active = texts.every(node => (node.horizontal_align || (node.type === 'shape' ? 'center' : 'left')) === button.dataset.horizontalAlign);
        button.classList.toggle('active',active); button.setAttribute('aria-pressed',String(active));
      }
      for (const button of document.querySelectorAll('[data-vertical-align]')) {
        const active = texts.every(node => (node.vertical_align || (node.type === 'shape' ? 'middle' : 'top')) === button.dataset.verticalAlign);
        button.classList.toggle('active',active); button.setAttribute('aria-pressed',String(active));
      }
    }
    positionStyles();
  }
  document.addEventListener('chalkboard:state',refresh);
  document.querySelectorAll('[data-add]').forEach(button => {
    button.onclick = () => { closeStyles(); const tool = button.dataset.add; board.setTool(board.getState().activeTool === tool ? null : tool); };
  });
  $('undo').onclick = () => { board.finishEdit(); board.command({op:'undo'}); };
  $('redo').onclick = () => { board.finishEdit(); board.command({op:'redo'}); };
  $('collapse').onclick = () => { board.finishEdit(); const ids = board.selected().filter(node => node.source&&!node.collapsed).map(node=>node.id); if(ids.length) board.command({op:'collapse',ids}); };
  $('more').onclick = () => { const rect=$('more').getBoundingClientRect(); board.toggleMenu(rect.left,rect.bottom+8); };
  $('font-family').onchange = () => board.updateSelected({font_family:$('font-family').value});
  $('font-size').onchange = () => {
    const value=Number($('font-size').value);
    if(Number.isFinite(value)&&value>=1&&value<=10000) board.updateSelected({font_size:value});
    else { board.toast('Choose a font size between 1 and 10,000.'); refresh(); }
  };
  $('font-size').addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();$('font-size').blur();}});
  for (const button of document.querySelectorAll('[data-horizontal-align]')) button.onclick=()=>board.updateSelected({horizontal_align:button.dataset.horizontalAlign});
  for (const button of document.querySelectorAll('[data-vertical-align]')) button.onclick=()=>board.updateSelected({vertical_align:button.dataset.verticalAlign});
  $('zoom-in').onclick = () => board.zoomAt(1.2);
  $('zoom-out').onclick = () => board.zoomAt(1/1.2);
  $('zoom-level').onclick = () => board.resetZoom();
  $('fit').onclick = () => board.fit();
  $('board-name').onclick = () => {
    board.finishEdit(); closeStyles();
    const current=board.getState().board;
    $('description-name').textContent=current.name;
    $('description').value=current.description||'';
    Design.openDialog($('description-dialog'));
  };
  $('save-description').onclick = event => { event.preventDefault(); const description=$('description').value; $('description-dialog').close(); board.command({op:'describe',description}); };

  const fileList = $('file-list');
  const folderDoubleClickMs = 200;
  const folderContents = path => board.api(`/api/files?path=${encodeURIComponent(path)}`);
  const selectedRows = () => fileList.querySelectorAll('.file-row[aria-selected=true]');

  function pickerStatus(container, message) {
    const status = document.createElement('div');
    status.className = 'empty-folder';
    status.textContent = message;
    container.replaceChildren(status);
  }
  function updatePickerSelection() {
    const count = selectedRows().length;
    $('add-files').disabled = !count;
    $('add-files').textContent = count > 1 ? `Add selected (${count})` : 'Add selected';
  }
  function selectRow(row, event) {
    const additive = event.metaKey || event.ctrlKey;
    if (!additive) {
      for (const selected of selectedRows()) selected.setAttribute('aria-selected', 'false');
    }
    if (event.shiftKey && pickerAnchor?.isConnected) {
      // Expansion changes row indices. Resolve the range in visible order.
      const rows = [...fileList.querySelectorAll('.file-row')];
      const start = rows.indexOf(pickerAnchor), end = rows.indexOf(row);
      for (const item of rows.slice(Math.min(start, end), Math.max(start, end) + 1)) {
        item.setAttribute('aria-selected', 'true');
      }
    } else {
      row.setAttribute('aria-selected', String(!additive || row.getAttribute('aria-selected') !== 'true'));
      pickerAnchor = row;
    }
    updatePickerSelection();
  }

  function renderEntries(container, data, depth = 0, parent = null) {
    container.replaceChildren();
    if (!data.entries.length) pickerStatus(container, 'This folder is empty.');
    for (const [index, entry] of data.entries.entries()) {
      container.append(pickerRow(entry, index, data.entries.length, depth, parent));
    }
    if (data.truncated) {
      const note = document.createElement('div');
      note.className = 'picker-overflow';
      note.textContent = 'Showing the first 2,000 items.';
      container.append(note);
    }
  }

  function pickerRow(entry, index, size, depth, parent) {
    const row = document.createElement('div');
    row.className = 'file-row';
    row.fileEntry = entry;
    row.dataset.path = entry.path;
    row.dataset.directory = String(entry.directory);
    row.setAttribute('role', 'treeitem');
    row.setAttribute('aria-level', depth + 1);
    row.setAttribute('aria-posinset', index + 1);
    row.setAttribute('aria-setsize', size);
    row.setAttribute('aria-selected', 'false');
    row.tabIndex = depth === 0 && index === 0 ? 0 : -1;
    row.onfocus = () => {
      const previous = fileList.querySelector('.file-row[tabindex="0"]');
      if (previous) previous.tabIndex = -1;
      row.tabIndex = 0;
    };
    if (entry.directory) {
      row.setAttribute('aria-expanded', 'false');
      row.innerHTML = '<svg class="file-disclosure" aria-hidden="true" viewBox="0 0 16 16"><path d="m6 3.5 4.5 4.5L6 12.5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    }
    const image = document.createElement('img');
    image.className = 'file-row-icon';
    image.src = board.fileIcon(entry.name, entry.directory ? 'folder' : 'file');
    image.alt = '';
    image.draggable = false;
    const label = document.createElement('span');
    label.className = 'file-row-name';
    label.textContent = entry.name;
    row.append(image, label);

    // Keep the row under the pointer for the second click. Each request owns
    // only its branch, so a late response cannot reopen a collapsed folder.
    let branch = null, contents = null;
    async function toggleFolder() {
      if (branch) {
        branch.remove();
        branch = contents = null;
        row.setAttribute('aria-expanded', 'false');
        if (!pickerAnchor?.isConnected) pickerAnchor = null;
        updatePickerSelection();
        return;
      }
      row.setAttribute('aria-expanded', 'true');
      const children = document.createElement('div');
      children.className = 'file-branch';
      children.style.setProperty('--depth', depth + 1);
      row.after(children);
      branch = children;
      pickerStatus(children, 'Loading…');
      contents = folderContents(entry.path);
      try {
        const result = await contents;
        if (children.isConnected) renderEntries(children, result, depth + 1, row);
      } catch (error) {
        if (children.isConnected) pickerStatus(children, error.message);
      }
    }
    let lastFolderClick = -Infinity;
    row.onclick = event => {
      const plainFolderClick = entry.directory && !event.shiftKey && !event.ctrlKey && !event.metaKey;
      // Keep the browser's double-click gesture, but cap its interval for browsing.
      if (plainFolderClick && event.detail > 1 && event.timeStamp - lastFolderClick <= folderDoubleClickMs) {
        loadFiles(entry.path, contents);
        return;
      }
      lastFolderClick = plainFolderClick ? event.timeStamp : -Infinity;
      if (!plainFolderClick && event.detail > 1) return;
      selectRow(row, event);
      if (plainFolderClick) toggleFolder();
    };
    row.onpointerdown = event => {
      if (event.button !== 0 || !board.beginFileDrag) return;
      pickerDrag = {entry, start:{x:event.clientX, y:event.clientY}, pointerId:event.pointerId, row, drag:null};
    };
    row.onkeydown = event => {
      if (event.key === 'Enter' && entry.directory) loadFiles(entry.path);
      else if (event.key === ' ') selectRow(row, event);
      else if (event.key === 'ArrowRight' && entry.directory) {
        if (branch) branch.querySelector('.file-row')?.focus();
        else toggleFolder();
      } else if (event.key === 'ArrowLeft') {
        if (branch) toggleFolder();
        else parent?.focus();
      } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        const rows = [...fileList.querySelectorAll('.file-row')];
        rows[rows.indexOf(row) + (event.key === 'ArrowDown' ? 1 : -1)]?.focus();
      } else return;
      event.preventDefault();
    };
    return row;
  }

  function renderPicker(data) {
    $('picker-title').textContent=data.root_name || data.root?.split('/').pop() || 'Workspace';
    const crumbs=$('file-breadcrumbs');crumbs.replaceChildren();
    const breadcrumbs=data.breadcrumbs || [{name:data.root_name,path:data.root}];
    crumbs.hidden=breadcrumbs.length<=1;
    for(let index=0;index<breadcrumbs.length;index++){
      if(index){const separator=document.createElement('span');separator.className='breadcrumb-separator';separator.textContent='›';crumbs.append(separator);}
      const crumb=breadcrumbs[index], button=document.createElement('button');button.type='button';button.textContent=crumb.name;
      if(index===breadcrumbs.length-1){button.disabled=true;button.setAttribute('aria-current','location');}
      else button.onclick=()=>loadFiles(crumb.path);
      crumbs.append(button);
    }
    renderEntries(fileList, data);
  }
  async function loadFiles(path = '', contents = null) {
    const request = ++pickerRequest;
    pickerAnchor = null;
    pickerStatus(fileList, 'Loading…');
    updatePickerSelection();
    try {
      const data = await (contents || folderContents(path));
      if (request === pickerRequest && $('files-dialog').open) renderPicker(data);
    } catch (error) {
      if (request === pickerRequest && $('files-dialog').open) pickerStatus(fileList, error.message);
    }
  }
  function openFiles(path='') {
    board.finishEdit();board.setTool(null);closeStyles();
    $('picker-title').textContent='Workspace';
    Design.openDialog($('files-dialog'));
    loadFiles(path);
  }
  board.openFiles=openFiles;
  $('file-tool').onclick=()=>openFiles();
  $('files-close').onclick=()=>$('files-dialog').close();
  document.addEventListener('chalkboard:open-files',event=>openFiles(event.detail?.path||''));
  $('add-files').onclick=()=>{
    const entries = Array.from(selectedRows(), row => row.fileEntry);
    if (!entries.length) return;
    $('files-dialog').close();board.addPaths(entries);
  };
  $('files-dialog').addEventListener('close', () => {
    if (suspendedCloses) { suspendedCloses--; return; }
    if ($('files-dialog').open) return;
    pickerRequest++;
    pickerAnchor = null;
    fileList.replaceChildren();
  });

  function suspendPicker() {
    const dialog=$('files-dialog'),rect=dialog.getBoundingClientRect(),clone=dialog.cloneNode(true);
    clone.removeAttribute('id');clone.removeAttribute('open');clone.className='picker-fade-out';
    clone.querySelectorAll('[id]').forEach(element=>element.removeAttribute('id'));
    Object.assign(clone.style,{left:`${rect.left}px`,top:`${rect.top}px`,width:`${rect.width}px`,height:`${rect.height}px`,opacity:'1',transform:'scale(1)'});
    clone.inert = true;
    document.body.append(clone);
    clone.querySelector('.file-list').scrollTop = fileList.scrollTop;
    requestAnimationFrame(()=>{clone.style.opacity='0';clone.style.transform='scale(.985)';});setTimeout(()=>clone.remove(),160);
    suspendedCloses++;dialog.close();
  }
  function restorePicker(current) {
    suppressPickerClick=true;
    Design.openDialog($('files-dialog'));
    fileList.scrollTop=current.scrollTop;
    current.row.focus({preventScroll:true});
  }
  document.addEventListener('pointermove',event=>{
    const current=pickerDrag;if(!current||event.pointerId!==current.pointerId)return;
    if(!current.drag){
      if(Math.hypot(event.clientX-current.start.x,event.clientY-current.start.y)<6)return;
      event.preventDefault();current.scrollTop=fileList.scrollTop;suspendPicker();
      current.drag=board.beginFileDrag(current.entry,event);
    }
    event.preventDefault();current.drag.move(event);
  },{capture:true,passive:false});
  function finishPickerDrag(event,cancel=false) {
    const current=pickerDrag;if(!current||event&&event.pointerId!==undefined&&event.pointerId!==current.pointerId)return;
    pickerDrag=null;if(!current.drag)return;
    event?.preventDefault();
    if(cancel)current.drag.cancel();else current.drag.drop(event);
    restorePicker(current);
  }
  // Suppress only the click synthesized from a drop, even on a fast second gesture.
  document.addEventListener('pointerdown', () => { suppressPickerClick = false; }, true);
  document.addEventListener('pointerup', event => finishPickerDrag(event), true);
  document.addEventListener('click', event => {
    if (!suppressPickerClick || event.detail === 0) return;
    suppressPickerClick = false;
    event.preventDefault();
    event.stopImmediatePropagation();
  }, true);
  document.addEventListener('pointercancel',event=>finishPickerDrag(event,true),true);
  window.addEventListener('blur',()=>{if(pickerDrag)finishPickerDrag(null,true);});

  function cropPoint(event) {
    const rect=$('crop-source').getBoundingClientRect();
    return {x:clamp((event.clientX-rect.left)/rect.width,0,1),y:clamp((event.clientY-rect.top)/rect.height,0,1)};
  }
  function drawCrop() {
    if(!crop)return;
    const node=board.getState().board.nodes.find(node=>node.id===crop.id);
    if(!node){endCrop();return;}
    const original=document.querySelector(`.node[data-id="${crop.id}"]`);if(original)original.style.visibility='hidden';
    const overlay=$('crop-overlay'),image=$('crop-source'),entry=crop.entry;
    Object.assign(overlay.style,{left:`${entry.x*24}px`,top:`${entry.y*24}px`,width:`${entry.width*24}px`,height:`${entry.height*24}px`});
    if(!image.naturalWidth)return;
    // Match the existing crop viewport exactly, then retain that source-to-world
    // mapping while the user reveals and adjusts omitted image margins.
    if(!crop.mapping){
      const initial=crop.initialCrop,frameWidth=entry.width*24,frameHeight=entry.height*24;
      const scale=Math.min(frameWidth/(image.naturalWidth*initial.width),frameHeight/(image.naturalHeight*initial.height));
      const width=image.naturalWidth*scale,height=image.naturalHeight*scale;
      crop.mapping={width,height,left:(frameWidth-initial.width*width)/2-initial.x*width,top:(frameHeight-initial.height*height)/2-initial.y*height};
    }
    const {width,height,left,top}=crop.mapping;
    Object.assign(image.style,{left:`${left}px`,top:`${top}px`,width:`${width}px`,height:`${height}px`});
    Object.assign($('crop-mask').style,{left:`${left}px`,top:`${top}px`,width:`${width}px`,height:`${height}px`});
    const value=crop.value,region=$('crop-region');
    Object.assign(region.style,{left:`${left+value.x*width}px`,top:`${top+value.y*height}px`,width:`${value.width*width}px`,height:`${value.height*height}px`});
    Object.assign(crop.shade.style,{left:`${value.x*width}px`,top:`${value.y*height}px`,width:`${value.width*width}px`,height:`${value.height*height}px`});
    const zoom=overlay.getBoundingClientRect().width/(entry.width*24);
    for(const handle of region.querySelectorAll('i')){handle.style.width=handle.style.height=`${9/zoom}px`;}
    region.hidden=false;
    $('apply-crop').disabled=value.width<.001||value.height<.001||value.width*width/24<.01||value.height*height/24<.01;
  }
  function endCrop() {
    if(!crop)return;
    const id=crop.id;crop=null;$('crop-overlay')?.remove();$('canvas').classList.remove('crop-active');board.interactionLocked=false;
    const node=document.querySelector(`.node[data-id="${id}"]`);if(node)node.style.visibility='';
    refresh();
  }
  function openCrop(){
    if(crop)return;
    const items=board.selected();if(!board.canCrop(items))return;
    board.finishEdit();closeStyles();
    const node=items[0],overlay=document.createElement('div');overlay.id='crop-overlay';overlay.setAttribute('aria-label','Crop image on board');
    const image=document.createElement('img');image.id='crop-source';image.alt=node.source?.name||'';image.draggable=false;
    const mask=document.createElement('div');mask.id='crop-mask';const shade=document.createElement('div');shade.className='crop-shade';mask.append(shade);
    const region=document.createElement('div');region.id='crop-region';region.hidden=true;
    for(const direction of ['horizontal','vertical']){const line=document.createElement('span');line.className=`crop-grid ${direction}`;region.append(line);}
    for(const corner of ['nw','ne','sw','se']){const handle=document.createElement('i');handle.dataset.cropCorner=corner;region.append(handle);}
    overlay.append(image,mask,region);$('world').append(overlay);
    const initialCrop={...(node.crop||{x:0,y:0,width:1,height:1})};
    crop={id:node.id,entry:{x:node.x,y:node.y,width:node.width,height:node.height},initialCrop,value:{...initialCrop},mapping:null,gesture:null,shade};
    $('apply-crop').disabled=true;$('canvas').classList.add('crop-active');board.interactionLocked=true;
    image.onload=()=>requestAnimationFrame(drawCrop);image.onerror=()=>{board.toast('The image could not be loaded.');endCrop();};
    image.src=board.sourceURL(node);
    overlay.addEventListener('pointerdown',event=>{
      if(!crop||event.button!==0||!image.naturalWidth)return;
      event.preventDefault();event.stopPropagation();
      const rect=image.getBoundingClientRect(),corner=event.target.closest('[data-crop-corner]')?.dataset.cropCorner;
      if(!corner&&(event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom))return;
      const point=cropPoint(event);
      const full=crop.value.x===0&&crop.value.y===0&&crop.value.width===1&&crop.value.height===1;
      crop.gesture={start:point,original:{...crop.value},mode:corner?'resize':!full&&event.target.closest('#crop-region')?'move':'new',corner};
      if(crop.gesture.mode==='new')crop.value={x:point.x,y:point.y,width:.001,height:.001};
      overlay.setPointerCapture(event.pointerId);drawCrop();
    });
    overlay.addEventListener('pointermove',event=>{
      if(!crop?.gesture)return;event.preventDefault();event.stopPropagation();
      const point=cropPoint(event),gesture=crop.gesture,original=gesture.original;
      if(gesture.mode==='move')crop.value={...original,x:clamp(original.x+point.x-gesture.start.x,0,1-original.width),y:clamp(original.y+point.y-gesture.start.y,0,1-original.height)};
      else {const anchor=gesture.mode==='new'?gesture.start:{x:gesture.corner.includes('w')?original.x+original.width:original.x,y:gesture.corner.includes('n')?original.y+original.height:original.y};crop.value={x:Math.min(anchor.x,point.x),y:Math.min(anchor.y,point.y),width:Math.abs(point.x-anchor.x),height:Math.abs(point.y-anchor.y)};}
      drawCrop();
    });
    for(const name of ['pointerup','pointercancel'])overlay.addEventListener(name,event=>{event.stopPropagation();if(crop)crop.gesture=null;});
    drawCrop();refresh();
  }
  board.openCrop=openCrop;
  $('crop-image').onclick=openCrop;
  $('reset-crop').onclick=()=>{if(crop){crop.value={x:0,y:0,width:1,height:1};drawCrop();}};
  $('cancel-crop').onclick=endCrop;
  $('apply-crop').onclick=()=>{
    if(!crop||!crop.mapping||$('apply-crop').disabled)return;
    const {id,entry,mapping,initialCrop}=crop,value={...crop.value};
    if(['x','y','width','height'].every(key=>Math.abs(value[key]-initialCrop[key])<1e-9)){endCrop();return;}
    const changes={crop:value,
      x:entry.x+(mapping.left+value.x*mapping.width)/24,
      y:entry.y+(mapping.top+value.y*mapping.height)/24,
      width:value.width*mapping.width/24,height:value.height*mapping.height/24};
    endCrop();board.command({op:'update',id,changes});
  };
  window.addEventListener('resize',()=>{positionStyles();drawCrop();});
  document.addEventListener('click',event=>{
    const dialog=event.target.closest('dialog');
    if(!dialog)return;
    if(event.target!==dialog)return;const rect=dialog.getBoundingClientRect();
    if(event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom)dialog.close();
  });
  document.addEventListener('pointerdown',event=>{
    if(!event.target.closest('.style-panel,.style-tool'))closeStyles();
  });
  document.addEventListener('focusin',event=>{
    if(stylePanel && !stylePanel.contains(event.target) && event.target!==styleTrigger)closeStyles();
  });
  document.addEventListener('keydown',event=>{
    if(pickerDrag?.drag&&event.key==='Escape'){event.preventDefault();event.stopImmediatePropagation();finishPickerDrag(null,true);return;}
    if(crop&&(event.key==='Escape'||event.key==='Enter')){event.preventDefault();event.stopImmediatePropagation();if(event.key==='Escape')endCrop();else $('apply-crop').click();return;}
    if(stylePanel && event.key==='Escape'){
      event.preventDefault();event.stopImmediatePropagation();
      if(stylePanel.contains(document.activeElement))styleTrigger.focus();
      closeStyles();
    }
  },true);
  refresh();
})();
