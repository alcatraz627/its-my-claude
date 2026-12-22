// One tooltip for every page an agent builds: a name, at most one fact under it, and
// the key that does the same thing, drawn as a cap.
//
//   <button data-tip="Zoom in" data-key="+">
//
// The text is data-tip, or title for markup another app draws too. The fact follows
// " · " or a short name and a colon. The key is always data-key, filled from the page's
// own list of keys, so a moved key moves here. Only "(Esc)" and "(Enter)" may be typed.
// Guide: conventions/pages.md, section "Tooltips". Styles: tip.css
(function () {
  const DELAY = 350;
  const has = '[data-tip], [title]';
  const tip = document.createElement('div');
  tip.className = 'kit-tip'; tip.setAttribute('role', 'tooltip');
  if ('popover' in tip) tip.popover = 'manual';   // above an open dialog, whatever its layer
  let target = null, lifted = null, timer = 0;

  function parts(el, text) {
    let keys = el.dataset.key || '';
    const typed = !keys && text.match(/\s*\((Esc|Enter)\)$/);
    if (typed) { keys = typed[1]; text = text.slice(0, typed.index); }
    const at = text.match(/^(.*?) · (.*)$/s) || text.match(/^(\S+(?: \S+){0,2}): (.*)$/s);
    return { name: at ? at[1] : text, fact: at ? at[2] : '', keys: keys.split(' ').filter(Boolean) };
  }
  function line(cls, text, tag = 'span') {
    const s = document.createElement(tag); s.className = cls; s.textContent = text; return s;
  }
  function hide() {
    clearTimeout(timer);
    if (target && lifted !== null && !target.hasAttribute('title')) target.setAttribute('title', lifted);
    target = null; lifted = null;
    if (tip.isConnected) { if (tip.popover) tip.hidePopover(); tip.remove(); }
  }
  function show() {
    if (!target?.isConnected || target.getAttribute('aria-expanded') === 'true') return;   // an open menu replaces its tooltip
    const p = parts(target, target.dataset.tip || lifted || '');
    tip.replaceChildren(line('kit-tip-name', p.name));
    if (p.fact) tip.append(line('kit-tip-fact', p.fact));
    if (p.keys.length) { const k = line('kit-tip-keys', ''); k.append(...p.keys.map(x => line('', x, 'kbd'))); tip.append(k); }
    document.body.append(tip);
    if (tip.popover) tip.showPopover();
    const r = target.getBoundingClientRect(), t = tip.getBoundingClientRect();
    const below = r.bottom + 6 + t.height <= innerHeight - 4;
    tip.style.top = Math.round(below ? r.bottom + 6 : Math.max(4, r.top - t.height - 6)) + 'px';
    tip.style.left = Math.round(Math.max(4, Math.min(r.left + r.width / 2 - t.width / 2, innerWidth - t.width - 4))) + 'px';
  }
  function rest(el, wait) {
    if (el === target) return;
    hide();
    const text = (el.dataset.tip || el.getAttribute('title') || '').trim();
    // Words already on the control in full are not worth saying twice.
    if (!text || (!el.dataset.key && text === el.textContent.trim() && el.scrollWidth <= el.clientWidth)) return;
    target = el;
    // The browser would draw its own tooltip over this one, so the title is off while ours is due.
    if (el.hasAttribute('title')) { lifted = el.getAttribute('title'); el.removeAttribute('title'); }
    timer = setTimeout(show, wait);
  }

  document.addEventListener('pointerover', e => {
    if (e.pointerType === 'touch') return;   // a finger does not rest on a control
    const el = e.target.closest?.(has); if (el) rest(el, DELAY);
  });
  document.addEventListener('pointerout', e => { if (target && !target.contains(e.relatedTarget)) hide(); });
  document.addEventListener('focusin', e => { const el = e.target.closest?.(has); if (el && el.matches(':focus-visible')) rest(el, DELAY); });
  document.addEventListener('focusout', hide);
  for (const ev of ['pointerdown', 'scroll', 'keydown']) document.addEventListener(ev, hide, true);
})();
