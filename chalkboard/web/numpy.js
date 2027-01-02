'use strict';
const NumPy = (() => {
  function make(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = text;
    return el;
  }

  // The shared dropdown puts each popup outside the zoomed board.
  function clear(host) {
    for (const button of host.querySelectorAll('.dropdown[aria-controls]'))
      document.getElementById(button.getAttribute('aria-controls'))?.remove();
    host.replaceChildren();
  }

  function controls(host, {numpy, keys, shape}, change) {
    clear(host);
    host.classList.add('numpy-controls');
    const {axes, indices} = numpy;
    function choice(label, options, current, update) {
      const group = make('div','numpy-choice');
      const select = make('select');
      select.setAttribute('aria-label',label);
      select.append(...options);
      select.value = current;
      select.onchange = () => { if (select.value !== String(current)) update(select.value); };
      group.append(make('span',null,label),select);
      host.append(group);
    }
    if (keys.length) choice('Array',keys.map(key=>new Option(key,key)),numpy.key,key=>change({key}));
    if (shape.length > 2) {
      for (const [slot, name] of ['Rows','Columns'].entries()) {
        const options = shape.map((size,i) => new Option('D'+(i+1)+' · '+size,i));
        choice(name,options,axes[slot],value => {
          const axis = Number(value), next = structuredClone(numpy);
          if (axis === axes[1-slot]) next.axes.reverse();
          else {
            next.axes[slot] = axis;
            delete next.indices[axis];
            next.indices[axes[slot]] = 0;
          }
          change(next);
        });
      }
      for (const [axis, index] of Object.entries(indices)) {
        const dimension = 'D' + (Number(axis)+1);
        const label = make('label','numpy-fixed',dimension);
        const field = make('span','numpy-index');
        const input = make('input');
        const max = shape[axis]-1, hint = max < 0 ? 'Empty' : '0–'+max;
        input.type = 'number';
        input.required = true;
        input.disabled = max < 0;
        input.min = 0;
        input.max = Math.max(0,max);
        input.step = 1;
        input.value = index;
        input.placeholder = hint;
        input.setAttribute('aria-label',dimension+' index');
        input.title = dimension+' index ('+hint+')';
        input.style.setProperty('--digits', Math.max(2,input.max.length));
        input.onfocus = () => input.select();
        input.onkeydown = event => {
          if (event.key === 'Escape') input.value = index;
          else if (event.key !== 'Enter') return;
          event.preventDefault();
          event.stopPropagation();
          if (input.reportValidity()) input.blur();
        };
        input.onchange = () => {
          if (!input.validity.valid) {
            input.value = index;
            return;
          }
          if (index !== input.valueAsNumber)
            change({...numpy, indices:{...indices,[axis]:input.valueAsNumber}});
        };
        field.append(input,make('span',null,hint));
        label.append(field);
        host.append(label);
      }
    }
    Design.init(host);
  }

  function grid(data) {
    if (!data.rows.length) return make('p',null,'Empty array');
    const table = make('table','workbook-grid');
    table.setAttribute('aria-label', data.numpy.key || 'NumPy array');
    const header = table.createTHead().insertRow();
    header.append(make('th'));
    data.rows[0].forEach((_, i) => header.append(make('th',null,data.column+i)));
    const body = table.createTBody();
    data.rows.forEach((row, i) => {
      const tr = body.insertRow();
      tr.append(make('th',null,data.row+i));
      row.forEach((value,j) => {
        const td = tr.insertCell();
        td.textContent = td.title = value;
        td.dataset.row = data.row+i;
        td.dataset.column = data.column+j;
      });
    });
    return table;
  }

  function mount(content, header, node) {
    const preview = make('div','file-preview numpy-view','Loading…');
    const settings = make('div'), pages = make('div','numpy-pages');
    const meta = make('small','numpy-meta');
    header.append(meta);
    content.append(preview,pages,settings);
    let request = 0;
    function change(numpy) {
      Chalkboard.command({op:'update',id:node.id,changes:{numpy}});
    }
    function pager(label, start, length, total, step, go) {
      if (length === total) return;
      const group = make('div');
      function arrow(delta, symbol, title, disabled) {
        const button = make('button',null,symbol);
        button.type = 'button';
        button.setAttribute('aria-label',title+' '+label);
        button.disabled = disabled;
        button.onclick = () => go(Math.max(0,start+delta*step));
        return button;
      }
      group.append(arrow(-1,'‹','Previous',!start),
        make('span',null,label+' '+start+'–'+(start+length-1)+' / '+total),
        arrow(1,'›','Next',start+length>=total));
      pages.append(group);
    }
    async function load(row=0,column=0) {
      const generation = ++request;
      const url = Chalkboard.sourceURL(node);
      url.searchParams.set('numpy', JSON.stringify(node.numpy || {}));
      url.searchParams.set('row',row);
      url.searchParams.set('column',column);
      try {
        const data = await Chalkboard.api(url);
        if (generation !== request || !content.isConnected) return;
        meta.title = meta.textContent = (data.shape.join(' × ') || 'Scalar')+' · '+data.dtype;
        preview.replaceChildren(grid(data));
        preview.scrollTo(0,0);
        pages.replaceChildren();
        pager('rows',row,data.rows.length,data.total_rows,128,i=>load(i,column));
        pager('columns',column,data.rows[0]?.length || 0,data.total_columns,32,j=>load(row,j));
        if (!settings.hasChildNodes()) controls(settings,data,change);
      } catch (error) {
        if (generation !== request || !content.isConnected) return;
        preview.textContent = error.message;
        if (Object.keys(node.numpy || {}).length) {
          const reset = make('button',null,'Reset slice');
          reset.onclick = () => change({});
          preview.append(reset);
        }
      }
    }
    return {ready:load(),destroy:()=>{request++;clear(settings);}};
  }

  return {mount, controls, clear};
})();
