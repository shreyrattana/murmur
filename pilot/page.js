// Runs inside pages in PC Pilot's own browser, in a separate world the page's scripts can't see or change.
(() => {
  if (self.pilot) return;
  const refs = new Map(), ids = new WeakMap(); let n = 0;
  const ROLES = { A: 'link', BUTTON: 'button', SELECT: 'combobox', TEXTAREA: 'textbox', SUMMARY: 'button', IMG: 'image', H1: 'heading', H2: 'heading', H3: 'heading',
    H4: 'heading', NAV: 'navigation', MAIN: 'main', FORM: 'form', TABLE: 'table', TR: 'row', TD: 'cell', TH: 'columnheader', LI: 'listitem', IFRAME: 'iframe', DIALOG: 'dialog', CANVAS: 'canvas', VIDEO: 'video' };
  const INPUTS = { checkbox: 'checkbox', radio: 'radio', button: 'button', submit: 'button', reset: 'button', image: 'button', range: 'slider', file: 'file' };
  const ACTS = 'a[href],button,input,select,textarea,summary,[role=button],[role=link],[role=menuitem],[role=menuitemradio],[role=menuitemcheckbox],[role=tab],[role=option],' +
    '[role=checkbox],[role=radio],[role=switch],[role=textbox],[role=combobox],[role=searchbox],[contenteditable=""],[contenteditable=true],[onclick]';
  const squash = (s, max = 120) => { s = (s || '').replace(/\s+/g, ' ').trim(); return s.length > max ? s.slice(0, max - 1) + '…' : s; };
  const acts = e => e.matches && e.matches(ACTS);
  const role = e => e.getAttribute('role') || (e.tagName === 'INPUT' ? INPUTS[e.type] || 'textbox' : ROLES[e.tagName]) || (e.isContentEditable ? 'textbox' : '');
  const shown = e => { const s = getComputedStyle(e); if (s.display === 'none' || s.visibility === 'hidden' || +s.opacity === 0) return false; const b = e.getBoundingClientRect(); return b.width > 0 && b.height > 0 || s.display === 'contents'; };
  const onScreen = e => { const b = e.getBoundingClientRect(); return b.bottom > 0 && b.right > 0 && b.top < innerHeight && b.left < innerWidth; };
  const kids = e => [...(e.shadowRoot ? e.shadowRoot.childNodes : e.tagName === 'SLOT' && e.assignedNodes().length ? e.assignedNodes() : e.childNodes)];
  const frame = e => { try { return e.tagName === 'IFRAME' && e.contentDocument && e.contentDocument.body; } catch { return null; } };

  function name(e, max) {
    const by = (e.getAttribute('aria-labelledby') || '').split(/\s+/).map(i => i && e.getRootNode().getElementById?.(i)?.textContent || '').join(' ').trim();
    const typed = ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.tagName);
    return squash(by || e.getAttribute('aria-label') || e.alt || (typed && e.labels?.[0]?.innerText) || (e.tagName === 'INPUT' && ['submit', 'button', 'reset'].includes(e.type) && e.value) ||
      e.placeholder || (!typed && (e.innerText || e.textContent)) || e.title || e.querySelector?.('img[alt],[aria-label],svg title')?.getAttribute?.('alt') || e.querySelector?.('[aria-label]')?.getAttribute('aria-label') || (typed && e.name) || '', max);
  }
  function ref(e) { let id = ids.get(e); if (!id) { id = 'ref_' + ++n; ids.set(e, id); refs.set(id, new WeakRef(e)); } return id; }
  function get(id) { const e = refs.get(id)?.deref(); return e && e.isConnected ? e : null; }
  function line(e) {
    const r = role(e), bits = [];
    if (e.type === 'password') bits.push('password');
    else if (['INPUT', 'TEXTAREA'].includes(e.tagName) && e.value && !['checkbox', 'radio', 'submit', 'button'].includes(e.type)) bits.push(`value "${squash(e.value, 80)}"`);
    else if (e.isContentEditable && e.getAttribute('aria-label') && e.innerText.trim()) bits.push(`value "${squash(e.innerText, 300)}"`);
    if (e.tagName === 'SELECT') bits.push(`chosen "${squash(e.selectedOptions[0]?.text, 60)}"`);
    if (e.checked || e.getAttribute('aria-checked') === 'true') bits.push('checked');
    if (e.disabled || e.getAttribute('aria-disabled') === 'true') bits.push('disabled');
    if (e.getAttribute('aria-expanded')) bits.push(e.getAttribute('aria-expanded') === 'true' ? 'open' : 'closed');
    if (e.getAttribute('aria-selected') === 'true') bits.push('selected');
    return `${r || 'element'} "${name(e).replace(/"/g, "'")}"${bits.length ? ' (' + bits.join(', ') + ')' : ''} [${ref(e)}]`;
  }
  function tree(filter, depth, from) {
    const root = from ? get(from) : document.body; if (!root) return null;
    const out = []; let size = 0, cut = false;
    const walk = (e, d, level) => {
      if (cut || d > 60) return;
      if (e.nodeType === 3) {
        const t = squash(e.data, 400);
        if (t && filter !== 'interactive') { out.push('  '.repeat(level) + t); size += t.length + level * 2; cut = size > 48000; }
        return;
      }
      if (e.nodeType !== 1 || ['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'svg'].includes(e.tagName) || !shown(e)) return;
      const act = acts(e), r = role(e), see = filter === 'all' || onScreen(e);
      let next = level;
      if (see && (act || (filter !== 'interactive' && r && !['listitem', 'row', 'cell'].includes(r)))) {
        const s = line(e); out.push('  '.repeat(level) + s); size += s.length + level * 2; cut = size > 48000; next++;
        if (act && !e.querySelector(ACTS) || r === 'heading') return;  // its name already holds the words
      } else if (!see && act) return;
      if (next - level && next > depth) return;
      const inside = frame(e); (inside ? [inside] : kids(e)).forEach(k => walk(k, d + 1, next));
    };
    walk(root, 0, 0);
    return (out.join('\n') || 'Nothing to show here.') + (cut ? '\n(Cut off at 48,000 characters. Read one part with its ref, or use a smaller depth.)' : '');
  }
  function find(query) {
    const words = query.toLowerCase().match(/[\p{L}\p{N}]+/gu) || [], best = [];
    const walk = root => root.querySelectorAll('*').forEach(e => {
      if (e.shadowRoot) walk(e.shadowRoot);
      const inside = frame(e); if (inside) walk(inside);
      if (!(acts(e) || ['heading', 'image'].includes(role(e))) || !shown(e)) return;
      const label = name(e).toLowerCase(), all = `${label} ${role(e)} ${e.type || ''} ${e.name || ''} ${e.id || ''}`.toLowerCase();
      const score = words.reduce((s, w) => s + (label.includes(w) ? 2 : all.includes(w) ? 1 : 0), 0) - Math.min(label.length, 100) / 200;
      if (score > 0.5) best.push([score, e]);
    });
    walk(document);
    return best.sort((a, b) => b[0] - a[0]).slice(0, 20).map(([, e]) => line(e)).join('\n') || 'Nothing on this page matches that.';
  }
  function text() {
    const main = document.querySelector('article,main,[role=main]'), t = (main && main.innerText.trim().length > 200 ? main : document.body).innerText.replace(/\n{3,}/g, '\n\n').trim();
    return t.length > 20000 ? t.slice(0, 20000) + '\n(Cut off at 20,000 characters. Scroll, or use read_page for the rest.)' : t || 'This page has no text.';
  }
  function deepest(x, y) {
    let doc = document, e = null, dx = 0, dy = 0;
    for (let i = 0; i < 8; i++) {
      let hit = doc.elementFromPoint(x - dx, y - dy);
      while (hit?.shadowRoot) { const inner = hit.shadowRoot.elementFromPoint(x - dx, y - dy); if (!inner || inner === hit) break; hit = inner; }
      if (!hit) break;
      e = hit; const inside = frame(e); if (!inside) break;
      const b = e.getBoundingClientRect(); dx += b.left; dy += b.top; doc = e.contentDocument;
    }
    return e;
  }
  const KIND = { button: 'ButtonControl', link: 'HyperlinkControl', textbox: 'EditControl', searchbox: 'EditControl', combobox: 'ComboBoxControl', checkbox: 'CheckBoxControl', radio: 'RadioButtonControl',
    menuitem: 'MenuItemControl', tab: 'TabItemControl', option: 'ListItemControl' };
  function about(e) {  // what the safety check needs to know about something about to be clicked or typed in
    if (!e || e === document.body || e === document.documentElement) return { name: '', kind: 'DocumentControl', password: false, near: '' };
    let a = e; while (a && !acts(a)) a = a.parentElement || a.getRootNode().host;
    if (!a) { const t = (e.innerText || '').trim(); return { name: '', kind: e.isContentEditable ? 'EditControl' : 'Unknown', password: false, near: t.length <= 80 ? squash(t) : '' }; }
    const form = a.form && ['submit', 'image'].includes(a.type) && !name(a) ? squash(a.form.getAttribute('aria-label') || a.form.action, 80) : '';
    return { name: name(a) || form, kind: a.isContentEditable ? 'EditControl' : KIND[role(a)] || 'ButtonControl', password: a.type === 'password' || e.type === 'password', near: name(a) };
  }
  function place(id) {
    const e = get(id); if (!e) return null;
    e.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' });
    let b = e.getClientRects()[0] || e.getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2, w = e.ownerDocument.defaultView;
    while (w !== self && w.frameElement) { const f = w.frameElement.getBoundingClientRect(); x += f.left; y += f.top; w = w.parent; }
    return [Math.round(x), Math.round(y)];
  }
  function put(id, value) {
    const e = get(id); if (!e) return null;
    const tell = () => ['input', 'change'].forEach(t => e.dispatchEvent(new Event(t, { bubbles: true })));
    if (['checkbox', 'radio'].includes(e.type)) { if (e.checked !== !!value) e.click(); return `It is now ${e.checked ? 'checked' : 'not checked'}.`; }
    if (e.tagName === 'SELECT') {
      const o = [...e.options].find(o => o.value === String(value) || o.text.trim().toLowerCase() === String(value).trim().toLowerCase());
      if (!o) return 'No such option. It has: ' + [...e.options].map(o => o.text.trim()).slice(0, 40).join(', ');
      e.value = o.value; tell(); return `Chose ${o.text.trim()}.`;
    }
    if (e.isContentEditable) { e.focus(); document.execCommand('selectAll'); document.execCommand('insertText', false, String(value)); return 'Filled in.'; }
    if (!('value' in e)) return null;
    e.focus(); Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e), 'value').set.call(e, String(value)); tell(); return 'Filled in.';
  }
  function focused() { let e = document.activeElement; while (e?.shadowRoot?.activeElement || frame(e || document.body)) e = e.shadowRoot?.activeElement || e.contentDocument.activeElement; return e; }
  self.pilot = { tree, find, text, place, put, at: (x, y) => about(deepest(x, y)), focused: () => about(focused()), of: id => about(get(id)) };
})();
