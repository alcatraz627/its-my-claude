// Every picture on the page follows two choices: the screen size, and the page's own dark or light look.
(function () {
  const root = document.documentElement;
  const made = {};
  const url = (id) => made[id] || (made[id] = URL.createObjectURL(new Blob([Uint8Array.from(atob(SHOTS[id].b), c => c.charCodeAt(0))], { type: 'image/webp' })));
  const word = { dark: 'Dark', light: 'Light' };
  const views = Object.fromEntries([...document.querySelectorAll('[data-view]')].filter(b => b.matches('button')).map(b => [b.dataset.view, b.textContent]));
  const first = Object.keys(views)[0];
  document.body.dataset.view = first || 'desk';
  document.body.dataset.look = 'page';

  // The pictures one figure shows now, and what it could not show as asked.
  function chosen(fig) {
    const shots = JSON.parse(fig.dataset.shots);
    const view = document.body.dataset.view, look = root.dataset.theme === 'light' ? 'light' : 'dark';
    const has = Object.keys(shots).filter(k => shots[k]);
    const at = has.some(k => k.startsWith(view + '.')) ? view : (has[0] || '').split('.')[0];
    const looks = document.body.dataset.look === 'both' ? ['dark', 'light'] : [look];
    let keys = looks.map(l => at + '.' + l).filter(k => shots[k]);
    if (!keys.length) keys = has.filter(k => k.startsWith(at + '.')).slice(0, 1);
    const only = [];
    if (at !== view && views[at]) only.push(views[at]);
    if (keys.length === 1 && !looks.includes(keys[0].split('.')[1]) || keys.length < looks.length) only.push(word[keys[0] && keys[0].split('.')[1]]);
    return { ids: keys.map(k => shots[k]), only: only.filter(Boolean).join(', ') };
  }
  function draw() {
    for (const fig of document.querySelectorAll('.sc-shot')) {
      const { ids, only } = chosen(fig);
      const open = fig.querySelector('.sc-open');
      const box = SHOTS[ids[0]];
      if (box && !fig.classList.contains('is-part')) open.style.aspectRatio = (box.w * ids.length) + ' / ' + Math.min(box.h, box.w > 700 ? box.w * 0.72 : box.h);
      open.replaceChildren(...ids.map(id => { const i = new Image(); i.alt = ''; i.loading = 'lazy'; i.src = url(id); return i; }));
      const note = fig.querySelector('.sc-only');
      note.textContent = only && only + ' only';
      note.hidden = !only;
    }
    if (!box.hidden) fill();
  }

  const box = document.querySelector('.sc-box');
  let at = null, back = null;
  const shown = () => [...document.querySelectorAll('.sc-shot')].filter(f => f.offsetParent);
  function fill() {
    const { ids, only } = chosen(at);
    box.querySelector('b').textContent = at.dataset.name;
    box.querySelector('.sc-boxbar .kit-dim').textContent = only && only + ' only';
    box.querySelector('.sc-boxpics').replaceChildren(...ids.map(id => { const i = new Image(); i.alt = at.dataset.name; i.src = url(id); return i; }));
  }
  let list = [];
  function open(fig) { list = shown(); back = document.activeElement; at = fig; box.hidden = false; document.body.style.overflow = 'hidden'; fill(); box.querySelector('[data-close]').focus(); }
  function close() { box.hidden = true; document.body.style.overflow = ''; if (back) back.focus(); }
  function step(n) { at = list[(list.indexOf(at) + n + list.length) % list.length]; fill(); }

  document.addEventListener('click', e => {
    const o = e.target.closest('.sc-open'); if (o) return open(o.closest('.sc-shot'));
    if (e.target.closest('[data-close]') || e.target.classList.contains('sc-boxpics')) return close();
    const s = e.target.closest('[data-step]'); if (s) return step(Number(s.dataset.step));
    const g = e.target.closest('[data-goto]'); if (g) return document.querySelector('[data-kit-tab="' + g.dataset.goto + '"]').click();
    const c = e.target.closest('.sc-seg button');
    if (c) { pick(c); }
  });
  function pick(c) {
    for (const b of c.parentElement.children) { b.setAttribute('aria-checked', String(b === c)); b.tabIndex = b === c ? 0 : -1; }
    if (c.dataset.view) document.body.dataset.view = c.dataset.view; else document.body.dataset.look = c.dataset.look;
    draw();
  }
  document.querySelectorAll('.sc-seg').forEach(s => { [...s.children].forEach((b, i) => { b.tabIndex = i ? -1 : 0; });
    s.addEventListener('keydown', e => { const n = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (!n) return; e.preventDefault(); const all = [...s.children]; const next = all[(all.indexOf(document.activeElement) + n + all.length) % all.length]; next.focus(); pick(next); }); });
  document.addEventListener('keydown', e => {
    if (box.hidden) return;
    if (e.key === 'Escape') close();
    else if (e.key === 'ArrowRight') step(1);
    else if (e.key === 'ArrowLeft') step(-1);
    else if (e.key === 'Tab') { const b = [...box.querySelectorAll('button')]; const i = b.indexOf(document.activeElement); e.preventDefault(); b[(i + (e.shiftKey ? -1 : 1) + b.length) % b.length].focus(); }
  });
  // The two switches live in the bar, and only over a tab that has pictures.
  const ctl = document.querySelector('.sc-ctl');
  document.querySelector('.kit-bar-inner').insertBefore(ctl, document.querySelector('.kit-theme'));
  const place = () => { ctl.hidden = !shown().length; };
  document.querySelector('.kit-tabs').addEventListener('click', place);
  place();
  new MutationObserver(draw).observe(root, { attributes: true, attributeFilter: ['data-theme'] });
  draw();
})();
