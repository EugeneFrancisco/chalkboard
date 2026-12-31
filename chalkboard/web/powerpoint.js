'use strict';
(() => {
  function styleText(node, style) {
    if (style.size) node.style.fontSize = style.size + 'px';
    if (style.font) node.style.fontFamily = '"' + CSS.escape(style.font) + '", Helvetica, Arial, sans-serif';
    if (style.color) node.style.color = style.color;
    if ('bold' in style) node.style.fontWeight = style.bold ? 'bold' : 'normal';
    if ('italic' in style) node.style.fontStyle = style.italic ? 'italic' : 'normal';
    if (style.underline) node.style.textDecoration = 'underline';
  }

  function paragraphs(parent, items) {
    for (const item of items) {
      const line = document.createElement('div');
      styleText(line, item);
      line.style.textAlign = ({ctr:'center', r:'right', just:'justify'})[item.align] || 'left';
      line.style.paddingLeft = item.level * 1.25 + 'em';
      if (item.bullet) line.append(item.bullet + ' ');
      for (const run of item.runs) {
        const span = document.createElement('span');
        styleText(span, run);
        span.textContent = run.text;
        line.append(span);
      }
      if (!line.textContent) line.append(document.createElement('br'));
      parent.append(line);
    }
  }

  function render(data) {
    const slide = document.createElement('div');
    slide.className = 'slide-page';
    slide.setAttribute('role', 'img');
    slide.setAttribute('aria-label', `Slide ${data.slide} of ${data.count}`);
    Object.assign(slide.style, {width:data.width + 'px', height:data.height + 'px', backgroundColor:data.background});
    function picture(parent, index, crop) {
      const src = data.images[index];
      if (!src) return;
      const image = document.createElement('img');
      image.alt = '';
      image.draggable = false;
      image.src = src;
      parent.style.overflow = 'hidden';
      if (crop) {
        const [left, top, right, bottom] = crop;
        const w = 1 - left - right, h = 1 - top - bottom;
        if (w > 0 && h > 0) Object.assign(image.style, {
          left:-100 * left / w + '%', top:-100 * top / h + '%',
          width:100 / w + '%', height:100 / h + '%',
        });
      }
      parent.append(image);
    }
    picture(slide, data.backgroundImage);
    for (const item of data.elements) {
      const box = document.createElement('div');
      Object.assign(box.style, {
        position:'absolute', left:item.x + 'px', top:item.y + 'px',
        width:item.width + 'px', height:item.height + 'px',
        transform:'rotate(' + item.rotation + 'deg)', backgroundColor:item.fill || 'transparent',
      });
      if (item.stroke) box.style.border = '1px solid ' + item.stroke;
      if (item.shape === 'ellipse') box.style.borderRadius = '50%';
      if (item.shape === 'roundRect') box.style.borderRadius = Math.min(item.width, item.height) / 6 + 'px';
      picture(box, item.image, item.crop);
      if (item.paragraphs) {
        box.style.padding = item.insets.map(n => n + 'px').join(' ');
        box.style.display = 'flex';
        box.style.flexDirection = 'column';
        box.style.justifyContent = ({ctr:'center', b:'flex-end'})[item.anchor] || 'flex-start';
        paragraphs(box, item.paragraphs);
      }
      if (item.table) {
        const table = document.createElement('table');
        for (const row of item.table) {
          const tr = table.insertRow();
          for (const cell of row) paragraphs(tr.insertCell(), cell);
        }
        box.append(table);
      }
      slide.append(box);
    }
    return slide;
  }

  function mount(content, header, url, changeSlide) {
    const preview = document.createElement('div');
    preview.className = 'slide-preview';
    preview.textContent = 'Loading slides…';
    content.append(preview);
    const pager = ChalkboardPager(header, 'powerpoint', number => {
      if (number !== requested) changeSlide(number);
    });
    let requested, count, controller, page;
    function fit() {
      if (!page) return;
      const scale = Math.min(preview.clientWidth / page.offsetWidth, preview.clientHeight / page.offsetHeight);
      page.style.transform = `translate(-50%, -50%) scale(${scale})`;
    }
    const resize = new ResizeObserver(fit);
    resize.observe(preview);

    async function show(number) {
      if (number === requested) return;
      requested = number;
      // Advance the controls immediately so fast clicks can skip a pending slide.
      if (count) pager.indicate(Math.min(number, count), count);
      controller?.abort();
      controller = new AbortController();
      const {signal} = controller;
      const source = new URL(url, location.href);
      source.searchParams.set('slide', number);
      preview.setAttribute('aria-busy', 'true');
      try {
        const response = await fetch(source, {signal});
        const data = await response.json();
        if (signal.aborted) return;
        if (!response.ok) throw new Error(data.error.message);
        count = data.count;
        pager.indicate(data.slide, count);
        page = render(data);
        preview.replaceChildren(page);
        fit();
        if (data.truncated) {
          const note = document.createElement('span');
          note.textContent = 'Some slide content unavailable';
          preview.append(note);
        }
      } catch (error) {
        if (signal.aborted) return;
        page = null;
        preview.textContent = error.message || 'Slide preview unavailable.';
      } finally {
        if (!signal.aborted) preview.setAttribute('aria-busy', 'false');
      }
    }
    function destroy() {
      controller?.abort();
      resize.disconnect();
    }
    return {show, destroy, step:pager.step};
  }
  window.ChalkboardPowerPoint = {mount};
})();
