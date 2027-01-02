'use strict';
(() => {
  function element(tag, text) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function paragraph(block) {
    const heading = /^heading\s*([1-6])$/i.exec(block.style);
    const node = element(heading ? `h${heading[1]}` : /^title$/i.test(block.style) ? 'h1' : 'p');
    node.className = 'word-block';
    for (const run of block.runs) {
      const span = element('span', run.text);
      if (run.bold) span.style.fontWeight = 'bold';
      if (run.italic) span.style.fontStyle = 'italic';
      if (run.underline) span.style.textDecoration = 'underline';
      if (run.points) span.style.fontSize = `${run.points}pt`;
      node.append(span);
    }
    return node;
  }

  function renderWord(preview, data) {
    const article = element('article');
    article.className = 'word-page';
    for (const block of data.blocks) {
      if (block.type === 'paragraph') article.append(paragraph(block));
      else {
        const table = element('table');
        for (const row of block.rows) {
          const tr = table.insertRow();
          for (const cell of row) tr.insertCell().append(...cell.map(paragraph));
        }
        article.append(table);
      }
    }
    if (!data.blocks.length) article.append(element('p', 'No document text to preview.'));
    if (data.truncated) article.append(element('p', 'Document preview truncated.'));
    preview.replaceChildren(article);
  }

  function columnName(column) {
    let name = '';
    while (column > 0) {
      column--;
      name = String.fromCharCode(65 + column % 26) + name;
      column = Math.floor(column / 26);
    }
    return name;
  }

  function renderExcel(preview, data) {
    const table = element('table');
    table.className = 'workbook-grid';
    table.setAttribute('aria-label', data.sheets[data.active]);
    const header = table.createTHead().insertRow();
    header.append(element('th'));
    const columns = Math.max(4, data.columns);
    const rows = Math.max(6, data.rows);
    for (let column = 1; column <= columns; column++) {
      const label = element('th', columnName(column));
      label.scope = 'col';
      header.append(label);
    }
    const body = table.createTBody();
    for (let row = 1; row <= rows; row++) {
      const tr = body.insertRow();
      const label = element('th', row);
      label.scope = 'row';
      tr.append(label);
      for (let column = 1; column <= columns; column++) {
        const cell = data.cells[`${row}:${column}`];
        const td = tr.insertCell();
        if (cell) {
          td.textContent = cell.text;
          td.title = cell.formula || cell.text;
        }
      }
    }
    preview.replaceChildren(table);
    if (data.truncated) preview.append(element('p', 'Preview covers the first 200 rows and 40 columns.'));
  }

  function mount(content, preview, kind, {fetchSheet, activeSheet, onSheet, onLoad}) {
    const panel = element('div');
    panel.className = `office-panel office-${kind}`;
    preview.classList.add('office-preview');
    panel.append(preview);
    content.append(panel);

    const tabs = element('div');
    tabs.className = 'office-tabs';
    tabs.setAttribute('role', 'group');
    tabs.setAttribute('aria-label', 'Worksheets');
    if (kind === 'excel') panel.append(tabs);

    let request = 0, sheet;
    async function show(index, initial = false) {
      const current = ++request;
      preview.dataset.loading = 'true';
      preview.replaceChildren(element('p', 'Loading…'));
      try {
        const data = await fetchSheet(index);
        if (request !== current || !preview.isConnected) return;
        delete preview.dataset.unavailable;
        if (kind === 'word') renderWord(preview, data);
        else {
          renderExcel(preview, data);
          sheet = data;
          if (tabs.children.length !== data.sheets.length ||
              data.sheets.some((name, i) => tabs.children[i].textContent !== name)) {
            tabs.replaceChildren(...data.sheets.map((name, i) => {
              const tab = element('button', name);
              tab.type = 'button';
              tab.addEventListener('click', () => show(i));
              return tab;
            }));
          }
          for (const [i, tab] of Array.from(tabs.children).entries()) {
            tab.setAttribute('aria-pressed', String(i === data.active));
          }
          onSheet(data.active, initial);
        }
        preview.dataset.loading = 'false';
        if (initial) onLoad();
      } catch (error) {
        if (request !== current || !preview.isConnected) return;
        if (initial && index !== 0) {
          await show(0, true);
          return;
        }
        preview.dataset.loading = 'false';
        preview.dataset.unavailable = 'true';
        preview.replaceChildren(element('p', error.message || 'Office preview unavailable.'));
      }
    }
    return {ready:show(activeSheet, true), show, fetchSheet, current:() => sheet};
  }

  window.ChalkboardOffice = {mount, columnName};
})();
