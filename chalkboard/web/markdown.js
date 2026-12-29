'use strict';
window.MarkdownPreview = (() => {
  const assets = new Map();
  function load(name) {
    if (!assets.has(name)) {
      const asset = document.createElement(name.endsWith('.css') ? 'link' : 'script');
      if (asset.tagName === 'LINK') {
        asset.rel = 'stylesheet';
        asset.href = '/vendor/' + name;
      } else asset.src = '/vendor/' + name;
      assets.set(name, new Promise((resolve, reject) => {
        asset.onload = resolve;
        asset.onerror = () => {
          assets.delete(name);
          reject(new Error('Could not load ' + name));
        };
        document.head.append(asset);
      }));
    }
    return assets.get(name);
  }

  async function render(node, preview, text, apiURL) {
    const math = text.includes('$') || text.includes('\\(') || text.includes('\\[');
    const code = /^ *(\x60{3,}|~{3,})\s*\w/m.test(text);
    const dependencies = [load('markdown-it.min.js')];
    if (math) dependencies.push(load('katex.min.js'), load('katex.min.css'), load('texmath.js'));
    if (code) dependencies.push(load('highlight.min.js'), load('github.min.css'));
    await Promise.all(dependencies);
    const md = window.markdownit({
      html: false,
      highlight(source, language) {
        if (code && language && hljs.getLanguage(language)) {
          return hljs.highlight(source, {language}).value;
        }
        return '';
      }
    });
    if (math) md.use(texmath, {
      delimiters: ['dollars','brackets'],
      engine: window.katex,
      katexOptions: {trust:false, maxSize:20, maxExpand:500}
    });
    md.renderer.rules.image = (tokens, index) => {
      const token = tokens[index];
      const alt = md.utils.escapeHtml(token.content);
      const path = token.attrGet('src') || '';
      if (node.source.pending || /^(?:[a-z]+:|\/)/i.test(path)) return alt;
      try {
        const url = apiURL('/api/file-preview', {relative_to:node.id, path:decodeURIComponent(path)});
        return '<img draggable="false" alt="' + alt + '" src="' + md.utils.escapeHtml(url.href) + '">';
      } catch { return alt; }
    };
    const tokens = md.parse(text, {});
    for (const token of tokens) {
      if (token.map && token.nesting === 1) token.attrSet('data-line', token.map[0]);
    }
    preview.innerHTML = md.renderer.render(tokens, md.options, {});
    preview.querySelectorAll('a').forEach(link => link.removeAttribute('href'));
    preview.querySelectorAll('li > p:first-child, li').forEach(item => {
      const first = item.firstChild;
      if (first?.nodeType !== Node.TEXT_NODE || !/^\[[ xX]\] /.test(first.data)) return;
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.disabled = true;
      box.checked = first.data[1] !== ' ';
      first.deleteData(0, 3);
      item.prepend(box);
    });
  }
  function positionEditor(input, line, anchor) {
    let offset = 0;
    for (let index = 0; index < line; index++) {
      const end = input.value.indexOf('\n', offset);
      if (end < 0) break;
      offset = end + 1;
    }
    input.setSelectionRange(offset, offset);
    if (!offset) {
      input.scrollTop = 0;
      return;
    }

    // Measure wrapped source rows in the same node, without the canvas zoom transform.
    const mirror = document.createElement('div');
    mirror.className = input.className;
    Object.assign(mirror.style, {
      position:'absolute', visibility:'hidden', pointerEvents:'none',
      width:input.clientWidth + 'px', height:'auto', whiteSpace:'pre-wrap',
      overflowWrap:'break-word', boxSizing:'border-box'
    });
    const marker = document.createElement('span');
    marker.textContent = 'M';
    mirror.append(input.value.slice(0, offset), marker);
    input.after(mirror);
    const lineTop = marker.offsetTop;
    mirror.remove();
    // Keep the beginning visible even when the paragraph extends above the viewport.
    input.scrollTop = Math.max(0, lineTop - Math.max(0, anchor) * input.clientHeight);
  }

  return {render, positionEditor};
})();
