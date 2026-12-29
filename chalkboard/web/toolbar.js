'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const board = window.Chalkboard;
  if (!board) return;
  const palette = [
    {name:'Black', value:'#292d2a', fill:'#e1e2e1'},
    {name:'White', value:'#ffffff', fill:'#ffffff'},
    {name:'Burnt sienna', value:'#b65e3c', fill:'#f5dfd7'},
    {name:'Cadmium red', value:'#cd4237', fill:'#fadbd9'},
    {name:'Cadmium yellow', value:'#e8bc42', fill:'#fff2bf'},
    {name:'Ultramarine blue', value:'#120a8f', fill:'#dedfff'}
  ];
  const colorControls = {
    'font-color-button': {field:'font_color', label:'Font color', fallback:node => node.font_color || node.color || '#292d2a'},
    'border-color-button': {field:'border_color', label:'Border color', fallback:node => node.border_color || node.color || '#292d2a'},
    'fill-color-button': {field:'fill', label:'Fill color', fallback:node => node.fill || 'transparent'}
  };
  let colorButton = null, picker = null, pickerRequest = 0, crop = null, pickerDrag = null, suspendedCloses = 0, suppressPickerClick = false, pickerClickTimer = null;
  const clamp = (number, lower, upper) => Math.max(lower, Math.min(upper, number));
  const textItems = () => board.selected().filter(node => ['text','shape'].includes(node.type));

  function fileIcon(name='', type='file') {
    let kind = 'generic';
    if (type === 'folder') kind = 'folder';
    else if (type === 'image' || /\.(png|jpe?g|gif|webp|bmp|svg|tiff?|heic|avif)$/i.test(name)) kind = 'image';
    else if (/\.(docx?|odt|rtf)$/i.test(name)) kind = 'word';
    else if (/\.(xlsx?|ods|csv|tsv)$/i.test(name)) kind = 'excel';
    else if (/\.(py|ipynb|[cm]?js|tsx?|jsx|rs|go|java|[ch]|cpp|cs|rb|php|swift|sh|sql|html?|css|json|ya?ml|toml|xml|r)$/i.test(name)) kind = 'code';
    else if (/\.(txt|md|rst|log|ini|cfg)$/i.test(name) || /^(readme|license|makefile|dockerfile)(\..*)?$/i.test(name)) kind = 'text';
    return `/icons/${kind}.png`;
  }
  board.fileIcon = fileIcon;

  function closeColors() {
    $('color-popover').hidden = true;
    if (colorButton) $(colorButton).setAttribute('aria-expanded','false');
    colorButton = null;
  }
  function positionColors() {
    if (!colorButton) return;
    const rect = $(colorButton).getBoundingClientRect(), popover = $('color-popover');
    const width = popover.offsetWidth;
    popover.style.left = `${clamp(rect.left + rect.width / 2 - width / 2, 8, innerWidth-width-8)}px`;
    popover.style.top = `${rect.bottom + 12}px`;
  }
  function openColors(id) {
    if (colorButton === id) { closeColors(); return; }
    closeColors(); colorButton = id;
    const control = colorControls[id], items = textItems(), first = items[0];
    if (!first) return closeColors();
    const colors = palette.map(({name, value, fill}) => ({
      name, value: control.field === 'fill' ? fill : value
    }));
    if (control.field !== 'font_color') colors.push({value:'transparent',name:'Transparent'});
    const selectedColor = control.fallback(first), holder = $('color-palette');
    holder.replaceChildren();
    for (const color of colors) {
      const button = document.createElement('button');
      button.type = 'button'; button.dataset.color = color.value;
      button.title = color.name; button.setAttribute('aria-label',color.name);
      button.setAttribute('aria-pressed',String(items.every(node => control.fallback(node) === color.value)));
      button.className = 'palette-swatch' + (color.value === 'transparent' ? ' transparent-swatch' : '');
      button.style.setProperty('--swatch-color',color.value);
      button.onclick = () => { closeColors(); board.updateSelected({[control.field]:color.value}); };
      holder.append(button);
    }
    $('color-popover').setAttribute('aria-label',control.label);
    $('color-popover').hidden = false; $(id).setAttribute('aria-expanded','true');
    positionColors();
  }
  function refresh() {
    const state = board.getState(), items = board.selected(), texts = textItems();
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
    $('image-controls').hidden = !(items.length === 1 && items[0].type === 'image' && !items[0].collapsed && items[0].source?.exists !== false);
    $('crop-actions').hidden=!crop;
    $('crop-image').hidden=!!crop;
    for(const id of ['fit','file-tool','more','collapse'])$(id).disabled=!!crop;
    for(const button of document.querySelectorAll('[data-add]'))button.disabled=!!crop;
    if(crop)drawCrop();
    if (!texts.length) closeColors();
    else {
      const first = texts[0];
      if (document.activeElement !== $('font-family')) $('font-family').value = first.font_family || 'Helvetica';
      if (document.activeElement !== $('font-size')) $('font-size').value = first.font_size || 24;
      for (const [id,control] of Object.entries(colorControls)) {
        const value = control.fallback(first), button = $(id);
        button.style.setProperty('--tool-color', value);
        button.classList.toggle('is-transparent',value === 'transparent');
        button.classList.toggle('is-mixed',!texts.every(node => control.fallback(node) === value));
      }
      for (const button of document.querySelectorAll('[data-horizontal-align]')) {
        const active = texts.every(node => (node.horizontal_align || (node.type === 'shape' ? 'center' : 'left')) === button.dataset.horizontalAlign);
        button.classList.toggle('active',active); button.setAttribute('aria-pressed',String(active));
      }
      for (const button of document.querySelectorAll('[data-vertical-align]')) {
        const active = texts.every(node => (node.vertical_align || (node.type === 'shape' ? 'middle' : 'top')) === button.dataset.verticalAlign);
        button.classList.toggle('active',active); button.setAttribute('aria-pressed',String(active));
      }
    }
    positionColors();
  }
  document.addEventListener('chalkboard:state',refresh);
  document.querySelectorAll('[data-add]').forEach(button => {
    button.onclick = () => { closeColors(); const tool = button.dataset.add; board.setTool(board.getState().activeTool === tool ? null : tool); refresh(); };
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
  for (const id of Object.keys(colorControls)) $(id).onclick = () => openColors(id);
  for (const button of document.querySelectorAll('[data-horizontal-align]')) button.onclick=()=>board.updateSelected({horizontal_align:button.dataset.horizontalAlign});
  for (const button of document.querySelectorAll('[data-vertical-align]')) button.onclick=()=>board.updateSelected({vertical_align:button.dataset.verticalAlign});
  $('zoom-in').onclick = () => board.zoomAt(1.2);
  $('zoom-out').onclick = () => board.zoomAt(1/1.2);
  $('zoom-level').onclick = () => board.resetZoom();
  $('fit').onclick = () => board.fit();
  $('dismiss-help').onclick = () => { $('help').hidden=true; };
  $('board-name').onclick = () => {
    board.finishEdit(); closeColors();
    const current=board.getState().board;
    $('description-name').textContent=current.name;
    $('description').value=current.description||'';
    $('description-dialog').showModal();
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
      const image=document.createElement('img');image.className='file-row-icon';image.src=fileIcon(entry.name,entry.directory?'folder':'file');image.alt='';image.draggable=false;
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
    board.finishEdit();board.setTool(null);closeColors();
    $('picker-title').textContent=picker?.data?.root_name || 'Workspace';
    if(!$('files-dialog').open)$('files-dialog').showModal();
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
    if(!$('files-dialog').open)$('files-dialog').showModal();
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
    const items=board.selected();if(items.length!==1||items[0].type!=='image'||items[0].collapsed||items[0].source?.exists===false)return;
    board.finishEdit();closeColors();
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
    image.src=node.source?.pending?board.apiURL('/api/file-preview',{path:node.source.path}):board.apiURL('/api/source',{id:node.id,revision:node.source?.version||''});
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
  window.addEventListener('resize',()=>{positionColors();drawCrop();});
  for(const dialog of document.querySelectorAll('dialog'))dialog.addEventListener('click',event=>{
    if(event.target!==dialog)return;const rect=dialog.getBoundingClientRect();
    if(event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom)dialog.close();
  });
  document.addEventListener('pointerdown',event=>{if(!$('color-popover').contains(event.target)&&!event.target.closest('.color-tool'))closeColors();});
  document.addEventListener('keydown',event=>{
    if(pickerDrag?.drag&&event.key==='Escape'){event.preventDefault();event.stopImmediatePropagation();finishPickerDrag(null,true);return;}
    if(crop&&(event.key==='Escape'||event.key==='Enter')){event.preventDefault();event.stopImmediatePropagation();if(event.key==='Escape')endCrop();else $('apply-crop').click();return;}
    if(event.key==='Escape')closeColors();
  },true);
  refresh();
})();
