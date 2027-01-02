'use strict';
// Numbered navigation shared by documents and slide decks.
window.ChalkboardPager = function(header, kind, navigate) {
  const slides = kind === 'powerpoint', unit = slides ? 'slide' : 'page';
  const controls = document.createElement('div');
  controls.className = 'page-controls ' + kind + '-controls';
  controls.hidden = true;
  controls.innerHTML = `
    <button type="button" aria-label="Previous ${unit}">‹</button>
    <input type="number" min="1" aria-label="${slides ? 'PowerPoint slide' : 'PDF page'}">
    <span></span>
    <button type="button" aria-label="Next ${unit}">›</button>`;
  header.append(controls);
  const [previous, input, total, next] = controls.children;
  let current, count;
  function go(value) {
    if (Number.isInteger(value) && value >= 1 && value <= count) navigate(value);
  }
  previous.onclick = () => go(current - 1);
  next.onclick = () => go(current + 1);
  input.ondblclick = event => {
    event.stopPropagation();
    input.focus();
    input.select();
  };
  function fitNumber() {
    input.style.setProperty('--digits', Math.max(1, input.value.length) + 'ch');
  }
  function displayNumber() {
    input.value = current;
    fitNumber();
  }
  input.oninput = fitNumber;
  input.onkeydown = event => {
    if (event.key === 'Enter') input.blur();
    if (event.key === 'Escape') { input.value = current; input.blur(); }
  };
  input.onchange = () => go(input.valueAsNumber);
  input.onblur = displayNumber;

  function indicate(number, length) {
    if (length !== count) {
      count = length;
      input.max = count;
      total.textContent = '/ ' + count;
      controls.hidden = false;
    }
    current = number;
    previous.disabled = number === 1;
    next.disabled = number === count;
    if (document.activeElement !== input && input.value !== String(number)) displayNumber();
  }
  return {indicate, step: delta => go(current + delta)};
};

// Reserve page sizes for native scrolling. Only visible pages and their nearest
// neighbors own rendered content, pending fetches or canvas work.
window.ChalkboardPageStack = function(preview, pageClass, indicate, paint) {
  const active = new Map();
  let boxes = [], scrolling = false, destination;

  function release(box) {
    active.get(box).controller.abort();
    active.delete(box);
    box.replaceChildren();
  }

  function load(box) {
    if (active.has(box)) return;
    const controller = new AbortController();
    const entry = {controller};
    active.set(box, entry);
    entry.ready = paint(box, Number(box.dataset.page), controller.signal);
    return entry.ready;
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
    if (!scrolling || !boxes.length) return;
    const top = preview.scrollTop, bottom = top + preview.clientHeight;
    const first = pageAt(top + 8), last = pageAt(bottom);
    // A tall window may already show the entire destination page. Keep the
    // chosen page in the header until the reader actually moves.
    if (destination && destination.top !== top) destination = null;
    const atEnd = top > 0 && bottom >= preview.scrollHeight - 1;
    const marker = top + Math.min(preview.clientHeight, boxes[first].offsetHeight) / 2;
    indicate(destination?.number ?? (atEnd ? boxes.length : pageAt(marker) + 1));
    for (const box of active.keys()) {
      const index = Number(box.dataset.page) - 1;
      if (index < first - 1 || index > last + 1) release(box);
    }
    for (let i = Math.max(0, first - 1); i <= Math.min(boxes.length - 1, last + 1); i++)
      load(boxes[i]);
  }

  function jump(number) {
    preview.scrollTop = boxes[number - 1].offsetTop - boxes[0].offsetTop;
    destination = {number, top: preview.scrollTop};
    updateWindow();
    return active.get(boxes[number - 1])?.ready;
  }

  const resize = new ResizeObserver(updateWindow);
  resize.observe(preview);
  preview.addEventListener('scroll', updateWindow);

  function reset() {
    for (const box of active.keys()) release(box);
    boxes = [];
    destination = null;
  }

  function show(number, count, scroll, aspectRatio) {
    reset();
    scrolling = scroll;
    preview.classList.toggle('scroll-view', scroll);
    const fragment = document.createDocumentFragment();
    for (let i = 1; i <= (scroll ? count : 1); i++) {
      const box = document.createElement('div');
      box.className = pageClass;
      box.dataset.page = scroll ? i : number;
      box.style.aspectRatio = aspectRatio;
      boxes.push(box);
      fragment.append(box);
    }
    preview.replaceChildren(fragment);
    if (scroll) return jump(number);
    preview.scrollTop = 0;
    return load(boxes[0]);
  }

  function destroy() {
    resize.disconnect();
    preview.removeEventListener('scroll', updateWindow);
    reset();
  }
  return {show, jump, updateWindow, reset, destroy, scrolling: () => scrolling && boxes.length > 0};
};
