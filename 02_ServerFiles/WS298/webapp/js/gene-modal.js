(function () {
  'use strict';
  const modalElement = document.getElementById('geneModal');
  if (!modalElement) return;
  const body = document.getElementById('geneListBody');
  const badge = document.getElementById('geneCountBadge');
  const search = document.getElementById('geneSearch');
  const clear = document.getElementById('clearSearch');
  const endpoint = modalElement.dataset.summaryUrl;
  const metadata = new Map();
  const descriptions = new Map();
  let activeRows = [];
  let generation = 0;
  const modal = window.bootstrap && window.bootstrap.Modal
    ? window.bootstrap.Modal.getOrCreateInstance(modalElement)
    : {
        show() { modalElement.classList.add('show'); modalElement.style.display = 'block'; modalElement.removeAttribute('aria-hidden'); },
        hide() { modalElement.classList.remove('show'); modalElement.style.display = 'none'; modalElement.setAttribute('aria-hidden', 'true'); }
      };
  if (!(window.bootstrap && window.bootstrap.Modal)) {
    modalElement.querySelectorAll('[data-bs-dismiss="modal"]').forEach(button => button.addEventListener('click', () => modal.hide()));
  }

  function filterRows() {
    const query = search.value.trim().toLowerCase();
    let visible = 0;
    activeRows.forEach(row => {
      const data = metadata.get(row.id);
      row.element.hidden = ![row.id, data && data.resolved, data && data.geneName].some(value => value && value.toLowerCase().includes(query));
      if (!row.element.hidden) visible++;
    });
    badge.textContent = query ? visible + ' of ' + activeRows.length + ' genes' : activeRows.length + ' genes';
    body.querySelector('.no-gene-matches').hidden = visible > 0;
  }

  function applyMetadata(row, data) {
    metadata.set(row.id, data);
    row.name.textContent = data.geneName || 'Not available';
    row.biotype.textContent = data.biotype || 'Not available';
    row.link.textContent = data.resolved || row.id;
    if (data.wormbaseUrl && data.wormbaseUrl.startsWith('https://www.wormbase.org/')) row.link.href = data.wormbaseUrl;
  }

  function applyDescription(row, data) {
    applyMetadata(row, data);
    row.overview.textContent = data.overview || (data.overviewStatus === 'unavailable'
      ? 'Overview temporarily unavailable. Open the Gene ID to view WormBase.' : 'No overview available');
    row.overview.title = data.overviewSource ? 'Description supplied by the Alliance of Genome Resources (' + data.overviewSource + ')' : '';
  }

  function createRow(id) {
    const element = document.createElement('tr');
    const cell = () => { const td = document.createElement('td'); element.appendChild(td); return td; };
    const idCell = cell();
    idCell.className = 'text-nowrap fw-bold';
    const link = document.createElement('a');
    link.href = 'https://www.wormbase.org/species/c_elegans/gene/' + encodeURIComponent(id);
    link.target = '_blank'; link.rel = 'noopener noreferrer'; link.textContent = id;
    idCell.appendChild(link);
    const name = cell(); name.className = 'text-nowrap'; name.textContent = 'Loading...';
    const biotype = cell(); biotype.textContent = 'Loading...';
    const overview = cell(); overview.textContent = 'Loading overview...';
    const row = { id, element, link, name, biotype, overview };
    if (metadata.has(id)) applyMetadata(row, metadata.get(id));
    if (descriptions.has(id)) applyDescription(row, descriptions.get(id).data);
    return row;
  }

  async function loadMetadata(rows, version) {
    const missing = rows.filter(row => !metadata.has(row.id));
    for (let offset = 0; offset < missing.length && version === generation; offset += 500) {
      const chunk = missing.slice(offset, offset + 500);
      const params = new URLSearchParams({ metadataOnly: '1' });
      chunk.forEach(row => params.append('geneId', row.id));
      try {
        const response = await fetch(endpoint, { method: 'POST', credentials: 'same-origin', body: params });
        if (!response.ok) throw new Error('HTTP ' + response.status);
        const data = await response.json();
        data.genes.forEach(gene => metadata.set(gene.gene, gene));
        if (version !== generation) return;
        chunk.forEach(row => applyMetadata(row, metadata.get(row.id)));
        filterRows();
      } catch (error) {
        if (version !== generation) return;
        chunk.forEach(row => { row.name.textContent = 'Not available'; row.biotype.textContent = 'Not available'; });
      }
    }
  }

  async function loadDescriptions(rows, version) {
    let next = 0;
    async function worker() {
      while (next < rows.length && version === generation) {
        const row = rows[next++];
        let cached = descriptions.get(row.id);
        if (!cached || cached.expires < Date.now()) {
          try {
            const response = await fetch(endpoint + '?geneId=' + encodeURIComponent(row.id), { credentials: 'same-origin' });
            if (!response.ok) throw new Error('HTTP ' + response.status);
            const data = await response.json();
            cached = { data, expires: Date.now() + (data.overviewStatus === 'unavailable' ? 30000 : 3600000) };
            descriptions.set(row.id, cached);
            metadata.set(row.id, data);
          } catch (error) {
            if (version === generation) row.overview.textContent = 'Overview temporarily unavailable. Open the Gene ID to view WormBase.';
            continue;
          }
        }
        if (version !== generation) return;
        applyDescription(row, cached.data);
        filterRows();
      }
    }
    // Bound concurrent requests; search filters existing rows without repeating lookups.
    await Promise.all(Array.from({ length: Math.min(4, rows.length) }, worker));
  }

  document.addEventListener('click', async event => {
    const link = event.target.closest('.gene-list-link');
    if (!link) return;
    event.preventDefault();
    const version = ++generation;
    search.value = '';
    const ids = (link.dataset.genes || '').split(',').map(id => id.trim()).filter(Boolean);
    activeRows = ids.map(createRow);
    body.replaceChildren(...activeRows.map(row => row.element));
    const empty = document.createElement('tr'); empty.className = 'no-gene-matches';
    const emptyCell = document.createElement('td'); emptyCell.colSpan = 4; emptyCell.className = 'text-center py-4'; emptyCell.textContent = 'No genes found';
    empty.appendChild(emptyCell); body.appendChild(empty);
    filterRows(); modal.show();
    await loadMetadata(activeRows, version);
    if (version === generation) await loadDescriptions(activeRows, version);
  });
  modalElement.addEventListener('hidden.bs.modal', () => { generation++; });
  search.addEventListener('input', filterRows);
  clear.addEventListener('click', () => { search.value = ''; filterRows(); search.focus(); });
}());
