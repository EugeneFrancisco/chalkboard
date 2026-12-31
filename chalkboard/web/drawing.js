'use strict';
const Drawing = (() => {
  // The saved path is relative to its box, so normal board transforms work
  // without changing the samples or stretching the pen width.
  function render(element, node, unit) {
    const width = node.width * unit, height = node.height * unit;
    let svg = element.firstElementChild;
    if (!svg) {
      const ns = 'http://www.w3.org/2000/svg';
      svg = document.createElementNS(ns, 'svg');
      for (const name of ['ink', 'ink-hit']) {
        const line = document.createElementNS(ns, 'polyline');
        line.setAttribute('class', name);
        svg.append(line);
      }
      element.append(svg);
    }
    const size = width + ',' + height;
    if (svg.dataset.size === size) return;
    svg.dataset.size = size;
    const points = node.points.map(([u, v]) => [u * width, v * height].join(',')).join(' ');
    for (const line of svg.children) line.setAttribute('points', points);
  }

  function stroke(samples, worldPoint) {
    let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
    for (const {x, y} of samples) {
      left = Math.min(left, x);
      top = Math.min(top, y);
      right = Math.max(right, x);
      bottom = Math.max(bottom, y);
    }
    // Give even perfectly straight lines a usable selection box.
    const start = worldPoint({clientX:left - 1, clientY:top - 1});
    const end = worldPoint({clientX:right + 1, clientY:bottom + 1});
    const fraction = (value, low, high) => +((value - low + 1) / (high - low + 2)).toFixed(6);
    return {
      type:'stroke', ...start, width:end.x - start.x, height:end.y - start.y,
      points:samples.map(({x, y}) => [fraction(x, left, right), fraction(y, top, bottom)])
    };
  }

  function connect({worldPoint, zoom, save, exit, toast}) {
    const surface = document.getElementById('drawing-surface');
    const cursor = document.getElementById('pencil-cursor');
    const hint = document.getElementById('drawing-hint');
    const line = surface.querySelector('polyline');
    let session = null, x, y;
    const locked = () => document.pointerLockElement === surface;

    function position() {
      cursor.style.transform = `translate(${x}px,${y}px)`;
    }
    function sample() {
      const point = line.ownerSVGElement.createSVGPoint();
      point.x = x;
      point.y = y;
      line.points.appendItem(point);
    }
    function down() {
      if (!locked() || line.points.length) return;
      line.style.strokeWidth = 2 * zoom();
      sample();
    }
    function up(discard = false) {
      if (!discard && line.points.length > 1) save(stroke(Array.from(line.points), worldPoint));
      line.points.clear();
    }
    surface.addEventListener('mousemove', event => {
      if (!session || !locked()) return;
      const nextX = Math.max(0, Math.min(innerWidth - 1, x + event.movementX));
      const nextY = Math.max(0, Math.min(innerHeight - 1, y + event.movementY));
      if (nextX === x && nextY === y) return;
      x = nextX;
      y = nextY;
      position();
      if (line.points.length) {
        sample();
        if (line.points.length === 20000) {
          up();
          toast('Stroke saved. Release Space to start another.');
        }
      }
    });
    surface.addEventListener('contextmenu', event => event.preventDefault());
    surface.addEventListener('wheel', event => event.preventDefault(), {passive:false});
    surface.addEventListener('click', () => {
      // Locked clicks target the surface even when the pencil is over a tool.
      if (!locked() || line.points.length) return;
      const button = document.elementsFromPoint(x, y).find(el => el.matches('#toolbar button, #history button'));
      if (!button || button.disabled) return;
      if (button.closest('#toolbar')) exit();
      if (button.dataset.add !== 'draw') button.click();
    });

    function stop(discard = false) {
      session = null;
      up(discard);
      hint.hidden = surface.hidden = true;
      if (locked()) document.exitPointerLock();
    }
    document.addEventListener('pointerlockchange', () => {
      if (locked() && !session) document.exitPointerLock();
      else if (session && !locked()) exit();
    });
    async function start() {
      const request = {};
      session = request;
      x = innerWidth / 2;
      y = innerHeight / 2;
      position();
      surface.hidden = false;
      try {
        // Older browsers can grant ordinary lock while ignoring the option.
        let readOption = false;
        await surface.requestPointerLock({
          get unadjustedMovement() {
            readOption = true;
            return true;
          }
        });
        if (!readOption) throw new Error('Unsupported pointer lock options');
        if (session === request && locked()) hint.hidden = false;
      } catch (error) {
        if (session !== request) return;
        exit();
        toast(error.name === 'NotAllowedError'
          ? 'Allow pointer lock in your browser to draw.'
          : 'Unaccelerated drawing is unavailable. Try a recent Mac version of Chrome or Safari.');
      }
    }
    return {start, stop, down, up, get drawing() { return line.points.length > 0; }};
  }

  return {connect, render};
})();
