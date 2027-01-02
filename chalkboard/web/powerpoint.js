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
      line.className = 'slide-line';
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
    preview.className = 'file-preview slide-preview';
    preview.textContent = 'Loading slides…';
    content.append(preview);
    let requested, mode, current, count, aspectRatio, opening, firstSlide;
    const pager = ChalkboardPager(header, 'powerpoint', number => {
      if (number !== requested) changeSlide(number);
      else if (stack.scrolling()) stack.jump(number);
    });
    function indicate(number) {
      current = number;
      pager.indicate(number, count);
    }

    function fit(box) {
      const page = box.firstElementChild;
      if (!page) return;
      const scale = Math.min(box.clientWidth / page.offsetWidth, box.clientHeight / page.offsetHeight);
      page.style.transform = `translate(-50%, -50%) scale(${scale})`;
    }
    const resize = new ResizeObserver(entries => entries.forEach(entry => fit(entry.target)));
    const stack = ChalkboardPageStack(preview, 'slide-frame', indicate, paint);

    async function fetchSlide(number, signal) {
      const source = new URL(url, location.href);
      source.searchParams.set('slide', number);
      const response = await fetch(source, {signal});
      const data = await response.json();
      if (!response.ok) throw new Error(data.error.message);
      return data;
    }

    async function paint(box, number, signal) {
      box.setAttribute('aria-busy', 'true');
      try {
        const data = firstSlide?.slide === number ? firstSlide : await fetchSlide(number, signal);
        if (signal.aborted) return;
        box.replaceChildren(render(data));
        fit(box);
        resize.observe(box);
        signal.addEventListener('abort', () => resize.unobserve(box), {once:true});
        if (data.truncated) {
          const note = document.createElement('span');
          note.textContent = 'Some slide content unavailable';
          box.append(note);
        }
      } catch (error) {
        if (!signal.aborted) box.textContent = error.message || 'Slide preview unavailable.';
      } finally {
        box.removeAttribute('aria-busy');
      }
    }

    async function show(number, view = 'slide') {
      if (number === requested && view === mode) return;
      requested = number;
      mode = view;
      // The first response gives us the size and count for the whole deck.
      if (!count) {
        opening?.abort();
        opening = new AbortController();
        const {signal} = opening;
        try {
          const data = await fetchSlide(number, signal);
          if (signal.aborted) return;
          firstSlide = data;
          count = data.count;
          aspectRatio = data.width + ' / ' + data.height;
        } catch (error) {
          if (!signal.aborted) preview.textContent = error.message || 'Slide preview unavailable.';
          return;
        }
      }
      const target = Math.min(number, count);
      if (view === 'scroll' && stack.scrolling()) return stack.jump(target);
      indicate(target);
      const painting = stack.show(target, count, view === 'scroll', aspectRatio);
      firstSlide = null;
      return painting;
    }

    function destroy() {
      opening?.abort();
      stack.destroy();
      resize.disconnect();
    }
    // A find jump in continuous view leaves the last explicit page intact.
    const reveal = number => stack.scrolling() ? stack.jump(number) : show(number,mode);
    return {show, reveal, destroy, fetchSlide, step:pager.step, currentPage: () => current};
  }
  window.ChalkboardPowerPoint = {mount};
})();
