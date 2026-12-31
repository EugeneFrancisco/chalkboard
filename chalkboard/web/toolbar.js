'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const board = window.Chalkboard;
  if (!board) return;
  let styleTrigger = null, stylePanel = null;
  let picker = null, pickerRequest = 0, crop = null, pickerDrag = null, suspendedCloses = 0, suppressPickerClick = false, pickerClickTimer = null;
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
  // Keep endpoint identity (including its lock) independent of screen order.
  function arrowSides({start,end}) {
    const startLeft = start.x===end.x ? start.y<=end.y : start.x<end.x;
    return startLeft ? {left:'start',right:'end'} : {left:'end',right:'start'};
  }
  function displayedArrowStyle(node) {
    const style=Arrows.style(node);
    if(style.heads!=='both')style.heads=style.heads===arrowSides(node).left?'left':'right';
    return style;
  }
  function setArrowSide(side) {
    const commands=board.selected().filter(n=>n.type==='arrow').map(node=>({
      op:'update',id:node.id,changes:{heads:side==='both'?'both':arrowSides(node)[side]}
    }));
    if(commands.length)board.command({op:'batch',commands});
  }
  function arrowIcon({heads='right',head,snake}) {
    const tip=head==='open'?'fill="none" d="M24 -4 29 0 24 4"':'fill="currentColor" d="M23 -3.5 29 0 23 3.5Z"';
    return `<svg viewBox="0 0 32 24" aria-hidden="true" stroke="currentColor" fill="none" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round">
      <path d="${snake?'M3 19H12Q16 19 16 15V9Q16 5 20 5H28':'M3 12H28'}"/>
      ${heads!=='left'?`<path transform="translate(0 ${snake?5:12})" ${tip}/>`:''}
      ${heads!=='right'?`<path transform="translate(32 ${snake?19:12}) rotate(180)" ${tip}/>`:''}
    </svg>`;
  }
  function arrowOption(button) {
    const key=button.parentElement.dataset.field,value=button.dataset.value;
    return {[key]:key==='snake'?value==='true':value};
  }
  function refreshArrows(items) {
    const trigger=$('arrow-style-button');
    trigger.hidden=!items.length;
    if(!items.length){
      if(styleTrigger===trigger)closeStyles();
      return;
    }
    const styles=items.map(displayedArrowStyle);
    trigger.innerHTML=arrowIcon(styles[0]);
    const fields=['heads','snake','head'];
    trigger.classList.toggle('is-mixed',styles.some(n=>fields.some(k=>n[k]!==styles[0][k])));
    for(const button of $('arrow-style').querySelectorAll('[data-value]')){
      const field=button.parentElement.dataset.field;
      button.setAttribute('aria-pressed',String(styles.every(n=>String(n[field])===button.dataset.value)));
    }
  }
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
    if (!stylePanel || stylePanel===$('arrow-style')) return;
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
    if(button.closest('#arrow-style')){
      const option=arrowOption(button);
      button.innerHTML=option.head
        ? `<svg viewBox="0 0 32 24" aria-hidden="true"><path d="M11 5 22 12 11 19${option.head==='solid'?'Z':''}" fill="${option.head==='solid'?'currentColor':'none'}" stroke-width="${option.head==='solid'?3:2}" stroke-linecap="round" stroke-linejoin="round"/></svg>`
        : arrowIcon({...option,head:field==='snake'?'open':'solid'});
      button.onclick=()=>option.heads ? setArrowSide(option.heads) : board.updateSelected(option);
      continue;
    }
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
      if(trigger===$('arrow-style-button'))refreshArrows(board.selected().filter(n=>n.type==='arrow'));
      else refreshStyles(board.formatTargets());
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
    refreshArrows(items.filter(n=>n.type==='arrow'));
    if (!texts.length) {
      if(styleTrigger!==$('arrow-style-button'))closeStyles();
    }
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

  function pickerStatus(message) {
    const row=document.createElement('div');row.className='empty-folder';row.textContent=message;$('file-list').replaceChildren(row);
  }
  function updatePickerSelection() {
    const count=picker?.selected.size || 0;
    $('add-files').disabled=!count;
    $('add-files').textContent=count>1?`Add selected (${count})`:'Add selected';
    for(const row of $('file-list').querySelectorAll('.file-row')) row.setAttribute('aria-selected',String(picker.selected.has(row.dataset.path)));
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
    const list=$('file-list');list.replaceChildren();
    for(const [index,entry] of data.entries.entries()){
      const row=document.createElement('div');row.className='file-row';row.dataset.path=entry.path;row.dataset.directory=String(entry.directory);row.tabIndex=0;
      row.setAttribute('role','option');row.setAttribute('aria-selected','false');
      const image=document.createElement('img');image.className='file-row-icon';image.src=board.fileIcon(entry.name,entry.directory?'folder':'file');image.alt='';image.draggable=false;
      const label=document.createElement('span');label.className='file-row-name';label.textContent=entry.name;row.append(image,label);
      const select=event=>{
        if(event.shiftKey&&picker.lastIndex!==null){const lower=Math.min(index,picker.lastIndex),upper=Math.max(index,picker.lastIndex);if(!event.metaKey&&!event.ctrlKey)picker.selected.clear();for(const item of data.entries.slice(lower,upper+1))picker.selected.add(item.path);}
        else if(event.metaKey||event.ctrlKey){if(picker.selected.has(entry.path))picker.selected.delete(entry.path);else picker.selected.add(entry.path);}
        else {picker.selected.clear();picker.selected.add(entry.path);}
        picker.lastIndex=index;updatePickerSelection();
      };
      row.onclick=event=>{if(row.dataset.suppressClick==='true'){delete row.dataset.suppressClick;return;}select(event);};
      row.addEventListener('pointerdown',event=>{
        if(event.button!==0||event.target.closest('button')||!board.beginFileDrag)return;
        pickerDrag={entry,start:{x:event.clientX,y:event.clientY},pointerId:event.pointerId,row,snapshot:picker,drag:null};
      });
      row.ondblclick=()=>{if(entry.directory)loadFiles(entry.path);};
      row.onkeydown=event=>{
        if(event.key==='Enter'&&entry.directory){event.preventDefault();loadFiles(entry.path);}
        else if(event.key===' '){event.preventDefault();select(event);}
        else if(event.key==='ArrowDown'||event.key==='ArrowUp'){event.preventDefault();const target=event.key==='ArrowDown'?row.nextElementSibling:row.previousElementSibling;if(target?.classList.contains('file-row'))target.focus();}
      };
      if(entry.directory){
        const open=document.createElement('button');open.type='button';open.className='file-row-open';open.title=`Open ${entry.name}`;open.setAttribute('aria-label',`Open ${entry.name}`);open.innerHTML='<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5"><path d="m7 4 6 6-6 6"/></svg>';
        open.onclick=event=>{event.stopPropagation();loadFiles(entry.path);};row.append(open);
      }
      list.append(row);
    }
    if(!data.entries.length)pickerStatus('This folder is empty.');
    if(data.truncated){const note=document.createElement('div');note.className='picker-overflow';note.textContent='Showing the first 2,000 items.';list.append(note);}
    updatePickerSelection();
  }
  async function loadFiles(path='') {
    const request=++pickerRequest;
    picker={...(picker||{}),selected:new Set(),lastIndex:null};
    $('add-files').disabled=true;pickerStatus('Loading…');
    try{
      const data=await board.api(`/api/files?path=${encodeURIComponent(path)}`);
      if(request!==pickerRequest||!$('files-dialog').open)return;
      picker={data,selected:new Set(),lastIndex:null};renderPicker(data);
    }catch(error){if(request===pickerRequest&&$('files-dialog').open)pickerStatus(error.message);}
  }
  function openFiles(path='') {
    board.finishEdit();board.setTool(null);closeStyles();
    $('picker-title').textContent=picker?.data?.root_name || 'Workspace';
    Design.openDialog($('files-dialog'));
    loadFiles(path);
  }
  board.openFiles=openFiles;
  $('file-tool').onclick=()=>openFiles();
  $('files-close').onclick=()=>$('files-dialog').close();
  document.addEventListener('chalkboard:open-files',event=>openFiles(event.detail?.path||''));
  $('add-files').onclick=()=>{
    const entries=picker?.data?.entries.filter(entry=>picker.selected.has(entry.path))||[];if(!entries.length)return;
    $('files-dialog').close();board.addPaths(entries);
  };
  $('files-dialog').addEventListener('close',()=>{if(suspendedCloses){suspendedCloses--;return;}pickerRequest++;picker=null;});

  function suspendPicker() {
    const dialog=$('files-dialog'),rect=dialog.getBoundingClientRect(),clone=dialog.cloneNode(true);
    clone.removeAttribute('id');clone.removeAttribute('open');clone.className='picker-fade-out';
    clone.querySelectorAll('[id]').forEach(element=>element.removeAttribute('id'));
    Object.assign(clone.style,{left:`${rect.left}px`,top:`${rect.top}px`,width:`${rect.width}px`,height:`${rect.height}px`,opacity:'1',transform:'scale(1)'});
    document.body.append(clone);requestAnimationFrame(()=>{clone.style.opacity='0';clone.style.transform='scale(.985)';});setTimeout(()=>clone.remove(),160);
    suspendedCloses++;dialog.close();
  }
  function restorePicker(current) {
    picker=current.snapshot;delete current.row.dataset.suppressClick;suppressPickerClick=true;
    clearTimeout(pickerClickTimer);pickerClickTimer=setTimeout(()=>{suppressPickerClick=false;},1500);
    Design.openDialog($('files-dialog'));
    updatePickerSelection();
  }
  document.addEventListener('pointermove',event=>{
    const current=pickerDrag;if(!current||event.pointerId!==current.pointerId)return;
    if(!current.drag){
      if(Math.hypot(event.clientX-current.start.x,event.clientY-current.start.y)<6)return;
      event.preventDefault();current.row.dataset.suppressClick='true';suspendPicker();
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
  document.addEventListener('pointerup',event=>{finishPickerDrag(event);if(suppressPickerClick){clearTimeout(pickerClickTimer);pickerClickTimer=setTimeout(()=>{suppressPickerClick=false;},300);}},true);
  document.addEventListener('click',event=>{if(suppressPickerClick){suppressPickerClick=false;event.preventDefault();event.stopImmediatePropagation();}},true);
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
