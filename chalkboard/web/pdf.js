'use strict';
(() => {
  // Load the bundled PDF.js 4.10.38 and worker only for expanded PDFs.
  function mount(content, header, url, changePage) {
    const preview = document.createElement('div');
    preview.className = 'file-preview pdf-preview';
    preview.textContent = 'Loading PDF…';
    content.append(preview);
    const controller = new AbortController();
    let loading, requested, current, count, mode, doc;

    const pager = ChalkboardPager(header, 'pdf', value => {
      if (value !== requested) changePage(value);
      else if (stack.scrolling()) stack.jump(value);
    });

    function indicate(number) {
      current = number;
      pager.indicate(number, count);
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
      return doc;
    }

    const stack = ChalkboardPageStack(preview, 'pdf-page', indicate, paint);
    async function paint(box, number, signal) {
      try {
        const page = await doc.getPage(number);
        if (signal.aborted) return;
        const size = page.getViewport({scale:1});
        // Correct estimates for mixed page sizes without shifting the reader.
        const above = box.offsetTop + box.offsetHeight <= preview.scrollTop;
        const oldHeight = box.offsetHeight;
        box.style.aspectRatio = size.width + ' / ' + size.height;
        if (mode === 'scroll' && box.offsetHeight !== oldHeight) {
          if (above) preview.scrollTop += box.offsetHeight - oldHeight;
          stack.updateWindow();
          if (signal.aborted) return;
        }
        const viewport = page.getViewport({scale:2048 / Math.max(size.width, size.height)});
        const canvas = document.createElement('canvas');
        canvas.width = Math.ceil(viewport.width);
        canvas.height = Math.ceil(viewport.height);
        canvas.setAttribute('role', 'img');
        canvas.setAttribute('aria-label', 'Page ' + number + ' of ' + count);
        const task = page.render({canvasContext:canvas.getContext('2d'), viewport});
        signal.addEventListener('abort', () => task.cancel(), {once:true});
        await task.promise;
        page.cleanup();
        if (!signal.aborted) box.replaceChildren(canvas);
      } catch (error) {
        if (!signal.aborted) box.textContent = 'Page unavailable.';
      }
    }

    let opened, generation = 0;
    async function show(number, view = 'page') {
      if (number === requested && view === mode) return;
      requested = number;
      const reuse = view === 'scroll' && stack.scrolling();
      mode = view;
      const id = ++generation;
      if (reuse) return stack.jump(Math.min(number, count));
      stack.reset();
      preview.dataset.loading = 'true';
      try {
        doc = await (opened ??= open());
        if (!doc || id !== generation) return;
        const target = Math.min(number, count);
        indicate(target);
        const page = await doc.getPage(target);
        if (id !== generation) return;
        const size = page.getViewport({scale:1});
        await stack.show(target, count, mode === 'scroll', size.width + ' / ' + size.height);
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
      stack.destroy();
      controller.abort();
      loading?.destroy();
    }
    // A find jump in continuous view leaves the last explicit page intact.
    const reveal = number => stack.scrolling() ? stack.jump(number) : show(number,mode);
    return {show, reveal, destroy, document:() => opened, currentPage: () => current};
  }
  window.ChalkboardPDF = {mount};
})();
