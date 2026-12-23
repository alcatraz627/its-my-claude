// Many records on one page: pick one from a list that stays in view, read it beside the list,
// and go to the next with one key. Search, filters and a link to each record come with it.
// Built by pagekit.browse(); inlined only on a page that uses it. Guide: conventions/pages.md
//
// A page that draws records itself sets this in its own script:
//   kitBrowse.ask = { draw(id, box) { box.innerHTML = ... }, text(id) { return 'words to search' } }
window.kitBrowse = window.kitBrowse || {};
document.addEventListener('DOMContentLoaded', () => {
  const el = document.querySelector('[data-kit-browse]'); if (!el) return;
  const name = el.dataset.kitBrowse, many = el.dataset.many, page = window.kitBrowse[name] || {};
  const $ = s => el.querySelector(s), $$ = s => Array.from(el.querySelectorAll(s));
  const root = document.documentElement, phone = matchMedia('(max-width: 820px)');
  const list = $('.kit-list'), box = $('.kit-record'), input = $('.kit-search input'), controls = $$('[data-filter]');
  const bar = document.querySelector('.kit-bar'), find = $('.kit-find'), lid = $('.kit-read-bar');
  const panel = el.closest('[data-kit-panel]'), pageTitle = document.title;
  const bodies = new Map($$('template[data-record]').map(t => [t.dataset.record, t]));
  const groups = $$('.kit-group').map(head => ({ head, rows: [] }));

  let under = null;
  Array.from(list.children).forEach(e => { if (e.matches('.kit-group')) under = groups.find(g => g.head === e); else if (under && e.matches('.kit-row')) under.rows.push(e); });
  const all = $$('.kit-row').map((row, at) => ({ row, at, id: row.dataset.id, tags: JSON.parse(row.dataset.tags), name: row.querySelector('.kit-row-name').textContent, line: row.querySelector('.kit-row-line')?.textContent || '' }));
  const order = Array.from(list.children), byId = new Map(all.map(r => [r.id, r]));
  const chosen = {}; controls.forEach(c => { chosen[c.dataset.filter] = new Set(); });
  let shown = all, current = null, before = null, pushed = false, listAt = 0, wrote = null;

  // Words are gathered on the first search, so a big page opens without reading every record.
  const bodyOf = r => r.body ??= [r.row.dataset.find || '', page.text ? page.text(r.id) : bodies.get(r.id)?.content.textContent || ''].join('\n').replace(/\s+/g, ' ');
  const hay = r => r.hay ??= [r.id, r.name, r.line, r.row.querySelector('.kit-row-side').textContent, bodyOf(r)].join('\n').toLowerCase();
  const words = () => input.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const passes = (r, but) => controls.length === 0 || Object.entries(chosen).every(([k, set]) => k === but || !set.size || (r.tags[k] || []).some(v => set.has(v)));

  function heights() {
    if (bar) root.style.setProperty('--kit-bar-h', bar.offsetHeight + 'px');
    if (find.offsetHeight) root.style.setProperty('--kit-find-h', find.offsetHeight + 'px');
  }
  new ResizeObserver(heights).observe(find); if (bar) new ResizeObserver(heights).observe(bar); heights();

  /* ---- the list ---- */
  function filter() {
    const ws = words(), q = input.value.trim().toLowerCase(), hit = all.filter(r => ws.every(w => hay(r).includes(w)));
    shown = hit.filter(r => passes(r));
    if (ws.length) {
      // An exact name comes first, then names that match, then records that only mention the words.
      const rank = r => { const n = r.name.toLowerCase(); return n === q || r.id.toLowerCase() === q ? 0 : n.startsWith(q) ? 1 : ws.every(w => n.includes(w)) ? 2 : 3; };
      shown = shown.map(r => [rank(r), r]).sort((a, b) => a[0] - b[0] || a[1].at - b[1].at).map(x => x[1]);
    }
    const on = new Set(shown);
    all.forEach(r => { r.row.hidden = !on.has(r); mention(r, on.has(r) ? ws : []); });
    if (ws.length) list.append(...shown.map(r => r.row)); else list.append(...order);
    groups.forEach(({ head, rows }) => { const n = rows.filter(r => !r.hidden).length; head.hidden = !n || ws.length > 0; head.lastElementChild.textContent = n; });
    // Each choice shows how many it would leave, so nobody picks one that leaves nothing.
    controls.forEach(c => {
      const key = c.dataset.filter, left = hit.filter(r => passes(r, key)), n = v => left.filter(r => (r.tags[key] || []).includes(v)).length;
      if (c.tagName === 'SELECT') {
        Array.from(c.options).slice(1).forEach(o => { o.dataset.word ??= o.textContent; const k = n(o.value); o.textContent = o.dataset.word + ' ' + k; o.disabled = !k && !chosen[key].has(o.value); });
        c.value = [...chosen[key]][0] || ''; c.parentElement.classList.toggle('kit-on', !!c.value);
      } else { const k = n(c.value); c.lastElementChild.textContent = k; c.classList.toggle('kit-zero', !k); c.setAttribute('aria-pressed', String(chosen[key].has(c.value))); }
    });
    const filtered = ws.length > 0 || Object.values(chosen).some(s => s.size);
    $('.kit-count').textContent = filtered ? shown.length + ' of ' + all.length : all.length + ' ' + many;
    $$('[data-clear]').forEach(b => { b.hidden = !filtered; });
    const none = !shown.length; $('.kit-split').hidden = none; $('[data-nothing]').hidden = !none;
    if (none) $('[data-nothing] .kit-state-text').textContent = !all.length ? 'This page was built with none.' : ws.length ? 'Fewer words may find more.' : 'No record has all of these.';
    if (none && !all.length) $('[data-nothing] .kit-state-title').textContent = 'No ' + many;
  }
  // A record found by words that are not in its row says where they are.
  function mention(r, ws) {
    const seen = (r.name + ' ' + r.line).toLowerCase(), miss = ws.find(w => !seen.includes(w)), at = miss ? bodyOf(r).toLowerCase().indexOf(miss) : -1;
    if (at < 0 && !r.said) return;
    let line = r.row.querySelector('.kit-row-line');
    if (at < 0) { if (r.line) line.textContent = r.line; else line?.remove(); r.said = false; return; }
    if (!line) { line = document.createElement('span'); line.className = 'kit-row-line'; r.row.append(line); }
    const text = bodyOf(r), from = at < 34 ? 0 : text.lastIndexOf(' ', at - 24) + 1, to = text.indexOf(' ', at + miss.length + 40);
    line.textContent = text.slice(from, to < 0 ? undefined : to); r.said = true;
  }
  function paint() {
    if (!window.CSS?.highlights) return;
    CSS.highlights.delete('kit-find');
    const ws = words(); if (!ws.length) return;
    const ranges = [];
    [...shown.slice(0, 60).map(r => r.row), box].forEach(part => {
      const walk = document.createTreeWalker(part, NodeFilter.SHOW_TEXT);
      for (let n; (n = walk.nextNode());) { const t = n.data.toLowerCase(); ws.forEach(w => { for (let i = t.indexOf(w); i >= 0; i = t.indexOf(w, i + w.length)) { const r = new Range(); r.setStart(n, i); r.setEnd(n, i + w.length); ranges.push(r); } }); }
    });
    CSS.highlights.set('kit-find', new Highlight(...ranges));
  }
  // Scrolls the list and never the page.
  function reveal(row) {
    if (phone.matches || !row.offsetParent) return;
    const top = row.offsetTop - list.scrollTop, over = 38 + (groups.length && !words().length ? 32 : 0);
    if (top < over) list.scrollTop = row.offsetTop - over; else if (top + row.offsetHeight > list.clientHeight) list.scrollTop = row.offsetTop + row.offsetHeight - list.clientHeight + 8;
  }

  /* ---- the record ---- */
  function show(r) {
    if (r !== current) {
      current?.row.removeAttribute('aria-current'); current = r;
      box.textContent = '';
      if (r) {
        r.row.setAttribute('aria-current', 'true'); box.dataset.id = r.id;
        const h = document.createElement('h2'), m = r.row.querySelector('.kit-mark'), into = document.createElement('div');
        h.className = 'kit-record-title'; if (m) h.append(m.cloneNode(true)); h.append(r.name);
        box.append(h, into);
        if (page.draw) page.draw(r.id, into); else { const t = bodies.get(r.id); if (t) into.append(t.content.cloneNode(true)); }
        window.kit?.wrapTables(into);
        // Scrolled deep into the last record, the next one still starts at its top.
        if (lid.offsetParent) { const start = $('.kit-split').getBoundingClientRect().top - parseFloat(getComputedStyle(lid).top); if (start < 0) scrollBy(0, start); }
      }
    }
    if (r) { const at = shown.indexOf(r); $('.kit-place').textContent = at + 1 + ' of ' + shown.length; $('[data-step="-1"]').disabled = at <= 0; $('[data-step="1"]').disabled = at >= shown.length - 1; reveal(r.row); }
    paint();
  }
  const settle = () => show(shown.includes(current) ? current : shown[0] || null);
  function view(v) {
    if (el.dataset.view === v) return;
    if (v === 'read') listAt = scrollY;
    el.dataset.view = v;
    if (phone.matches) scrollTo(0, v === 'read' ? Math.max(0, el.getBoundingClientRect().top + scrollY - (bar ? bar.offsetHeight : 0)) : listAt);
  }
  const reading = () => el.dataset.view === 'read';
  // The keys belong to the list only while it is what the reader is looking at.
  const visible = () => { const r = el.getBoundingClientRect(); return r.height > 0 && r.top < innerHeight * 0.6 && r.bottom > 0; };

  /* ---- the address: #ask/<id>?result=fail,miss&q=words ---- */
  function address() {
    const p = Object.entries(chosen).filter(([, s]) => s.size).map(([k, s]) => k + '=' + [...s].map(encodeURIComponent).join(','));
    if (input.value.trim()) p.push('q=' + encodeURIComponent(input.value.trim()));
    return '#' + name + (current && (!phone.matches || reading()) ? '/' + encodeURIComponent(current.id) : '') + (p.length ? '?' + p.join('&') : '');
  }
  function write(push) {
    wrote = address();
    if (push) history.scrollRestoration = 'manual';   // going back returns to the row, not to the top
    try { history[push ? 'pushState' : 'replaceState'](null, '', wrote); } catch (e) {}
    document.title = current && wrote.includes('/') ? current.name + ' · ' + pageTitle : pageTitle;
  }
  function route() {
    if (location.hash === wrote) return true;
    const m = location.hash.match(/^#([^/?]+)(?:\/([^?]*))?(?:\?(.*))?$/); if (!m || m[1] !== name) return false;
    let id = ''; const read = s => { try { return decodeURIComponent(s); } catch (e) { return s; } };
    if (m[2]) id = read(m[2]);
    if (m[3] !== undefined || !byId.has(id)) {
      Object.values(chosen).forEach(s => s.clear()); input.value = '';
      (m[3] || '').split('&').forEach(kv => { const i = kv.indexOf('='), k = kv.slice(0, i), v = kv.slice(i + 1); if (k === 'q') input.value = read(v); else if (chosen[k]) v.split(',').map(read).filter(x => all.some(r => (r.tags[k] || []).includes(x))).forEach(x => chosen[k].add(x)); });
    }
    filter();
    const r = byId.get(id);
    // A link to a record always opens it, even when the filters beside it would hide it.
    if (r && !shown.includes(r)) { Object.values(chosen).forEach(s => s.clear()); input.value = ''; filter(); }
    if (panel?.hidden) window.kit?.show(panel.dataset.kitPanel);
    if (r) show(r); else settle();
    view(r ? 'read' : 'list'); wrote = location.hash;
    if (!panel && el.getBoundingClientRect().top > innerHeight * 0.5) el.scrollIntoView();
    return true;
  }

  /* ---- hands ---- */
  function step(by) {
    const at = shown.indexOf(current), r = shown[at < 0 ? 0 : at + by]; if (!r) return;
    const inList = list.contains(document.activeElement);
    before = null; show(r); if (inList) r.row.focus({ preventScroll: true }); write();
  }
  function changed() { before = null; filter(); settle(); write(); }
  function clear() { Object.values(chosen).forEach(s => s.clear()); input.value = ''; changed(); }
  function leaveSearch() {
    // What was open before a search is open again, unless a result was opened.
    const back = before; input.value = ''; before = null; filter(); if (back && shown.includes(back)) show(back); else settle(); write();
  }
  el.addEventListener('click', e => {
    const row = e.target.closest('.kit-row');
    if (row) {
      if (e.metaKey || e.ctrlKey || e.shiftKey) return;   // the browser opens a new tab
      e.preventDefault(); before = null; const from = reading(); show(byId.get(row.dataset.id)); view('read');
      pushed = phone.matches && !from; write(pushed);
      if (e.detail === 0 || phone.matches) box.focus({ preventScroll: true });
      return;
    }
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.filter) { const s = chosen[b.dataset.filter]; if (!s.delete(b.value)) s.add(b.value); changed(); }
    else if (b.dataset.step) step(+b.dataset.step);
    else if ('clear' in b.dataset) { clear(); if (!phone.matches) input.focus({ preventScroll: true }); }
    else if ('back' in b.dataset) close();
    else if ('copy' in b.dataset) copy(b);
  });
  function close() {
    const row = current?.row;
    if (phone.matches) { if (pushed) { pushed = false; history.back(); } else { view('list'); write(); } }
    row?.focus({ preventScroll: true });
  }
  function copy(b) {
    const words = b.innerHTML, said = ok => { b.innerHTML = '<svg class="kit-i" aria-hidden="true"><use href="#kit-i-' + (ok ? 'check' : 'alert') + '"/></svg>' + (ok ? 'Copied' : 'Copy failed'); setTimeout(() => { b.innerHTML = words; }, 1600); };
    const link = location.href.split('#')[0] + '#' + name + '/' + encodeURIComponent(current.id);
    navigator.clipboard ? navigator.clipboard.writeText(link).then(() => said(true), () => said(false)) : said(false);
  }
  el.addEventListener('change', e => { const c = e.target; if (c.tagName !== 'SELECT' || !c.dataset.filter) return; const s = chosen[c.dataset.filter]; s.clear(); if (c.value) s.add(c.value); changed(); });
  input.addEventListener('input', () => {
    if (!words().length) { leaveSearch(); return; }
    before = before || current; filter(); list.scrollTop = 0; show(shown[0] || null); write();
  });
  input.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); step(e.key === 'ArrowDown' ? 1 : -1); }
    else if (e.key === 'Enter' && current && !e.isComposing) { e.preventDefault(); current.row.click(); }
    else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); if (input.value) leaveSearch(); else input.blur(); }
  });
  document.addEventListener('keydown', e => {
    if (e.defaultPrevented || !el.offsetParent || document.querySelector('dialog[open]')) return;
    const typing = /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName) || e.target.isContentEditable, cmd = e.metaKey || e.ctrlKey;
    if ((cmd && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'k') || (e.key === '/' && !cmd && !typing)) { e.preventDefault(); if (phone.matches) view('list'); if (!visible()) el.scrollIntoView(); input.focus({ preventScroll: true }); input.select(); return; }
    if (cmd || e.altKey || e.shiftKey || typing || !visible()) return;
    // Inside a record the arrows scroll it. j and k always move.
    const arrow = !box.contains(document.activeElement) && !e.target.closest('summary') && { ArrowDown: 1, ArrowUp: -1 }[e.key], by = { j: 1, k: -1 }[e.key] || arrow;
    if (by && !(phone.matches && !reading())) { e.preventDefault(); step(by); }
    else if (e.key === 'Escape' && box.contains(document.activeElement)) { e.preventDefault(); close(); }
  });
  addEventListener('hashchange', route); addEventListener('popstate', route);
  document.addEventListener('kit-tab', e => { if (panel && e.detail === panel.dataset.kitPanel) { heights(); if (current) reveal(current.row); if (location.hash.slice(1) === e.detail) write(); } else document.title = pageTitle; });

  filter(); if (!route()) settle();
});
