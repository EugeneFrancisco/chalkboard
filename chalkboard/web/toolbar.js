'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const board = window.Chalkboard;
  if (!board) return;
  const palette = [
    {value:'#292d2a',name:'Black'}, {value:'#ffffff',name:'White'},
    {value:'#b65e3c',name:'Burnt sienna'}, {value:'#cd4237',name:'Cadmium red'},
    {value:'#e8bc42',name:'Cadmium yellow'}
  ];
  const colorControls = {
    'font-color-button': {field:'font_color', label:'Font color', fallback:node => node.font_color || node.color || '#292d2a'},
    'border-color-button': {field:'border_color', label:'Border color', fallback:node => node.border_color || node.color || '#292d2a'},
    'fill-color-button': {field:'fill', label:'Fill color', fallback:node => node.fill || 'transparent'}
  };
  let colorButton = null, picker = null, pickerRequest = 0, crop = null;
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
    const colors = control.field === 'font_color' ? palette : [...palette,{value:'transparent',name:'Transparent'}];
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
    $('history').hidden = !!state.editing;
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
  $('more').onclick = () => { const rect=$('more').getBoundingClientRect(); board.openMenu(rect.left,rect.bottom+8); };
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
  $('zoom-level').onclick = () => { const zoom=Number($('zoom-level').textContent.replace('%',''))/100; board.zoomAt(1/zoom); };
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
      row.onclick=select;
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
  document.addEventListener('chalkboard:open-files',event=>openFiles(event.detail?.path||''));
  $('add-files').onclick=()=>{
    const paths=[...(picker?.selected||[])];if(!paths.length)return;
    $('files-dialog').close();board.addPaths(paths);
  };
  $('files-dialog').addEventListener('close',()=>{pickerRequest++;picker=null;});

  function cropPoint(event) {
    const rect=$('crop-source').getBoundingClientRect();
    return {x:clamp((event.clientX-rect.left)/rect.width,0,1),y:clamp((event.clientY-rect.top)/rect.height,0,1)};
  }
  function drawCrop() {
    if(!crop||!$('crop-source').naturalWidth)return;
    const image=$('crop-source').getBoundingClientRect(),stage=$('crop-stage').getBoundingClientRect(),region=$('crop-region'),value=crop.value;
    Object.assign(region.style,{left:`${image.left-stage.left+value.x*image.width}px`,top:`${image.top-stage.top+value.y*image.height}px`,width:`${value.width*image.width}px`,height:`${value.height*image.height}px`});
    region.hidden=false;$('apply-crop').disabled=value.width<.001||value.height<.001;
  }
  $('crop-image').onclick=()=>{
    const items=board.selected();if(items.length!==1||items[0].type!=='image')return;
    board.finishEdit();closeColors();
    const node=items[0];crop={id:node.id,value:{...(node.crop||{x:0,y:0,width:1,height:1})},gesture:null};
    $('crop-region').hidden=true;$('apply-crop').disabled=true;
    $('crop-source').onload=()=>requestAnimationFrame(drawCrop);
    $('crop-source').onerror=()=>{board.toast('The image could not be loaded.');$('crop-dialog').close();};
    $('crop-source').src=board.apiURL('/api/source',{id:node.id,revision:node.source?.version||''});
    $('crop-dialog').showModal();requestAnimationFrame(drawCrop);
  };
  const stage=$('crop-stage');
  stage.addEventListener('pointerdown',event=>{
    if(!crop||event.button!==0||!$('crop-source').naturalWidth)return;
    const rect=$('crop-source').getBoundingClientRect();
    if(event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom)return;
    event.preventDefault();const point=cropPoint(event),corner=event.target.dataset.cropCorner;
    const full=crop.value.x===0&&crop.value.y===0&&crop.value.width===1&&crop.value.height===1;
    crop.gesture={start:point,original:{...crop.value},mode:corner?'resize':!full&&event.target.closest('#crop-region')?'move':'new',corner};
    if(crop.gesture.mode==='new')crop.value={x:point.x,y:point.y,width:.001,height:.001};
    stage.setPointerCapture(event.pointerId);drawCrop();
  });
  stage.addEventListener('pointermove',event=>{
    if(!crop?.gesture)return;
    const current=cropPoint(event),gesture=crop.gesture,original=gesture.original;
    if(gesture.mode==='move'){
      crop.value={...original,x:clamp(original.x+current.x-gesture.start.x,0,1-original.width),y:clamp(original.y+current.y-gesture.start.y,0,1-original.height)};
    }else{
      const anchor=gesture.mode==='new'?gesture.start:{x:gesture.corner.includes('w')?original.x+original.width:original.x,y:gesture.corner.includes('n')?original.y+original.height:original.y};
      crop.value={x:Math.min(anchor.x,current.x),y:Math.min(anchor.y,current.y),width:Math.abs(current.x-anchor.x),height:Math.abs(current.y-anchor.y)};
    }
    drawCrop();
  });
  stage.addEventListener('pointerup',()=>{if(crop)crop.gesture=null;});
  stage.addEventListener('pointercancel',()=>{if(crop)crop.gesture=null;});
  $('reset-crop').onclick=()=>{if(crop){crop.value={x:0,y:0,width:1,height:1};drawCrop();}};
  $('cancel-crop').onclick=()=>$('crop-dialog').close();
  $('apply-crop').onclick=async()=>{
    if(!crop||$('apply-crop').disabled)return;
    const id=crop.id,value={...crop.value};$('apply-crop').disabled=true;
    const result=await board.command({op:'update',id,changes:{crop:value}});
    if(result)$('crop-dialog').close();else $('apply-crop').disabled=false;
  };
  $('crop-dialog').addEventListener('close',()=>{crop=null;});
  window.addEventListener('resize',()=>{positionColors();drawCrop();});
  for(const dialog of document.querySelectorAll('dialog'))dialog.addEventListener('click',event=>{
    if(event.target!==dialog)return;const rect=dialog.getBoundingClientRect();
    if(event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom)dialog.close();
  });
  document.addEventListener('pointerdown',event=>{if(!$('color-popover').contains(event.target)&&!event.target.closest('.color-tool'))closeColors();});
  document.addEventListener('keydown',event=>{if(event.key==='Escape')closeColors();});
  refresh();
})();
