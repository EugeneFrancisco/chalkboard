'use strict';
(() => {
  // Load the bundled PDF.js 4.10.38 and worker only for expanded PDFs.
  function mount(content, header, url, changePage) {
    const preview = document.createElement('div');
    preview.className = 'file-preview pdf-preview';
    preview.textContent = 'Loading PDF…';
    content.append(preview);
    const controls = document.createElement('div');
    controls.className = 'pdf-controls';
    controls.hidden = true;
    controls.innerHTML = `
      <button type="button" aria-label="Previous page">‹</button>
      <input type="number" min="1" aria-label="PDF page">
      <span></span>
      <button type="button" aria-label="Next page">›</button>`;
    header.append(controls);
    const [previous, input, total, next] = controls.children;
    const controller = new AbortController();
    let loading, requested, current, count, mode, doc;

    function navigate(value) {
      if (!Number.isInteger(value) || value < 1 || value > count) return;
      if (value !== requested) changePage(value);
      else if (mode === 'scroll') jump(value);
    }
    previous.onclick = () => navigate(current - 1);
    next.onclick = () => navigate(current + 1);
    input.ondblclick = event => {
      event.stopPropagation();
      input.focus();
      input.select();
    };
    input.onkeydown = event => {
      if (event.key === 'Enter') input.blur();
      if (event.key === 'Escape') { input.value = current; input.blur(); }
    };
    input.onchange = () => navigate(input.valueAsNumber);
    input.onblur = () => { input.value = current; };

    function indicate(number) {
      current = number;
      previous.disabled = number === 1;
      next.disabled = number === count;
      if (document.activeElement !== input) input.value = number;
    }

    async function open() {
      const pdf = await import('/vendor/pdf.min.mjs');
      pdf.GlobalWorkerOptions.workerSrc = '/vendor/pdf.worker.min.mjs';
      const response = await fetch(url, {signal:controller.signal});
      if (!response.ok) {
        preview.textContent = (await response.json()).error.message;
        return;
      }
      const data = await response.arrayBuffer();
      if (controller.signal.aborted) return;
      loading = pdf.getDocument({data, isEvalSupported:false});
      const doc = await loading.promise;
      count = doc.numPages;
      input.max = count;
      total.textContent = '/ ' + count;
      controls.hidden = false;
      return doc;
    }

    // Keep lightweight page boxes for scrollbar geometry. Only nearby pages
    // own canvases, and a removed box cannot publish a late render.
    const active = new Map();
    let boxes = [], destination;
    function release(box) {
      active.get(box)?.task?.cancel();
      active.delete(box);
      box.replaceChildren();
    }

    async function paint(box) {
      if (active.has(box)) return;
      const job = {};
      active.set(box, job);
      try {
        const number = Number(box.dataset.page);
        const page = await doc.getPage(number);
        if (active.get(box) !== job) return;
        const size = page.getViewport({scale:1});
        // Correct estimates for mixed page sizes without shifting the reader.
        const above = box.offsetTop + box.offsetHeight <= preview.scrollTop;
        const oldHeight = box.offsetHeight;
        box.style.aspectRatio = size.width + ' / ' + size.height;
        if (mode === 'scroll' && box.offsetHeight !== oldHeight) {
          if (above) preview.scrollTop += box.offsetHeight - oldHeight;
          updateWindow();
          if (active.get(box) !== job) return;
        }
        const viewport = page.getViewport({scale:2048 / Math.max(size.width, size.height)});
        const canvas = document.createElement('canvas');
        canvas.width = Math.ceil(viewport.width);
        canvas.height = Math.ceil(viewport.height);
        canvas.setAttribute('role', 'img');
        canvas.setAttribute('aria-label', 'Page ' + number + ' of ' + count);
        job.task = page.render({canvasContext:canvas.getContext('2d'), viewport});
        await job.task.promise;
        page.cleanup();
        if (active.get(box) === job) box.replaceChildren(canvas);
      } catch (error) {
        if (active.get(box) === job) box.textContent = 'Page unavailable.';
      }
    }

    function pageAt(y) {
      let low = 0, high = boxes.length;
      while (low + 1 < high) {
        const mid = Math.floor((low + high) / 2);
        if (boxes[mid].offsetTop <= y) low = mid;
        else high = mid;
      }
      return low;
    }

    function updateWindow() {
      if (mode !== 'scroll' || !boxes.length) return;
      const top = preview.scrollTop, bottom = top + preview.clientHeight;
      const first = pageAt(top + 8), last = pageAt(bottom);
      // A tall window may already show the entire destination page. Keep the
      // chosen page in the header until the reader actually moves.
      if (destination && destination.top !== top) destination = null;
      const atEnd = top > 0 && bottom >= preview.scrollHeight - 1;
      const marker = top + Math.min(preview.clientHeight, boxes[first].offsetHeight) / 2;
      indicate(destination?.number ?? (atEnd ? count : pageAt(marker) + 1));
      for (const box of active.keys()) {
        const index = Number(box.dataset.page) - 1;
        if (index < first - 1 || index > last + 1) release(box);
      }
      for (let i = Math.max(0, first - 1); i <= Math.min(count - 1, last + 1); i++)
        paint(boxes[i]);
    }

    function jump(number) {
      preview.scrollTop = boxes[number - 1].offsetTop - boxes[0].offsetTop;
      destination = {number, top: preview.scrollTop};
      updateWindow();
    }

    const resize = new ResizeObserver(updateWindow);
    resize.observe(preview);
    preview.addEventListener('scroll', updateWindow);

    let opened, generation = 0;
    async function show(number, view = 'page') {
      if (number === requested && view === mode) return;
      requested = number;
      const reuse = mode === 'scroll' && view === mode && boxes.length;
      mode = view;
      const id = ++generation;
      if (reuse) return jump(Math.min(number, count));
      for (const box of active.keys()) release(box);
      boxes = [];
      preview.dataset.loading = 'true';
      try {
        doc = await (opened ??= open());
        if (!doc || id !== generation) return;
        const target = Math.min(number, count);
        indicate(target);
        const page = await doc.getPage(target);
        if (id !== generation) return;
        const size = page.getViewport({scale:1});
        const fragment = document.createDocumentFragment();
        for (let i = 1; i <= (mode === 'scroll' ? count : 1); i++) {
          const box = document.createElement('div');
          box.className = 'pdf-page';
          box.dataset.page = mode === 'scroll' ? i : target;
          box.style.aspectRatio = size.width + ' / ' + size.height;
          boxes.push(box);
          fragment.append(box);
        }
        preview.replaceChildren(fragment);
        if (mode === 'scroll') jump(target);
        else {
          preview.scrollTop = 0;
          await paint(boxes[0]);
        }
      } catch (error) {
        if (id !== generation) return;
        preview.textContent = error.name === 'PasswordException'
          ? 'Password-protected PDF.' : 'PDF preview unavailable.';
      } finally {
        if (id === generation) preview.dataset.loading = 'false';
      }
    }
    function destroy() {
      generation++;
      resize.disconnect();
      preview.removeEventListener('scroll', updateWindow);
      for (const box of active.keys()) release(box);
      controller.abort();
      loading?.destroy();
    }
    return {show, destroy, currentPage: () => current};
  }
  window.ChalkboardPDF = {mount};
})();
