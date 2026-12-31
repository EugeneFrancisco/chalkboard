'use strict';
const Metrics = (() => {
  const palette = [...Design.series, '#168671', '#8854ae', '#277cb5'];
  const format = d3.format('.5~g');
  function kind(name) {
    const lower = name.toLowerCase();
    if (lower.startsWith('events.out.tfevents.') && !lower.endsWith('.profile-empty')) return 'tensorboard';
    if (lower === 'wandb-history.jsonl' || /^run-.*\.wandb$/.test(lower)) return 'wandb';
  }

  function chooseMetrics(series, tags, save) {
    const selected = new Set(tags);
    const dialog = document.createElement('dialog');
    dialog.className = 'metric-picker';
    dialog.setAttribute('aria-label', 'Choose metrics');
    dialog.innerHTML = `
      <div class="dialog-heading">Choose metrics<button class="close-button" aria-label="Close"></button></div>
      <input type="search" placeholder="Find a metric" aria-label="Find a metric">
      <section></section>
      <div class="dialog-footer"><span></span><button class="primary">Apply</button></div>`;
    document.body.append(dialog);
    Design.init(dialog);
    const search = dialog.querySelector('input'), list = dialog.querySelector('section');
    const apply = dialog.querySelector('.primary'), count = dialog.querySelector('span');
    dialog.querySelector('.close-button').onclick = () => dialog.close();
    dialog.onclose = () => dialog.remove();
    apply.onclick = () => {
      dialog.close();
      save([...selected]);
    };
    // Keep requested tags available even if they haven't been logged yet.
    const entries = new Map(series.map(s => [s.tag, s]));
    for (const tag of tags) if (!entries.has(tag)) entries.set(tag, null);
    function sync() {
      count.textContent = selected.size + ' of 8 selected';
      apply.disabled = !selected.size;
      for (const input of list.querySelectorAll('input')) {
        input.checked = selected.has(input.value);
        input.disabled = !input.checked && selected.size >= 8;
      }
    }
    for (const [tag, item] of entries) {
      const row = document.createElement('div');
      row.innerHTML = '<label><input type="checkbox"><span></span></label><small></small><button>Only</button>';
      const input = row.querySelector('input');
      input.value = tag;
      row.querySelector('span').textContent = tag;
      row.querySelector('small').textContent = item ? format(item.points.at(-1)[1]) : 'Waiting';
      input.onchange = () => {
        if (input.checked) selected.add(tag);
        else selected.delete(tag);
        sync();
      };
      row.querySelector('button').onclick = () => { selected.clear(); selected.add(tag); sync(); };
      list.append(row);
    }
    search.oninput = () => {
      const query = search.value.trim().toLowerCase();
      for (const row of list.children) row.hidden = !row.querySelector('input').value.toLowerCase().includes(query);
    };
    sync();
    Design.openDialog(dialog);
  }

  // The exponential average follows log order, before clipping to the visible
  // range. Zooming into the middle of a run must not restart the average.
  function traces(series, settings, tags, smoothing) {
    const elapsed = settings.x_axis === 'elapsed';
    const start = elapsed && d3.min(series, s => d3.min(s.points, p => p[2]));
    return tags.map((tag, index) => {
      const source = series.find(s => s.tag === tag);
      let average;
      const points = (source?.points || []).map(([step, raw, time]) => {
        average = average === undefined ? raw : average * smoothing + raw * (1 - smoothing);
        const x = elapsed ? (time === null ? null : time - start) : step;
        return {step, x, raw, y:average};
      });
      const color = Object.hasOwn(settings.colors || {}, tag) ? settings.colors[tag] : palette[index];
      return {tag, color, points};
    });
  }

  function plot(chart, lines, settings, smoothing, message) {
    chart.replaceChildren();
    const width = chart.clientWidth, height = chart.clientHeight;
    if (width < 120 || height < 80) return;
    const elapsed = settings.x_axis === 'elapsed';
    const range = settings.x_range;
    const visible = p => Number.isFinite(p.x) && (!range || (p.x >= range[0] && p.x <= range[1]));
    const valid = v => Number.isFinite(v) && (!settings.log_y || v > 0);
    const points = lines.flatMap(l => l.points.filter(visible));
    const values = points.flatMap(p => [p.raw, p.y]).filter(valid);
    if (!values.length) {
      if (message.textContent) return;
      message.textContent = !lines.some(l => l.points.length) ? 'Waiting for scalar metrics…'
        : range && !points.length ? 'No samples in this range'
        : !points.length ? 'No timestamps for these metrics' : 'Log scale requires positive values';
      return;
    }
    const [x0, x1] = range || d3.extent(points, p => p.x);
    const [y0, y1] = d3.extent(values);
    const padding = y0 === y1 ? Math.abs(y0) * .05 || 1 : (y1 - y0) * .06;
    const x = d3.scaleLinear().domain(x0 === x1 ? [x0-1, x1+1] : [x0,x1]).range([61,width-24]);
    const y = settings.log_y ? d3.scaleLog().domain([y0/1.2,y1*1.2])
      : d3.scaleLinear().domain([y0-padding, y1+padding]);
    y.range([height-30, 12]);
    const svg = d3.select(chart).append('svg').attr('viewBox', [0,0,width,height])
      .attr('role','img').attr('aria-label', lines.map(l => l.tag).join(', ') + (elapsed ? ' by elapsed seconds' : ' by step'));
    const xticks = Math.max(2, Math.floor((width-80)/80));
    const yticks = Math.max(2, Math.floor(height/45));
    const xFormat = x.tickFormat(xticks, '~s');
    svg.append('g').attr('transform','translate(0,' + y.range()[0] + ')')
      .call(d3.axisBottom(x).ticks(xticks).tickFormat(v => xFormat(v) + (elapsed ? 's' : '')).tickSize(0).tickPadding(9));
    svg.append('g').attr('transform','translate(61,0)')
      .call(d3.axisLeft(y).ticks(yticks, settings.log_y ? '.3~s' : '~s').tickSize(85-width).tickPadding(9));
    svg.selectAll('.domain').remove();
    svg.selectAll('.tick line').attr('stroke', v => v === 0 ? '#c8cfca' : '#e9ece9');
    svg.selectAll('g').attr('font-family',null).attr('font-size',null);
    for (const line of lines) {
      const draw = key => d3.line().defined(p => visible(p) && valid(p[key]))
        .x(p => x(p.x)).y(p => y(p[key]))(line.points);
      if (smoothing) svg.append('path').attr('class','metric-raw').attr('d',draw('raw')).attr('stroke',line.color);
      svg.append('path').attr('class','metric-line').attr('d',draw('y')).attr('stroke',line.color);
      const last = line.points.findLast(p => visible(p) && valid(p.y));
      if (last) svg.append('circle').attr('cx',x(last.x)).attr('cy',y(last.y)).attr('r',3).attr('fill',line.color);
    }
    const cursor = svg.append('g').attr('display','none');
    const guide = cursor.append('line').attr('y1',12).attr('y2',height-30).attr('stroke','#979e97').attr('stroke-dasharray','3 3');
    const tip = document.createElement('div');
    tip.className = 'metric-tooltip';
    tip.hidden = true;
    chart.append(tip);
    const band = svg.append('rect').attr('y',12).attr('height',height-42).attr('fill','#120a8f').attr('opacity',.1);
    function position(event) {
      const box = chart.getBoundingClientRect();
      return Math.max(61, Math.min(width-24, (event.clientX-box.left)*width/box.width));
    }
    function hover(event) {
      tip.hidden = !event;
      cursor.attr('display',event ? null : 'none');
      if (!event) return;
      const px = position(event), target = x.invert(px);
      guide.attr('x1',px).attr('x2',px);
      cursor.selectAll('circle').remove();
      tip.replaceChildren();
      for (const {points,tag,color} of lines) {
        const p = d3.least(points, p => visible(p) ? Math.abs(p.x-target) : NaN);
        if (!p) continue;
        if (valid(p.y)) cursor.append('circle').attr('cx',x(p.x)).attr('cy',y(p.y)).attr('fill',color).attr('r',4);
        const row = document.createElement('div');
        row.style.borderColor = color;
        row.textContent = tag + ' · ' + (elapsed ? format(p.x)+' s' : 'Step '+p.x)
          + ' · ' + format(p.raw) + (smoothing ? ' · EMA ' + format(p.y) : '');
        tip.append(row);
      }
      tip.style.left = Math.max(0, px > width/2 ? px-tip.offsetWidth-10 : px+10) + 'px';
    }
    return {x, position, hover, band};
  }

  function mount(content, node, save) {
    content.classList.add('metric-card');
    content.innerHTML = `
      <header><strong></strong><span></span><small></small><button aria-label="Choose metrics">Metrics
        <svg viewBox="0 0 16 16"><path d="m4 6 4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>
      </button></header>
      <div class="metric-legend"></div>
      <div class="metric-chart"></div>
      <div class="metric-message"></div>
      <footer>
        <div class="metric-axis"><button>Step</button><button title="Elapsed seconds">Time</button></div>
        <button title="Logarithmic Y axis">Log Y</button>
        <label>Smoothing<input aria-label="Smoothing" type="range" min="0" max="0.99" step="0.01"><span></span></label>
        <button aria-label="Zoom to range" title="Zoom to range">
          <svg viewBox="0 0 20 20"><circle cx="8.5" cy="8.5" r="6"/><path d="M13 13l5 5M6 8.5h5M8.5 6v5"/></svg>
        </button>
        <button aria-label="Reset zoom" title="Reset zoom">
          <svg viewBox="0 0 20 20"><path d="M3 8a7 7 0 1 1 1 6M3 3v5h5"/></svg>
        </button>
      </footer>`;
    const [header, legend, chart, message, footer] = content.children;
    const [name, run, latest, picker] = header.children;
    const [step, elapsed, log, zoom, reset] = footer.querySelectorAll('button');
    const slider = footer.querySelector('input'), amount = footer.querySelector('span');
    const syncProgress = Design.slider(slider);
    const folder = node.source.path.split('/').at(-2);
    name.textContent = node.type === 'tensorboard' ? 'TensorBoard' : 'W&B';
    run.textContent = node.type === 'wandb' && /\.wandb$/i.test(node.source.name)
      ? node.source.name.slice(0,-6) : folder || node.source.name;
    run.title = node.source.path;
    let settings = {}, series = [], tags = [], warning = '', status = 'Loading metrics…';
    let version, queued, loading = false;
    let axes, drag, preview, zooming = false;
    const controller = new AbortController();
    const pressed = (button, active) => button.setAttribute('aria-pressed', !!active);
    const choose = () => {
      if (!picker.disabled) chooseMetrics(series, tags, tags => save({...settings, tags}));
    };
    picker.onclick = choose;
    function axis(x_axis) {
      const {x_range, ...rest} = settings;
      save({...rest, x_axis});
    }
    step.onclick = () => { if (settings.x_axis === 'elapsed') axis('step'); };
    elapsed.onclick = () => { if (settings.x_axis !== 'elapsed') axis('elapsed'); };
    log.onclick = () => save({...settings, log_y:!settings.log_y});
    slider.oninput = () => { preview = slider.valueAsNumber; draw(); };
    slider.onchange = () => { preview = undefined; save({...settings, smoothing:slider.valueAsNumber}); };
    content.ondblclick = event => {
      if (event.target.closest('button,input,label')) event.stopPropagation();
    };
    function setZoom(active) {
      zooming = active;
      pressed(zoom, active);
      chart.classList.toggle('zooming', active);
      const wasDragging = !!drag;
      drag = null;
      axes?.band.attr('width',0);
      if (wasDragging) draw();
    }
    zoom.onclick = () => setZoom(!zooming);
    reset.onclick = () => {
      setZoom(false);
      const {x_range, ...rest} = settings;
      save(rest);
    };
    function beginZoom(event) {
      if (!zooming || !axes || !chart.contains(event.target)) return false;
      event.preventDefault();
      chart.setPointerCapture(event.pointerId);
      axes.hover(null);
      drag = {start:axes.position(event), id:event.pointerId};
      return true;
    }
    chart.onpointermove = event => {
      if (!axes) return;
      if (drag) {
        const px = axes.position(event);
        axes.band.attr('x',Math.min(px,drag.start)).attr('width',Math.abs(px-drag.start));
      } else if (!event.buttons) axes.hover(event);
    };
    chart.onpointerleave = () => axes?.hover(null);
    chart.onpointercancel = () => setZoom(false);
    chart.onpointerup = event => {
      if (drag?.id !== event.pointerId) return;
      const {start} = drag, end = axes.position(event);
      const bounds = [start,end].sort((a,b) => a-b).map(axes.x.invert);
      setZoom(false);
      if (Math.abs(start-end) >= 4 && bounds[1] > bounds[0]) save({...settings, x_range:bounds});
    };

    function draw() {
      if (drag) return;
      const smoothing = preview ?? settings.smoothing ?? 0;
      const timed = settings.x_axis === 'elapsed';
      tags = settings.tags?.length ? settings.tags : series.slice(0,1).map(s => s.tag);
      const lines = traces(series, settings, tags, smoothing);
      const lastStep = d3.max(lines, l => l.points.at(-1)?.step);
      latest.textContent = lastStep === undefined ? '' : 'Step ' + lastStep;
      picker.disabled = !series.length && !tags.length;
      pressed(step, !timed);
      pressed(elapsed, timed);
      pressed(log, settings.log_y);
      reset.disabled = !settings.x_range;
      slider.value = smoothing;
      syncProgress();
      amount.textContent = smoothing.toFixed(2);
      message.textContent = status;
      axes = plot(chart, lines, settings, smoothing, message);
      zoom.disabled = !axes;
      if (!axes && zooming) setZoom(false);
      // Key by tag so a poll cannot dismiss a native color picker.
      const items = d3.select(legend).selectAll('label').data(lines, l => l.tag).join(
        enter => {
          const item = enter.append('label');
          item.append('input').attr('type','color').on('change', (event,line) => {
            const colors = {...settings.colors, [line.tag]: event.target.value};
            save({...settings, colors});
          });
          item.append('b');
          item.append('span');
          return item;
        });
      items.select('input').attr('aria-label',l => 'Color for '+l.tag).property('value',l => l.color);
      items.select('b').text(l => l.tag);
      items.select('span').text(l => l.points.length ? format(l.points.at(-1).raw) : '—');
      items.attr('title',l => l.tag + (l.points.length ? ' · Latest raw value at step '+l.points.at(-1).step : ' · Waiting for data'));
      run.title = [node.source.path,warning].filter(Boolean).join('\n');
      run.classList.toggle('metric-warning', !!warning);
    }

    // Coalesce polls during a slow read. Cancelling on every append would
    // starve a continuously growing log if a read takes over two seconds.
    async function show(current) {
      if (JSON.stringify(settings) !== JSON.stringify(current.metrics)) {
        settings = current.metrics || {};
        draw();
      }
      if (current.source.version === version) return;
      version = current.source.version;
      queued = Chalkboard.sourceURL(current);
      if (loading) return;
      loading = true;
      const {signal} = controller;
      while (queued && !signal.aborted) {
        const url = queued;
        queued = null;
        try {
          const data = await Chalkboard.api(url, {signal});
          series = data.series;
          warning = data.warning || '';
          status = series.length ? '' : warning || 'Waiting for scalar metrics…';
        } catch (error) {
          if (signal.aborted) return;
          series = [];
          warning = '';
          status = error.message;
        }
        if (!signal.aborted) draw();
      }
      loading = false;
    }
    const observer = new ResizeObserver(draw);
    observer.observe(chart);
    return {show, choose, beginZoom, cancelZoom:() => setZoom(false),
      destroy() { controller.abort(); observer.disconnect(); }};
  }
  return {kind, mount};
})();
