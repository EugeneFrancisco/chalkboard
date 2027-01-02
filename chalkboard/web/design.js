'use strict';
const Design = (() => {
  // One palette for board content, category keys and the interface.
  const colors = {
    ink:'#292d2a', white:'#ffffff', sienna:'#b65e3c', red:'#cd4237', yellow:'#e8bc42', blue:'#120a8f'
  };
  const palette = [
    {value:colors.ink, fill:'#e1e2e1', name:'Black'}, {value:colors.white, fill:'#ffffff', name:'White'},
    {value:colors.sienna, fill:'#f5dfd7', name:'Burnt Sienna'}, {value:colors.red, fill:'#fadbd9', name:'Cadmium Red'},
    {value:colors.yellow, fill:'#fff2bf', name:'Cadmium Yellow'}, {value:colors.blue, fill:'#dedfff', name:'Ultramarine Blue'}
  ];
  for (const [name, value] of Object.entries(colors)) {
    document.documentElement.style.setProperty('--'+name, value);
  }

  // The square blends from white to the hue, then shades toward black.
  function toHSV(hex) {
    if (hex==='transparent') hex = '#ffffff';
    const rgb = hex.length===4 ? [...hex.slice(1)].map(c=>c+c) : hex.slice(1,7).match(/../g);
    const [r,g,b] = rgb.map(c=>parseInt(c,16)/255);
    const v = Math.max(r,g,b), delta = v-Math.min(r,g,b);
    const sector = !delta ? 0 : v===r ? (g-b)/delta : v===g ? 2+(b-r)/delta : 4+(r-g)/delta;
    return {h:(sector*60+360)%360, s:v ? delta/v : 0, v};
  }
  function toHex({h,s,v}) {
    const sector = h/60, c = v*s, x = c*(1-Math.abs(sector%2-1));
    const rgb = [[c,x,0],[x,c,0],[0,c,x],[0,x,c],[x,0,c],[c,0,x]][Math.floor(sector)%6];
    return '#'+rgb.map(n=>Math.round(255*(n+v-c)).toString(16).padStart(2,'0')).join('');
  }
  function colorPicker(picker, apply) {
    const [saturation,brightness,hue] = picker.querySelectorAll('input');
    let color, drag;
    function draw() {
      const {h,s,v} = color;
      saturation.value = 100*s;
      brightness.value = 100*v;
      hue.value = h;
      picker.style.setProperty('--hue',`hsl(${h} 100% 50%)`);
      picker.style.setProperty('--hue-position',100-h/3.6+'%');
      picker.style.setProperty('--saturation',100*s+'%');
      picker.style.setProperty('--brightness',100*v+'%');
      picker.style.setProperty('--chosen',toHex(color));
    }
    // Preserve editor focus. A drag previews locally and writes one board edit on release.
    function move(event) {
      if (drag?.id!==event.pointerId) return;
      const rect = drag.track.getBoundingClientRect();
      const unit = n => Math.max(0,Math.min(1,n));
      const y = unit((rect.bottom-event.clientY)/rect.height);
      if (drag.track===hue.parentElement) color.h = y*360;
      else {
        color.s = unit((event.clientX-rect.left)/rect.width);
        color.v = y;
      }
      draw();
    }
    picker.onpointerdown = event => {
      if (drag || event.button!==0 || event.target===picker) return;
      event.preventDefault();
      drag = {id:event.pointerId, track:event.target, initial:{...color}};
      picker.setPointerCapture(event.pointerId);
      move(event);
    };
    picker.onpointermove = move;
    picker.onpointerup = event => {
      if (drag?.id!==event.pointerId) return;
      move(event);
      // Choosing a hue for a gray or transparent swatch only prepares the square.
      const hueOnly = drag.track===hue.parentElement && (!color.s || !color.v);
      drag = null;
      if (!hueOnly) apply(toHex(color));
    };
    picker.onlostpointercapture = event => {
      if (drag?.id!==event.pointerId) return;
      color = drag.initial;
      drag = null;
      draw();
    };
    picker.oninput = event => {
      if (event.target===saturation) color.s = saturation.valueAsNumber/100;
      if (event.target===brightness) color.v = brightness.valueAsNumber/100;
      if (event.target===hue) color.h = hue.valueAsNumber;
      draw();
      if (event.target!==hue || color.s && color.v) apply(toHex(color));
    };
    return hex => {
      drag = null;
      if (hex) { color = toHSV(hex); draw(); }
    };
  }

  function stripeFill(svg,color,miniature) {
    const pattern = document.createElementNS(svg.namespaceURI,'pattern');
    const pitch = miniature ? 4 : 8;
    pattern.id = 'stripes-'+ ++serial;
    pattern.setAttribute('patternUnits','userSpaceOnUse');
    pattern.setAttribute('width',pitch);
    pattern.setAttribute('height',pitch);
    pattern.setAttribute('patternTransform','rotate(45)');
    const line = document.createElementNS(svg.namespaceURI,'path');
    line.setAttribute('d',`M${pitch/2} 0v${pitch}`);
    line.setAttribute('stroke',color);
    line.setAttribute('stroke-width',pitch/4);
    pattern.append(line);
    svg.append(pattern);
    return `url(#${pattern.id})`;
  }

  // Reuse the swatch artwork for the selection icon, including live resize.
  function paperIcon(svg,color) {
    let pattern = svg.querySelector('pattern.paper-icon');
    if (!pattern) {
      pattern = document.createElementNS(svg.namespaceURI,'pattern');
      // The toolbar and search results can show different colors at once.
      pattern.classList.add('paper-icon');
      pattern.id = 'paper-icon-'+ ++serial;
      pattern.setAttribute('width',1);
      pattern.setAttribute('height',1);
      pattern.setAttribute('viewBox','0 0 24 24');
      pattern.setAttribute('preserveAspectRatio','none');
      pattern.innerHTML = '<path d="M0 0H24V24H0Z"/><image href="/icons/cardstock.svg" width="24" height="24"/>';
      svg.append(pattern);
    }
    pattern.firstElementChild.setAttribute('fill',color);
    return 'url(#'+pattern.id+')';
  }

  // Keep recent vector images across label edits, resizing, and undo. The worker
  // owns the subdivision cache and only starts on the first cardstock node.
  const papers = new Map(), pending = new Map();
  let worker, bytes = 0;
  function cardstock(svg,node,width,height,inset) {
    const {id,shape,rounded=false,fill=colors.white} = node;
    const spec = {id,width,height,inset,shape,rounded,fill};
    const key = JSON.stringify(spec);
    svg.paperKey = key;
    const apply = ({image,path}) => {
      if (svg.paperKey !== key || !svg.parentElement) return;
      const border = document.createElementNS(svg.namespaceURI,'path');
      border.setAttribute('d',path);
      border.setAttribute('fill','none');
      if (shape==='diamond') border.setAttribute('stroke-linejoin','round');
      strokeShape(border,node,node.stroke_width ?? 2);
      svg.replaceChildren(border);
      svg.before(image);
    };
    const cached = papers.get(key);
    if (cached) {
      papers.delete(key);
      papers.set(key,cached);
      apply(cached);
      return;
    }
    if (!worker) {
      worker = new Worker('/cardstock-worker.js');
      worker.onerror = () => {
        pending.clear();
        worker.terminate();
        worker = null;
        window.Chalkboard?.toast('Cardstock could not load. Showing solid fills.',true);
      };
      worker.onmessage = ({data:{key,path,src}}) => {
        const image = new Image();
        image.className = 'cardstock';
        image.alt = '';
        image.src = src;
        const result = {image,path,size:src.length};
        papers.set(key,result);
        bytes += result.size;
        while (papers.size > 64 || bytes > 8*1024*1024) {
          const oldest = papers.keys().next().value;
          bytes -= papers.get(oldest).size;
          papers.delete(oldest);
        }
        pending.get(key)?.(result);
        pending.delete(key);
      };
    }
    if (!pending.has(key)) worker.postMessage({...spec,key});
    pending.set(key,apply);
  }

  // Share shape geometry while keeping small toolbar outlines legible.
  function drawShape(svg, node, width, height, iconSize = 0) {
    const weight = node.stroke_width ?? 2;
    const stroke = iconSize && weight ? Math.min(3, Math.max(1, weight)) : weight;
    // Leave a drawable path even when a side is thinner than the stroke.
    const inset = Math.min(stroke/2, width/4, height/4);
    const x = width / 2, y = height / 2;
    const tag = node.shape === 'ellipse' ? 'ellipse' : node.shape === 'diamond' ? 'polygon' : 'rect';
    const attrs = tag === 'ellipse' ? {cx:x, cy:y, rx:x-inset, ry:y-inset}
      : tag === 'polygon' ? {points:`${x},${inset} ${width-inset},${y} ${x},${height-inset} ${inset},${y}`, 'stroke-linejoin':'round'}
      : {x:inset, y:inset, width:width-2*inset, height:height-2*inset, rx:node.rounded ? .15*Math.min(width,height) : 0};
    if (iconSize) {
      // Keep the viewport still. Moving the path by whole pixels keeps opposite
      // sides of the miniature aligned to the same pixel grid.
      const left = Math.round((iconSize-width)/2), top = Math.round((iconSize-height)/2);
      attrs.transform = `translate(${left} ${top})`;
    } else {
      svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
    }
    svg.paperKey = null;
    if (svg.previousElementSibling?.classList.contains('cardstock')) svg.previousElementSibling.remove();
    const fill = node.fill || (node.type === 'text' ? 'transparent' : colors.white);
    const paper = node.fill_style==='cardstock' && fill!=='transparent';
    if (!iconSize || !paper) svg.querySelector('pattern')?.remove();
    else svg.querySelector('pattern:not(.paper-icon)')?.remove();
    let shape = svg.firstElementChild;
    if (shape?.localName !== tag) {
      shape = document.createElementNS(svg.namespaceURI, tag);
      svg.replaceChildren(shape);
    }
    for (const [key,value] of Object.entries(attrs)) shape.setAttribute(key,value);
    let paint = fill;
    if (node.fill_style==='striped' && fill!=='transparent') paint = stripeFill(svg,fill,iconSize);
    if (iconSize && paper) paint = paperIcon(svg,fill);
    shape.setAttribute('fill',paint);
    strokeShape(shape,node,stroke,iconSize);
    if (!iconSize && paper) cardstock(svg,node,width,height,inset);
  }

  function strokeShape(shape,node,stroke,iconSize) {
    shape.setAttribute('stroke', node.border_color || (node.type === 'text' ? 'transparent' : node.color || colors.ink));
    shape.setAttribute('stroke-width', stroke);
    shape.removeAttribute('stroke-linecap');
    shape.removeAttribute('stroke-dasharray');
    if (node.border_style === 'dashed') {
      shape.setAttribute('stroke-dasharray', iconSize ? '4 3' : `${4*stroke} ${3*stroke}`);
    }
    if (node.border_style === 'dotted') {
      shape.setAttribute('stroke-dasharray', `0 ${3*stroke}`);
      shape.setAttribute('stroke-linecap','round');
    }
  }

  // Capture quick taps and keyboard activation before a control changes its contents.
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  document.addEventListener('click', event => {
    const button = event.target.closest('button:enabled, .options [role=option]');
    if (!button || reducedMotion.matches) return;
    const scale = getComputedStyle(button).getPropertyValue('--press-scale');
    button.animate([{scale}, {scale:'1'}], {duration:110, easing:'ease-out'});
  }, true);

  // Keep the native range for pointer, keyboard and assistive input. Only
  // the drawing shrinks, so dragging to either endpoint stays accurate.
  function slider(input) {
    const track = document.createElement('span');
    track.className = 'slider';
    track.innerHTML = `<svg height="24" aria-hidden="true" fill="currentColor">
      <rect y="9" width="100%" height="6" rx="3" opacity=".32"/>
      <rect y="9" width="0%" height="6" rx="3" opacity=".85"/>
      <circle cx="0%" cy="12" r="7.5"/>
    </svg>`;
    const [, filled, thumb] = track.firstElementChild.children;
    input.replaceWith(track);
    track.append(input);
    function sync() {
      const min = Number(input.min || 0), max = Number(input.max || 100);
      const progress = input.disabled || max <= min ? '0%' : 100 * (input.valueAsNumber - min) / (max - min) + '%';
      filled.setAttribute('width', progress);
      thumb.setAttribute('cx', progress);
    }
    sync();
    return sync;
  }

  const closeIcon = document.getElementById('files-close').firstElementChild;
  function init(root) {
    root.querySelectorAll('.close-button:empty').forEach(button=>button.append(closeIcon.cloneNode(true)));
    root.querySelectorAll('select,input[data-suggestions]').forEach(dropdown);
  }

  // Keep a form's options and values as the source of truth, including dynamically
  // generated column names. Only the button and listbox are visible to users.
  let serial = 0;
  const controls = new WeakMap();
  function sync(field) {
    const button = controls.get(field);
    if (button) button.textContent = field.selectedOptions[0]?.text || field.value;
  }
  function dropdown(field) {
    const editable = field.tagName === 'INPUT';
    const trigger = editable ? field : document.createElement('button');
    const name = field.getAttribute('aria-label') || field.labels[0].firstChild.textContent.trim();
    if (!editable) {
      field.hidden = true;
      trigger.type = 'button';
      trigger.className = 'dropdown';
      trigger.setAttribute('aria-label',name);
      field.after(trigger);
      controls.set(field,trigger);
      sync(field);
    }
    const list = document.createElement('div');
    list.id = 'options-' + ++serial;
    list.className = 'options';
    list.popover = 'auto';
    list.setAttribute('role','listbox');
    list.setAttribute('aria-label',name);
    const dialog = field.closest('dialog');
    (dialog || document.body).append(list);
    trigger.setAttribute('role','combobox');
    trigger.setAttribute('aria-controls',list.id);
    trigger.setAttribute('aria-expanded','false');
    if (editable) trigger.setAttribute('aria-autocomplete','list');
    const opened = () => list.matches(':popover-open');
    let active;
    function highlight(index) {
      active?.classList.remove('highlight');
      active = list.children[index];
      if (active) {
        active.classList.add('highlight');
        trigger.setAttribute('aria-activedescendant',active.id);
        active.scrollIntoView({block:'nearest'});
      } else trigger.removeAttribute('aria-activedescendant');
    }
    function choose(item) {
      if (!item) return;
      field.value = item.dataset.value;
      sync(field);
      list.hidePopover();
      trigger.focus({preventScroll:true});
      field.dispatchEvent(new Event('input',{bubbles:true}));
      field.dispatchEvent(new Event('change',{bubbles:true}));
    }
    function show() {
      const choices = editable
        ? field.suggestions.filter(value=>value.toLowerCase().includes(field.value.toLowerCase())).map(value=>({value,text:value}))
        : Array.from(field.options);
      if (!choices.length) {
        list.hidePopover();
        return;
      }
      list.replaceChildren(...choices.map(({text,value},index)=>{
        const item = document.createElement('div');
        item.textContent = text;
        item.dataset.value = value;
        item.id = list.id+'-'+index;
        item.setAttribute('role','option');
        item.setAttribute('aria-selected',String(value===field.value));
        item.onclick = () => choose(item);
        return item;
      }));
      position();
      if (!opened()) list.showPopover();
      trigger.setAttribute('aria-expanded','true');
      highlight(editable ? -1 : field.selectedIndex);
    }
    function position() {
      const rect = trigger.getBoundingClientRect();
      const below = innerHeight-rect.bottom-12, above = rect.top-12;
      const up = below < Math.min(250,list.childElementCount*32+10) && above > below;
      const width = Math.min(innerWidth-16,Math.max(155,rect.width));
      Object.assign(list.style,{
        width:width+'px', left:Math.max(8,Math.min(rect.left,innerWidth-width-8))+'px',
        maxHeight:Math.min(250,up ? above : below)+'px',
        top:up ? 'auto' : rect.bottom+4+'px', bottom:up ? innerHeight-rect.top+4+'px' : 'auto'
      });
    }
    // Loading a different array can resize a centered dialog while typing a path.
    if (editable && dialog) {
      const observer = new ResizeObserver(() => { if (opened()) position(); });
      observer.observe(dialog);
      dialog.addEventListener('close',()=>observer.disconnect(),{once:true});
    }
    list.onpointerdown = event=>event.preventDefault();
    list.ontoggle = () => {
      if (!opened()) {
        trigger.setAttribute('aria-expanded','false');
        highlight(-1);
      }
    };
    trigger.onclick = () => {
      if (opened() && !editable) list.hidePopover();
      else show();
    };
    if (editable) trigger.oninput = event => { if (event.isTrusted) show(); };
    trigger.onkeydown = event => {
      if (event.key === 'Tab') { list.hidePopover(); return; }
      if (event.key === 'Escape' && opened()) list.hidePopover();
      else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        if (!opened()) show();
        else {
          const index = active ? Array.from(list.children).indexOf(active) : -1;
          highlight(Math.max(0,Math.min(list.children.length-1,index+(event.key==='ArrowDown'?1:-1))));
        }
      } else if (opened() && (event.key === 'Enter' || (!editable && event.key === ' '))) {
        choose(active);
        list.hidePopover();
      } else if (opened() && !editable && (event.key==='Home' || event.key==='End')) {
        highlight(event.key==='Home' ? 0 : list.children.length-1);
      } else return;
      event.preventDefault();
      event.stopPropagation();
    };
  }
  function dismiss(event) {
    if (event.target.matches?.('.options')) return;
    document.querySelectorAll('.options:popover-open').forEach(list=>list.hidePopover());
  }
  document.addEventListener('scroll',dismiss,true);
  window.addEventListener('resize',dismiss);
  function openDialog(dialog) {
    if (dialog.open) return;
    dialog.showModal();
    // Browsers can focus the first button even with autofocus on the dialog.
    dialog.focus({preventScroll:true});
  }

  init(document);
  return {colors, palette, series:[colors.blue,colors.sienna,colors.yellow,colors.red,colors.ink], drawShape, init, sync, slider, colorPicker, openDialog};
})();
