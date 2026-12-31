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
  input.onkeydown = event => {
    if (event.key === 'Enter') input.blur();
    if (event.key === 'Escape') { input.value = current; input.blur(); }
  };
  input.onchange = () => go(input.valueAsNumber);
  input.onblur = () => { input.value = current; };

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
    if (document.activeElement !== input) input.value = number;
  }
  return {indicate, step: delta => go(current + delta)};
};
