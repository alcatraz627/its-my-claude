// Behaviour every page shares: the theme switch, tables that scroll inside
// their own box, table headers that follow the reader, and plain tabs.
// Inlined into a page by pagekit.py. Guide: conventions/pages.md
(function () {
  const root = document.documentElement;

  // Theme. Follows the OS until the reader chooses. Only an explicit choice is stored,
  // because saving the OS value would pin the page to whatever the OS was on the first visit.
  function readTheme() { try { return localStorage.getItem('kit-theme'); } catch (e) { return null; } }
  const osLight = window.matchMedia('(prefers-color-scheme: light)');
  function osTheme() { return osLight.matches ? 'light' : 'dark'; }
  function applyTheme(t) {
    root.dataset.theme = t;
    document.body.classList.toggle('light', t === 'light');
    document.querySelectorAll('[data-kit-theme]').forEach(b => {
      const label = 'Switch to ' + (t === 'light' ? 'dark' : 'light') + ' theme';
      b.setAttribute('aria-label', label);
      b.dataset.tip = label;
    });
  }
  applyTheme(readTheme() || osTheme());
  osLight.addEventListener('change', () => { if (!readTheme()) applyTheme(osTheme()); });
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-kit-theme]'); if (!b) return;
    const next = root.dataset.theme === 'light' ? 'dark' : 'light';
    applyTheme(next);
    try { localStorage.setItem('kit-theme', next); } catch (err) {}
  });

  // Every table scrolls sideways inside its own box, never the whole page.
  const wrapTables = within => within.querySelectorAll('table').forEach(t => {
    if (t.parentElement.classList.contains('kit-table-wrap')) return;
    const w = document.createElement('div'); w.className = 'kit-table-wrap';
    t.parentNode.insertBefore(w, t); w.appendChild(t);
  });
  document.querySelectorAll('.kit-page').forEach(wrapTables);

  // Table headers follow the reader. CSS sticky cannot do this, because a
  // header cannot stick past the scroll box its table sits in.
  const bar = document.querySelector('.kit-bar');
  let queued = false;
  function stick() {
    queued = false;
    const under = bar ? bar.getBoundingClientRect().bottom : 0;
    document.querySelectorAll('.kit-page table').forEach(t => {
      const h = t.tHead; if (!h || t.offsetParent === null) return;
      const lid = t.closest('.kit-read')?.querySelector('.kit-read-bar');   // a record's own bar sits under the page's
      const top = lid ? lid.getBoundingClientRect().bottom : under;
      const box = t.getBoundingClientRect();
      const dy = (box.top < top && box.bottom - h.offsetHeight - 40 > top) ? Math.round(top - box.top) : 0;
      h.style.transform = dy ? 'translateY(' + dy + 'px)' : '';
      h.classList.toggle('kit-stuck', dy > 0);
    });
  }
  function queue() { if (!queued) { queued = true; requestAnimationFrame(stick); } }
  window.addEventListener('scroll', queue, { passive: true });
  window.addEventListener('resize', queue);

  // Tabs. A button with data-kit-tab="x" shows the element with data-kit-panel="x".
  const tabs = Array.from(document.querySelectorAll('[data-kit-tab]'));
  function show(name) {
    tabs.forEach(t => t.setAttribute('aria-selected', String(t.dataset.kitTab === name)));
    document.querySelectorAll('[data-kit-panel]').forEach(p => { p.hidden = p.dataset.kitPanel !== name; });
    window.scrollTo(0, 0); queue();
    document.dispatchEvent(new CustomEvent('kit-tab', { detail: name }));
  }
  tabs.forEach(t => t.addEventListener('click', () => { show(t.dataset.kitTab); try { history.replaceState(null, '', '#' + t.dataset.kitTab); } catch (e) {} }));
  if (tabs.length) {
    const named = () => (location.hash || '').slice(1);
    const has = name => tabs.some(t => t.dataset.kitTab === name);
    show(has(named()) ? named() : tabs[0].dataset.kitTab);
    window.addEventListener('hashchange', () => { if (tabs.some(t => t.dataset.kitTab === named() && t.getAttribute('aria-selected') !== 'true')) show(named()); });   // a link in the page can open a tab
  }

  // Section links. The one being read is marked, and kept in sight when the row is wider than a phone.
  const links = Array.from(document.querySelectorAll('.kit-sections a'));
  if (links.length) {
    const heads = links.map(a => document.getElementById(decodeURIComponent(a.hash.slice(1))));
    let now = null;
    const mark = () => {
      const end = innerHeight + scrollY >= root.scrollHeight - 2, edge = (bar ? bar.offsetHeight : 0) + innerHeight * 0.25;
      const at = end ? links.length - 1 : Math.max(0, heads.filter(h => h && h.getBoundingClientRect().top < edge).length - 1);
      if (links[at] === now) return;
      now?.removeAttribute('aria-current'); now = links[at]; now.setAttribute('aria-current', 'true');
      const row = now.parentElement; row.scrollLeft = now.offsetLeft - (row.clientWidth - now.offsetWidth) / 2;
    };
    window.addEventListener('scroll', mark, { passive: true }); mark();
  }
  window.kit = { show, wrapTables };
})();
