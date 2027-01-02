'use strict';
// Search belongs to a viewer. Borrow its renderers and never commit temporary
// pages, sheets, or expansions as board commands.
window.ChalkboardFind = function({nodes, selection, renderedNodes, renderSelection, expandedPreview,
                                  fileIcon, centerResult, zoom, toast}) {
  const panel = document.getElementById('find-panel');
  const input = panel.querySelector('input'), scope = panel.querySelector('.find-scope span');
  const count = document.getElementById('find-count'), list = document.getElementById('find-results');
  let ids = new Set(), query, sources = [], results = [], index = -1, visit, run, skipped;
  let navigation = Promise.resolve();
  const matching = new Set();

  function open(selected = selection()) {
    const next = new Set(selected);
    if (ids.size !== next.size || selected.some(id => !ids.has(id))) clear();
    ids = next;
    scope.textContent = ids.size
      ? ids.size + ' selected node' + (ids.size === 1 ? '' : 's') + ' from the Chalkboard'
      : 'whole Chalkboard';
    panel.hidden = false;
    input.focus({preventScroll:true});
    input.select();
  }

  // Keep offsets in the original text, including across inline formatting.
  function textBlocks(root) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const blocks = [];
    for (let part; (part = walker.nextNode());) {
      if (part.parentElement.closest('.katex-mathml, script, style')) continue;
      const parent = part.parentElement.closest('p,li,td,th,h1,h2,h3,h4,h5,h6,pre,blockquote') || root;
      if (blocks.at(-1)?.parent !== parent) blocks.push({parent, text:'', parts:[]});
      const block = blocks.at(-1);
      block.parts.push({part, start:block.text.length});
      block.text += part.data;
    }
    return blocks;
  }

  function rangeFor(parts, start, end) {
    // Fenced code can have thousands of syntax spans in one block.
    function at(offset) {
      let lo = 0, hi = parts.length;
      while (lo + 1 < hi) {
        const mid = (lo+hi) >>> 1;
        if (parts[mid].start > offset) hi = mid;
        else lo = mid;
      }
      return parts[lo];
    }
    const a = at(start), b = at(end-1);
    if (!a || !b || end > b.start + b.part.length) return;
    const range = document.createRange();
    range.setStart(a.part, start - a.start);
    range.setEnd(b.part, end - b.start);
    return range;
  }

  function collect(source, text, location = {}) {
    for (const match of text.matchAll(source.pattern)) {
      const start = match.index, end = start + match[0].length;
      source.hits.push({source, text, start, end, ...location});
    }
  }

  async function workbook(source, signal) {
    const office = source.element.officeView, current = office.current();
    for (let sheet = 0; sheet < current.sheets.length; sheet++) {
      signal.throwIfAborted();
      const data = sheet === current.active ? current : await office.fetchSheet(sheet);
      for (const [key, cell] of Object.entries(data.cells)) {
        const [row, column] = key.split(':').map(Number);
        const neighbor = delta => data.cells[row + ':' + (column + delta)]?.text;
        const label = data.sheets[sheet] + ' · ' + ChalkboardOffice.columnName(column) + row;
        collect(source, cell.text, {sheet, row, column, label, before:neighbor(-1), after:neighbor(1)});
      }
    }
  }

  async function slides(source, signal) {
    for (let page = 1; ; page++) {
      signal.throwIfAborted();
      const data = await source.element.documentView.fetchSlide(page, signal);
      let line = 0;
      function paragraph(item) {
        const text = (item.bullet ? item.bullet + ' ' : '') + item.runs.map(r => r.text).join('');
        collect(source, text, {page, line:line++, label:'Slide ' + page});
      }
      for (const item of data.elements) {
        item.paragraphs?.forEach(paragraph);
        for (const row of item.table || []) for (const cell of row) cell.forEach(paragraph);
      }
      if (page >= data.count) break;
    }
  }

  async function pdfPages(source, signal) {
    const doc = await source.element.documentView.document();
    const {Util} = await import('/vendor/pdf.min.mjs');
    const measure = document.createElement('canvas').getContext('2d');
    for (let page = 1; page <= doc.numPages; page++) {
      signal.throwIfAborted();
      const pdfPage = await doc.getPage(page);
      const viewport = pdfPage.getViewport({scale:1});
      const {items, styles} = await pdfPage.getTextContent();
      let text = '';
      const runs = [];
      for (const item of items) {
        if (item.str) runs.push({start:text.length, item});
        text += (item.str || '') + (item.hasEOL ? ' ' : '');
      }
      const first = source.hits.length;
      collect(source, text, {page, label:'Page ' + page});
      // Map each matching substring onto its PDF.js text runs. Store relative
      // rectangles so canvas repaints, virtualization and zoom need no new parse.
      let cursor = 0;
      for (const hit of source.hits.slice(first)) {
        hit.boxes = [];
        while (cursor < runs.length && runs[cursor].start + runs[cursor].item.str.length <= hit.start) cursor++;
        for (let i = cursor; i < runs.length && runs[i].start < hit.end; i++) {
          const {item, start} = runs[i], style = styles[item.fontName];
          const [a,b,c,d,x,y] = Util.transform(viewport.transform, item.transform);
          const angle = Math.atan2(b,a), height = Math.hypot(c,d), ascent = (style.ascent || .8) * height;
          measure.font = '100px ' + style.fontFamily;
          const unit = item.width / (measure.measureText(item.str).width || 1);
          const from = Math.max(0, hit.start-start), to = hit.end-start;
          const left = unit * measure.measureText(item.str.slice(0,from)).width;
          const width = unit * measure.measureText(item.str.slice(from,to)).width;
          const offset = item.dir === 'rtl' ? item.width-left-width : left;
          hit.boxes.push({
            left:100*(x + offset*Math.cos(angle) + ascent*Math.sin(angle))/viewport.width + '%',
            top:100*(y + offset*Math.sin(angle) - ascent*Math.cos(angle))/viewport.height + '%',
            width:100*width/viewport.width + '%', height:100*height/viewport.height + '%',
            transform:'rotate(' + angle + 'rad)'
          });
        }
      }
      pdfPage.cleanup();
    }
  }

  async function scan(source, signal) {
    const {element, node} = source;
    await (element.officeView?.ready || element.previewReady);
    signal.throwIfAborted();
    if (node.type === 'pdf') return pdfPages(source, signal);
    if (node.type === 'powerpoint') return slides(source, signal);
    if (node.source?.kind === 'excel') return workbook(source, signal);
    const draft = element.querySelector('.markdown-source');
    // Textareas cannot display CSS highlights. Keep the native draft, selection
    // and undo history intact behind a temporary read-only copy.
    if (draft) {
      const mirror = document.createElement('div');
      mirror.className = 'markdown-source find-draft';
      mirror.textContent = draft.value;
      draft.after(mirror);
      mirror.scrollTop = draft.scrollTop;
      draft.hidden = true;
      source.draft = draft;
      source.mirror = mirror;
    }
    const root = source.mirror || element.querySelector('.node-text-value, .file-preview');
    if (root?.dataset.unavailable) throw Error('Preview unavailable');
    if (!root) return;
    const cells = node.type === 'numpy' ? root.querySelectorAll('td') :
      node.source?.kind === 'word' ? root.querySelectorAll('.word-block') : [root];
    for (const cell of cells) {
      for (const {text, parts} of textBlocks(cell)) collect(source, text, {parts});
    }
  }

  function paint() {
    const normal = new Highlight(), current = new Highlight();
    current.priority = 1;
    for (const source of sources) {
      const {element, hits} = source;
      if (!hits.length) continue;
      const pages = new Map();
      for (const frame of element.querySelectorAll('[data-page]:has(canvas, .slide-page)')) {
        frame.querySelectorAll('.pdf-match').forEach(el => el.remove());
        pages.set(Number(frame.dataset.page), {frame, lines:frame.querySelectorAll('.slide-line')});
      }
      const grid = element.querySelector('.workbook-grid');
      for (const hit of hits) {
        const active = hit === results[index];
        if (hit.parts && hit.target) {
          (active ? current : normal).add(hit.target);
          continue;
        }
        let parts = hit.parts;
        hit.target = null;
        if (hit.sheet !== undefined) {
          if (element.officeView.current()?.active !== hit.sheet) continue;
          const cell = grid?.rows[hit.row]?.cells[hit.column];
          if (!cell?.firstChild) continue;
          parts = [{part:cell.firstChild,start:0}];
        }
        if (hit.page) {
          const page = pages.get(hit.page);
          if (!page) continue;
          if (hit.boxes) {
            for (const box of hit.boxes) {
              const mark = document.createElement('span');
              mark.className = active ? 'pdf-match current' : 'pdf-match';
              Object.assign(mark.style, box);
              page.frame.append(mark);
              hit.target ||= mark;
            }
          } else if (page.lines[hit.line]) parts = textBlocks(page.lines[hit.line])[0]?.parts;
        }
        if (!parts) continue;
        const range = rangeFor(parts, hit.start, hit.end);
        if (range) {
          (active ? current : normal).add(range);
          hit.target = range;
        }
      }
    }
    CSS.highlights.set('find-match', normal);
    CSS.highlights.set('find-current', current);
  }

  function snippet(hit) {
    const {text,start,end} = hit;
    const extra = Math.max(0, Math.floor((80 - (end-start))/2));
    return {
      prefix:(start > extra && extra ? '…' : '') + text.slice(Math.max(0,start-extra),start),
      match:text.slice(start,end),
      suffix:text.slice(end,end+extra) + (end+extra < text.length && extra ? '…' : '')
    };
  }

  function card(hit, position) {
    const {node} = hit.source;
    const button = document.createElement('button');
    button.className = 'find-result';
    button.onclick = () => go(position);
    const header = document.createElement('span');
    header.className = 'find-label';
    if (node.source) {
      const icon = new Image(), path = document.createElement('span');
      icon.src = fileIcon(node.source.name, node.type);
      icon.alt = '';
      path.title = path.textContent = node.source.workspace_path || node.source.name;
      if (hit.label) {
        const label = document.createElement('small');
        label.textContent = hit.label;
        header.append(label);
      }
      header.append(icon,path);
    } else {
      const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
      svg.setAttribute('viewBox','0 0 24 24');
      const ratio = Math.max(1/3,Math.min(3,node.width/node.height));
      Design.drawShape(svg,node,Math.round(24*Math.min(1,ratio)),Math.round(24*Math.min(1,1/ratio)),24);
      if (node.type === 'text') {
        const letter = document.createElementNS(svg.namespaceURI,'text');
        letter.setAttribute('x', '12');
        letter.setAttribute('y', '18');
        letter.setAttribute('text-anchor', 'middle');
        letter.setAttribute('fill', node.font_color || Design.colors.ink);
        letter.textContent = 'T';
        svg.append(letter);
      }
      header.append(svg);
    }
    const context = document.createElement('span'), mark = document.createElement('mark');
    const {prefix, match, suffix} = snippet(hit);
    mark.textContent = match;
    context.append(prefix, mark, suffix);
    button.append(header);
    if (hit.sheet === undefined) button.append(context);
    else {
      const row = document.createElement('span');
      row.className = 'find-cells';
      let room = 32 - hit.text.length;
      for (const value of [hit.before, context, hit.after]) {
        if (value === context) row.append(context);
        else if (value && value.length < room) {
          const cell = document.createElement('span');
          cell.textContent = value;
          row.append(cell);
          room -= value.length + 3;
        }
      }
      button.append(row);
    }
    return button;
  }

  // Append long result lists in batches, keeping keyboard order independent of scrolling.
  function appendCards(until = list.children.length + 80) {
    const fragment = document.createDocumentFragment();
    for (let i = list.children.length; i < Math.min(until,results.length); i++) fragment.append(card(results[i],i));
    list.append(fragment);
  }
  list.onscroll = () => {
    if (list.scrollTop + list.clientHeight >= list.scrollHeight - 150) appendCards();
  };

  function updateCount() {
    const total = results.length;
    const progress = index < 0 ? '' : (index + 1) + ' of ';
    count.textContent = progress + (total ? total + (total === 1 ? ' match' : ' matches') : 'No matches')
      + (skipped ? ' · ' + skipped + ' unavailable' : '');
  }

  function capture(source) {
    const {element} = source;
    const view = source.mirror || element.querySelector('.file-preview');
    const page = element.documentView?.currentPage();
    const sheet = element.officeView?.current()?.active;
    const tabs = element.querySelector('.office-tabs');
    const left = view?.scrollLeft, top = view?.scrollTop, tabLeft = tabs?.scrollLeft;
    const nestedOffsets = new Map();
    return {source,view,nestedOffsets,async restore() {
      if (!element.isConnected) return;
      if (source.temporary) element.hidden = true;
      if (page) await element.documentView.reveal(page);
      if (sheet !== undefined && sheet !== element.officeView.current()?.active) await element.officeView.show(sheet);
      for (const [part, offset] of nestedOffsets) part.scrollTo(...offset);
      if (tabs) tabs.scrollLeft = tabLeft;
      if (view) view.scrollTo(left,top);
    }};
  }

  async function reveal(hit, signal) {
    const {source} = hit, {node, element} = source;
    if (visit && visit.source !== source) {
      await visit.restore();
      visit = null;
    }
    if (signal.aborted || hit !== results[index] || !element.isConnected) return;
    visit ||= capture(source);
    if (source.temporary) element.hidden = false;
    const destination = source.temporary ? node : nodes().find(n => n.id === node.id);
    if (!destination) return;
    centerResult(destination, panel.getBoundingClientRect());
    if (hit.page) await element.documentView.reveal(hit.page);
    if (hit.sheet !== undefined && element.officeView.current()?.active !== hit.sheet)
      await element.officeView.show(hit.sheet);
    if (signal.aborted || hit !== results[index]) return;
    paint();
    const {view} = visit;
    if (view && hit.target) {
      const inner = hit.target.startContainer?.parentElement.closest('td, .markdown pre, .katex-display');
      if (inner && inner.scrollWidth > inner.clientWidth) {
        if (!visit.nestedOffsets.has(inner)) visit.nestedOffsets.set(inner,[inner.scrollLeft,inner.scrollTop]);
        const match = hit.target.getBoundingClientRect(), bounds = inner.getBoundingClientRect();
        inner.scrollLeft += (match.left + match.width/2 - bounds.left - bounds.width/2)/zoom();
      }
      const bounds = view.getBoundingClientRect(), match = hit.target.getBoundingClientRect();
      view.scrollBy((match.left + match.width/2 - bounds.left - bounds.width/2)/zoom(),
                    (match.top + match.height/2 - bounds.top - bounds.height/2)/zoom());
      const tab = element.querySelector('.office-tabs [aria-pressed=true]');
      if (tab) tab.parentElement.scrollLeft = tab.offsetLeft - (tab.parentElement.clientWidth-tab.offsetWidth)/2;
    }
  }

  function go(position) {
    if (!Number.isInteger(position) || !results[position]) return;
    list.children[index]?.removeAttribute('aria-current');
    index = position;
    appendCards(index+1);
    const button = list.children[index];
    button.setAttribute('aria-current','true');
    button.scrollIntoView({block:'nearest'});
    updateCount();
    input.focus({preventScroll:true});
    const hit = results[index], signal = run.signal;
    navigation = navigation.then(() => reveal(hit, signal)).catch(error => toast(error.message));
    return navigation;
  }

  function clear() {
    run?.abort();
    run = null;
    query = '';
    const old = sources;
    navigation = navigation.then(async () => {
      await visit?.restore();
      visit = null;
      for (const source of old) {
        if (source.temporary) {
          source.element.documentView?.destroy();
          source.element.numpyView?.destroy();
          source.element.remove();
        }
      }
    });
    matching.clear();
    for (const source of old) {
      if (source.draft) {
        source.mirror.remove();
        source.draft.hidden = false;
      }
      source.observer?.disconnect();
      source.element.querySelectorAll('.pdf-match').forEach(el => el.remove());
    }
    CSS.highlights?.delete('find-match');
    CSS.highlights?.delete('find-current');
    sources = [];
    results = [];
    index = -1;
    count.textContent = '';
    panel.removeAttribute('aria-busy');
    list.replaceChildren();
    renderSelection();
    return navigation;
  }

  function close() {
    panel.hidden = true;
    const restored = clear();
    const draft = document.querySelector('textarea.markdown-source');
    (draft || document.getElementById('canvas')).focus({preventScroll:true});
    return restored;
  }

  async function search(value) {
    const restored = clear();
    if (!value) return;
    query = value;
    count.textContent = 'Searching…';
    panel.setAttribute('aria-busy','true');
    run = new AbortController();
    const {signal} = run;
    await restored;
    if (signal.aborted) return;
    const elements = renderedNodes();
    const pattern = new RegExp(value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'giu');
    skipped = 0;
    for (const node of nodes()) {
      if (ids.size && !ids.has(node.id)) continue;
      if (!['text','shape','pdf','powerpoint','numpy'].includes(node.type) &&
          !['word','excel','text'].includes(node.source?.kind)) continue;
      if (node.source?.exists === false) { skipped++; continue; }
      const item = node.collapsed ? expandedPreview(node) : {node, element:elements.get(node.id)};
      const source = {...item, original:elements.get(node.id), temporary:node.collapsed, pattern, hits:[]};
      sources.push(source);
      try { await scan(source, signal); }
      catch (error) { if (!signal.aborted) skipped++; }
      if (signal.aborted) return;
      if (source.element.numpyView) {
        source.observer = new MutationObserver(() => {
          if (signal.aborted) return;
          clear();
          count.textContent = 'Array page changed. Search again for updated matches.';
        });
        source.observer.observe(source.element.querySelector('.numpy-view'), {childList:true});
      } else if (source.element.documentView || source.element.officeView) {
        // Virtualized document pages are replaced when scrolling.
        source.observer = new MutationObserver(records => {
          if (records.some(r => [...r.addedNodes].some(el => el.matches?.('canvas,.slide-page,.workbook-grid')))) paint();
        });
        source.observer.observe(source.element, {childList:true,subtree:true});
      }
    }
    for (const source of sources) if (source.hits.length) matching.add(source.node.id);
    results = sources.flatMap(source => source.hits);
    appendCards();
    panel.removeAttribute('aria-busy');
    updateCount();
    renderSelection();
    if (ids.size === 1 && results.length) await go(0);
    else paint();
  }

  function submit(back = false) {
    if (query === input.value && panel.hasAttribute('aria-busy')) return;
    if (query !== input.value || !results.length) return search(input.value);
    return go(back ? (index <= 0 ? results.length-1 : index-1) : (index+1) % results.length);
  }
  panel.querySelector('form').onsubmit = event => {
    event.preventDefault();
    input.focus({preventScroll:true});
    submit();
  };
  panel.querySelector('.close-button').onclick = close;
  input.oninput = () => { if (run && query !== input.value) clear(); };

  function keydown(event) {
    if (panel.hidden) return false;
    if (event.key === 'Escape') { close(); return true; }
    if (event.key === 'Enter' && (event.target === input || event.target.matches('#canvas, .markdown-source'))) {
      submit(event.shiftKey);
      return true;
    }
    return false;
  }

  const api = {
    async search(value, selected = selection()) {
      open(selected);
      input.value = value;
      await search(value);
      return results.map(hit => ({id:hit.source.node.id, path:hit.source.node.source?.workspace_path,
        page:hit.page, sheet:hit.sheet, row:hit.row, column:hit.column, ...snippet(hit)}));
    },
    go, close
  };
  function dismiss() {
    if (panel.hidden) return false;
    close();
    return true;
  }

  function reconcile() {
    if (!run) return;
    // An external edit or deletion invalidates ranges into the old preview.
    if (sources.some(source => !source.original?.isConnected)) {
      clear();
      count.textContent = 'Content changed. Search again for updated matches.';
    }
  }

  return {open, keydown, api, dismiss, reconcile, visiting:element => visit?.source.element === element,
          hasResults:()=>matching.size > 0, outlined:id=>ids.size !== 1 && matching.has(id)};
};
