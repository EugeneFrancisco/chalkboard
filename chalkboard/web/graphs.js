'use strict';
const Graphs = (() => {
  const palette = Design.series;
  const arrayFile = /\.np[yz]$/i;
  function link(node) {
    const file = node.source?.workspace_path;
    if (!file) return;
    if (node.source.kind === 'text' && /\.csv$/i.test(file)) return {file};
    if (node.source.kind === 'numpy' && arrayFile.test(file)) return {file, numpy:node.numpy};
  }
  // Parse only arithmetic. Board expressions never enter a JS evaluator.
  function compile(source) {
    const tokens = source.toLowerCase().match(/(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?|[a-z]+|[^\s]/g) || [];
    const functions = new Map(['sin','cos','tan','log','exp','abs','sqrt'].map(name => [name, Math[name]]));
    const precedence = new Map([['+',1],['-',1],['*',2],['/',2],['^',4]]);
    let i = 0;
    function expression(level) {
      const token = tokens[i++];
      let left;
      if (token === 'x') left = x => x;
      else if (token === 'pi') left = () => Math.PI;
      else if (token === 'e') left = () => Math.E;
      else if (Number.isFinite(Number(token))) left = () => Number(token);
      else if (token === '-' || token === '+') {
        const operand = expression(3);
        left = x => token === '-' ? -operand(x) : operand(x);
      } else if (token === '(' || functions.has(token)) {
        if (token !== '(' && tokens[i++] !== '(') throw Error('Use parentheses after ' + token);
        const inner = expression(0);
        if (tokens[i++] !== ')') throw Error('Missing closing parenthesis');
        left = token === '(' ? inner : x => functions.get(token)(inner(x));
      } else throw Error('Expected a number, x or a supported function.');
      while (precedence.get(tokens[i]) >= level) {
        const op = tokens[i++], a = left;
        const b = expression(precedence.get(op) + (op === '^' ? 0 : 1));
        left = x => {
          switch (op) {
            case '+': return a(x) + b(x);
            case '-': return a(x) - b(x);
            case '*': return a(x) * b(x);
            case '/': return a(x) / b(x);
            case '^': return a(x) ** b(x);
          }
        };
      }
      return left;
    }
    const fn = expression(0);
    if (i !== tokens.length) throw Error('Unexpected token: ' + tokens[i]);
    return fn;
  }

  function table(text, delimiter = ',') {
    const [headers, ...records] = d3.dsvFormat(delimiter).parseRows(text.replace(/^\uFEFF/, ''));
    if (!headers?.length || headers.some(h => !h.trim()) || new Set(headers).size !== headers.length)
      throw Error('Use unique column names in the first row.');
    const rows = records.filter(row => row.some(cell => cell.trim())).map(row => {
      if (row.length !== headers.length) throw Error('Check the number of cells in each row.');
      return Object.fromEntries(headers.map((h,i) => [h,row[i]]));
    });
    if (!rows.length || rows.length > 10000) throw Error('Use 1–10,000 data rows.');
    return rows;
  }

  async function readLink(file, numpy) {
    if (arrayFile.test(file)) {
      return Chalkboard.api(Chalkboard.apiURL('/api/file-preview', {
        path:file, numpy:JSON.stringify(numpy || {}), plot:1
      }));
    }
    if (!/\.csv$/i.test(file)) throw Error('Enter a workspace CSV path.');
    const url = Chalkboard.apiURL('/api/file-preview', {path:file});
    const response = await fetch(url);
    if (!response.ok) throw Error('Cannot read ' + file);
    const bytes = await response.arrayBuffer();
    if (bytes.byteLength > 1048576) throw Error('CSV exceeds 1 MiB.');
    return {rows:table(new TextDecoder('utf-8',{fatal:true}).decode(bytes))};
  }

  function plotRows(data) {
    if (data.plot_error) throw Error(data.plot_error);
    if (!data.rows.length) throw Error('No rows to plot.');
    return data.rows;
  }

  function numericColumn(rows, key) {
    return rows.every(row => row[key] != null && String(row[key]).trim() && Number.isFinite(+row[key]));
  }

  function plot(g, rows, width, height) {
    const marks = [];
    const blue = Design.colors.blue;
    const histogram = g.kind === 'histogram';
    const bar = g.kind === 'bar';
    const formula = g.kind === 'function';
    const color = g.color ? d => d.group : blue;
    const zero = {stroke:'currentColor',strokeOpacity:0.36};
    const crossesZero = (values, get) => d3.min(values,get) < 0 && d3.max(values,get) > 0;
    if (formula) {
      const fn = compile(g.expression);
      const min = g.min ?? -10, max = g.max ?? 10;
      if (!(min < max)) throw Error('Minimum must be below maximum.');
      const points = d3.range(801).map(i => {
        const x = min + (max-min)*i/800, y = fn(x);
        return {x, y:Number.isFinite(y) ? y : NaN};
      });
      if (!points.some(p => Number.isFinite(p.y))) throw Error('No real values in this domain.');
      if (min < 0 && max > 0) marks.push(Plot.ruleX([0],zero));
      if (crossesZero(points,d=>d.y)) marks.push(Plot.ruleY([0],zero));
      marks.push(Plot.line(points, {x:'x',y:'y',stroke:blue}));
    } else {
      const numericX = !bar && g.kind !== 'box' && numericColumn(rows,g.x);
      if (!rows.length || !Object.hasOwn(rows[0],g.x) || (g.color && !Object.hasOwn(rows[0],g.color)))
        throw Error('Check the selected columns.');
      if (histogram && !numericX) throw Error('Histograms need a numeric X column.');
      if (!histogram && !numericColumn(rows,g.y)) throw Error('Choose a numeric Y column.');
      const data = rows.map(row => ({
        x:numericX ? +row[g.x] : String(row[g.x]),
        y:+row[g.y], group:g.color ? String(row[g.color]) : undefined
      }));
      if (numericX && crossesZero(data,d=>d.x)) marks.push(Plot.ruleX([0],zero));
      if (!histogram && crossesZero(data,d=>d.y)) marks.push(Plot.ruleY([0],zero));
      if (g.kind === 'scatter') marks.push(Plot.dot(data,{x:'x',y:'y',fill:color,r:3.5,fillOpacity:0.78}));
      if (g.kind === 'line') {
        if (numericX) data.sort((a,b) => a.x-b.x);
        marks.push(Plot.line(data,{x:'x',y:'y',stroke:color,strokeWidth:2.2}));
      }
      if (g.kind === 'box') marks.push(Plot.boxY(data,{x:'x',y:'y',fill:color,fillOpacity:0.65}));
      if (bar) marks.push(Plot.barY(data,Plot.groupX({y:'sum'},{x:'x',y:'y',fill:color})));
      if (histogram) {
        const [lo,hi] = d3.extent(data,d=>d.x);
        const thresholds = lo === hi ? 1 : d3.range(1,g.bins ?? 15).map(i => lo+(hi-lo)*i/(g.bins ?? 15));
        marks.push(Plot.rectY(data,Plot.binX({y:'count'},{x:'x',thresholds,fill:color,inset:0.6})));
      }
    }
    return Plot.plot({
      width,height,marginLeft:66,marginRight:24,marginBottom:52,marginTop:14,
      style:{fontSize:'12px',fontFamily:'inherit',background:'white'},
      x:{labelAnchor:'center',labelArrow:false,tickPadding:7,labelOffset:44,label:formula?'x':g.x,ticks:Math.max(2,Math.floor(width/65)),
        domain:bar ? [...new Set(rows.map(row=>String(row[g.x])))] : undefined},
      y:{labelAnchor:'center',labelArrow:false,labelOffset:56,label:formula?'f(x)':histogram?'Count':g.y,grid:true,ticks:Math.max(2,Math.floor(height/45))},
      color:{type:'ordinal',range:palette,domain:g.color ? [...new Set(rows.map(row=>String(row[g.color])))] : undefined},
      marks
    });
  }

  function draw(host,g,rows) {
    const heading = document.createElement('strong');
    heading.textContent = g.title || (g.kind === 'function' ? 'f(x) = '+g.expression : g.kind);
    host.replaceChildren(heading);
    const legend = g.color ? document.createElement('div') : null;
    if (legend) {
      legend.className = 'graph-legend';
      for (const [i,label] of [...new Set(rows.map(row=>String(row[g.color])))].entries()) {
        const item = document.createElement('span');
        item.textContent = label;
        item.style.setProperty('--series',palette[i%palette.length]);
        legend.append(item);
      }
      host.append(legend);
    }
    const style = getComputedStyle(host);
    const width = host.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
    const height = host.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom)
      - heading.offsetHeight - (legend?.offsetHeight ?? 0);
    host.append(plot(g,rows,Math.max(240,width),Math.max(150,height)));
  }

  async function render(host,g) {
    try {
      const rows = g.file ? plotRows(await readLink(g.file,g.numpy)) : g.rows;
      const observer = new ResizeObserver(() => {
        try { draw(host,g,rows); }
        catch (error) { host.textContent = error.message; }
      });
      observer.observe(host);
      host.graphObserver = observer;
    } catch (error) { host.textContent = error.message; }
  }

  function edit(node, center, initial = {}) {
    const original = node?.graph || initial;
    const dialog = document.createElement('dialog');
    dialog.id = 'graph-editor';
    dialog.setAttribute('aria-labelledby','graph-title');
    dialog.innerHTML = `
      <form>
        <header class="dialog-heading"><h2 id="graph-title">Graph</h2><button type="button" class="close-button" aria-label="Close"></button></header>
        <section>
          <label>Plot<select name="kind"><option value="scatter">Scatterplot</option><option value="line">Line</option>
            <option value="bar">Bar plot</option><option value="histogram">Histogram</option><option value="box">Box plot</option><option value="function">Function</option></select></label>
          <label>Title<input name="title" maxlength="160" placeholder="Optional"></label>
          <label data-table>Data<select name="mode"><option value="rows">Type or paste</option>
            <option value="file">Link CSV</option><option value="numpy">Link NumPy</option></select></label>
          <label data-file>Workspace path<input name="file" data-suggestions autocomplete="off" placeholder="data/measurements.csv"></label>
          <div data-array hidden><div></div></div>
          <label data-rows>Table with headers · CSV or tabs<textarea name="rows" rows="6" spellcheck="false"></textarea></label>
          <div data-table class="channels">
            <label>X<select name="x"></select></label><label>Y<select name="y"></select></label>
            <label>Color<select name="color"></select></label>
            <label>Bins<input name="bins" type="number" min="1" max="200" value="15"></label>
          </div>
          <label data-math>f(x)<input name="expression" maxlength="256" value="sin(x)"></label>
          <div data-math class="channels"><label>Minimum<input type="number" step="any" name="min" value="-10"></label>
            <label>Maximum<input type="number" step="any" name="max" value="10"></label></div>
          <small data-math>Use x, pi, e, + − * / ^, sin, cos, tan, sqrt, abs, log and exp.</small>
        </section>
        <div class="graph-preview"></div>
        <footer class="dialog-footer"><span role="status"></span><button class="primary">Save graph</button></footer>
      </form>`;
    document.body.append(dialog);
    const form = dialog.querySelector('form'), fields = form.elements;
    const preview = dialog.querySelector('.graph-preview'), status = dialog.querySelector('[role=status]');
    const save = dialog.querySelector('.primary');
    const controls = dialog.querySelector('[data-array]');
    const sliceControls = controls.firstElementChild;
    for (const [key,value] of Object.entries(original)) {
      if (key !== 'rows' && key !== 'numpy') fields[key].value = value;
    }
    fields.mode.value = !original.file ? 'rows' : arrayFile.test(original.file) ? 'numpy' : 'file';
    fields.rows.value = original.rows ? d3.csvFormat(original.rows) : 'x,y,group\n1,3,A\n2,5,A\n3,4,B\n4,7,B';
    let files = [];
    function updateSuggestions() {
      const numpy = fields.mode.value === 'numpy';
      fields.file.placeholder = numpy ? 'data/measurements.npy' : 'data/measurements.csv';
      fields.file.suggestions = files.filter(file => (numpy ? arrayFile : /\.csv$/i).test(file));
    }
    updateSuggestions();
    Design.init(dialog);
    Chalkboard.api('/api/files').then(({entries}) => {
      files = entries.filter(e => !e.directory).map(e=>e.name);
      updateSuggestions();
    }).catch(()=>{ /* Manual paths remain available. */ });
    let recipe, generation = 0, timer, cachedData, slice = original.numpy;
    const paths = {[fields.mode.value]:fields.file.value};
    const choices = {x:original.x,y:original.y,color:original.color};
    function column(name, headers, fallback) {
      const select = fields[name];
      const previous = choices[name];
      select.replaceChildren(...headers.map(h=>new Option(h || 'None',h)));
      select.value = headers.includes(previous) ? previous : fallback;
      Design.sync(select);
      return select.value;
    }
    async function refresh() {
      const current = ++generation;
      const kind = fields.kind.value, math = kind === 'function', linked = fields.mode.value !== 'rows';
      const numpy = fields.mode.value === 'numpy';
      const histogram = kind === 'histogram';
      const show = (selector, visible) => dialog.querySelectorAll(selector).forEach(el=>el.hidden=!visible);
      show('[data-math]',math);
      show('[data-table]',!math);
      show('[data-file]',!math && linked);
      show('[data-rows]',!math && !linked);
      controls.hidden = math || !numpy || !sliceControls.hasChildNodes();
      fields.y.parentElement.hidden = histogram;
      fields.bins.parentElement.hidden = !histogram;
      fields.bins.disabled = !histogram;
      save.disabled = true;
      status.textContent = '';
      const g = {kind,title:fields.title.value};
      try {
        let rows;
        if (math) {
          Object.assign(g,{expression:fields.expression.value,min:fields.min.valueAsNumber,max:fields.max.valueAsNumber});
        } else {
          if (linked) {
            const path = fields.file.value;
            g.file = path === original.file || fields.file.suggestions.includes(path) ? path : path.trim();
            if (numpy !== arrayFile.test(g.file))
              throw Error(numpy ? 'Enter a workspace .npy or .npz path.' : 'Enter a workspace CSV path.');
            if (!cachedData) {
              const data = await readLink(g.file,slice);
              if (current !== generation) return;
              cachedData = data;
              if (numpy) {
                controls.hidden = false;
                NumPy.controls(sliceControls,data,settings=>{
                  slice = settings;
                  cachedData = null;
                  schedule();
                });
              }
            }
            if (numpy) g.numpy = cachedData.numpy;
            rows = plotRows(cachedData);
          } else {
            const text = fields.rows.value;
            rows = g.rows = table(text,text.split('\n')[0].includes('\t') ? '\t' : ',');
          }
          const headers = Object.keys(rows[0]);
          // NumPy supplies an index alongside its data columns. Use two values
          // where possible, or plot a vector against its row index.
          const pair = numpy && headers.includes('c1');
          const defaultX = numpy ? (pair || histogram ? 'c0' : 'index') : headers[0];
          g.x = column('x',headers,defaultX);
          const defaultY = numpy ? (pair ? 'c1' : 'c0')
            : headers.slice(1).find(key=>numericColumn(rows,key)) || headers[1] || headers[0];
          const y = column('y',headers,defaultY);
          if (histogram) g.bins = fields.bins.valueAsNumber;
          else g.y = y;
          const color = column('color',['',...headers],'');
          if (color) g.color = color;
          status.textContent = rows.length+' rows';
        }
        draw(preview,g,rows);
        recipe = g;
        save.disabled = false;
      } catch (error) {
        if (current === generation) {
          preview.replaceChildren();
          status.textContent = error.message;
        }
      }
    }
    function schedule() {
      generation++;
      save.disabled = true;
      clearTimeout(timer);
      timer = setTimeout(refresh,120);
    }
    form.oninput = event => {
      if (controls.contains(event.target)) return;
      if (Object.hasOwn(choices,event.target.name)) choices[event.target.name] = event.target.value;
      if (event.target === fields.mode) {
        fields.file.value = paths[fields.mode.value] || '';
        updateSuggestions();
        cachedData = null;
      }
      if (event.target === fields.file) {
        paths[fields.mode.value] = fields.file.value;
        if (fields.mode.value === 'numpy')
          slice = fields.file.value === original.file ? original.numpy : undefined;
        cachedData = null;
        if (sliceControls.hasChildNodes()) NumPy.clear(sliceControls);
        controls.hidden = true;
      }
      schedule();
    };
    form.onsubmit = event => {
      event.preventDefault();
      if (save.disabled) return;
      const change = node ? {op:'update',id:node.id,changes:{graph:recipe}} :
        {op:'add',node:{type:'graph',graph:recipe,x:center.x-9,y:center.y-6,width:18,height:12}};
      dialog.close();
      Chalkboard.command(change,{selectAdded:!node});
    };
    dialog.querySelector('header button').onclick = () => dialog.close();
    dialog.onclose = () => { clearTimeout(timer); generation++; dialog.remove(); };
    Design.openDialog(dialog);
    refresh();
  }
  return {render,edit,link};
})();
