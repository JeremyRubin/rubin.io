(() => {
  const trigger = document.querySelector('.search-open');
  const dialog = document.querySelector('#search');
  const input = dialog.querySelector('input');
  const status = dialog.querySelector('[role=status]');
  const results = dialog.querySelector('.search-results');
  let pages;

  function search() {
    if (!pages) return;
    const query = input.value.trim().toLowerCase().replace(/\bbip[- ]?(\d+)\b/g, 'bip $1');
    results.replaceChildren();
    if (!query) {
      status.textContent = 'Search by title, topic or year.';
      return;
    }

    const terms = query.split(/\s+/);
    const matches = [];
    for (const page of pages) {
      if (!terms.every(term => page.text.includes(term))) continue;
      const score = page.heading === query ? 100 :
        terms.filter(term => page.heading.includes(term)).length +
        (page.heading.includes(query) ? 3 : 0);
      matches.push({ page, score });
    }
    matches.sort((a, b) => b.score - a.score);
    status.textContent = matches.length
      ? matches.length + (matches.length === 1 ? ' result' : ' results')
      : 'No matches. Try fewer words.';

    for (const { page } of matches) {
      const link = document.createElement('a');
      link.href = page.url;
      const label = document.createElement('span');
      label.className = 'meta';
      label.textContent = [page.section, page.year].filter(Boolean).join(' · ');
      const title = document.createElement('strong');
      title.textContent = page.title;
      link.append(label, title);
      if (page.body) {
        const body = page.body.toLowerCase();
        const hit = terms.find(term => !page.heading.includes(term) && body.includes(term));
        const start = hit ? Math.max(0, body.indexOf(hit) - 42) : 0;
        link.append((start ? '…' : '') + page.body.slice(start, start + 150) +
          (start + 150 < page.body.length ? '…' : ''));
      }
      results.append(link);
    }
  }

  async function openSearch() {
    dialog.showModal();
    input.select();
    if (!pages) {
      status.textContent = 'Loading index…';
      try {
        const response = await fetch('/index.json');
        if (!response.ok) throw new Error(response.status);
        pages = (await response.json()).map(page => ({
          ...page,
          heading: page.title.toLowerCase(),
          text: [page.title, page.section, page.year, page.body].join(' ').toLowerCase()
        }));
      } catch {
        status.textContent = 'Search unavailable. Close and reopen to retry.';
        return;
      }
    }
    search();
  }

  if (!/Mac|iPhone|iPad/.test(navigator.platform)) trigger.querySelector("kbd").textContent = "Ctrl K";
  trigger.hidden = false;
  trigger.addEventListener('click', openSearch);
  dialog.querySelector('button').addEventListener('click', () => dialog.close());
  document.addEventListener('keydown', event => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      if (!dialog.open) openSearch();
    }
  });
  input.addEventListener('input', search);
  input.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.isComposing) results.firstElementChild?.click();
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      results.firstElementChild?.focus();
    }
  });
})();
