// Draws a lesson the way a teacher would: real shapes, one step at a time, on a blank board or right over the screen.
// Positions are in the same units as PC Pilot's screenshots (1280 across), so Claude can point at what it saw.
const NS = 'http://www.w3.org/2000/svg';
const COLOURS = { white: '#F2F2F5', amber: '#FFC857', coral: '#FF6B5A', mint: '#5EE6A8', sky: '#6CC8FF', violet: '#A79BFF', grey: '#9A9AA6' };
const SIZES = { s: 15, m: 19, l: 26 };
const FNS = { sin: Math.sin, cos: Math.cos, tan: Math.tan, exp: Math.exp, ln: Math.log, log: Math.log10, sqrt: Math.sqrt, abs: Math.abs };

// A tiny formula reader for graphs, e.g. "2*sin(x)^2". Anything else is refused, so nothing sent here can run as code.
export function formula(src) {
  const t = String(src).replace(/\s+/g, '').match(/\d+\.?\d*|\.\d+|[a-z]+|[-+*/^()]/gi) || [];
  if (t.join('') !== String(src).replace(/\s+/g, '')) throw new Error('bad formula');
  let i = 0;
  const sum = () => { let a = term(); while (t[i] === '+' || t[i] === '-') { const o = t[i++], l = a, r = term(); a = o === '+' ? (x) => l(x) + r(x) : (x) => l(x) - r(x); } return a; };
  const term = () => { let a = sign(); while (t[i] === '*' || t[i] === '/' || (t[i] && /^[\d.a-z(]/i.test(t[i]))) { const o = /[*/]/.test(t[i]) ? t[i++] : '*', l = a, r = sign(); a = o === '*' ? (x) => l(x) * r(x) : (x) => l(x) / r(x); } return a; };
  const sign = () => { if (t[i] === '-') { i++; const r = sign(); return (x) => -r(x); } if (t[i] === '+') { i++; return sign(); } return power(); };
  const power = () => { const b = atom(); if (t[i] === '^') { i++; const e = sign(); return (x) => Math.pow(b(x), e(x)); } return b; };
  const atom = () => {
    const k = t[i++];
    if (k === '(') { const a = sum(); if (t[i++] !== ')') throw new Error('bad formula'); return a; }
    if (k === 'x' || k === 't') return (x) => x;
    if (k === 'pi') return () => Math.PI;
    if (k === 'e') return () => Math.E;
    if (Object.hasOwn(FNS, k) && t[i] === '(') { const a = atom(); return (x) => FNS[k](a(x)); }
    if (/^[\d.]/.test(k || '')) { const n = parseFloat(k); return () => n; }
    throw new Error('bad formula');
  };
  const f = sum();
  if (i !== t.length) throw new Error('bad formula');
  return f;
}

function smooth(p, closed) {  // a soft curve through every point
  const n = p.length, at = (i) => closed ? p[(i + n) % n] : p[Math.max(0, Math.min(n - 1, i))];
  let d = `M${p[0][0]},${p[0][1]}`;
  for (let i = 0; i < (closed ? n : n - 1); i++) {
    const [a, b, c, e] = [at(i - 1), at(i), at(i + 1), at(i + 2)];
    d += ` C${b[0] + (c[0] - a[0]) / 6},${b[1] + (c[1] - a[1]) / 6} ${c[0] - (e[0] - b[0]) / 6},${c[1] - (e[1] - b[1]) / 6} ${c[0]},${c[1]}`;
  }
  return d + (closed ? ' Z' : '');
}

const pairs = (a) => { const r = []; for (let i = 0; i + 1 < a.length; i += 2) r.push([a[i], a[i + 1]]); return r; };

export class SketchView {
  constructor(stage, p, { send }) {
    this.stage = stage; this.p = p; this.send = send;
    this.W = p.vw || 1280; this.H = p.vh || 720;
    this.svg = document.createElementNS(NS, 'svg');
    this.svg.setAttribute('viewBox', `0 0 ${this.W} ${this.H}`);
    this.svg.setAttribute('preserveAspectRatio', 'none');
    this.svg.setAttribute('class', 'sk-svg');
    this.labels = document.createElement('div');
    this.labels.className = 'sk-labels';
    stage.append(this.svg, this.labels);
    this.at = -1; this.items = new Map(); this.n = 0; this.surface = '';
    document.body.classList.add('sketch');
  }

  destroy() { document.body.classList.remove('sketch', 'over', 'capup'); }

  clear() { this.svg.replaceChildren(); this.labels.replaceChildren(); this.items.clear(); }

  step(i, st) {
    if (i !== this.at + 1) {  // jumped back or replayed: rebuild what was on the board by then
      this.clear(); this.surface = '';
      for (let k = 0; k < i; k++) this.play(this.p.steps[k], false);
    }
    this.at = i;
    this.play(st, true);
  }

  play(st, live) {
    const surface = st.surface === 'screen' ? 'screen' : 'board';
    if (surface !== this.surface || st.clear) this.clear();
    this.surface = surface;
    document.body.classList.toggle('over', surface === 'screen');
    for (const id of st.hide || []) this.drop(id);
    const shapes = st.shapes || [];
    const low = shapes.some((s) => Math.max(...(s.at || [0]).filter((_, k) => k % 2)) > this.H * 0.80);
    document.body.classList.toggle('capup', surface === 'screen' && low);
    const talk = 420 * String(st.say || '').split(/\s+/).length;
    const gap = Math.min(650, Math.max(160, (talk * 0.7) / Math.max(1, shapes.length)));
    shapes.forEach((s, k) => {
      try { this.draw(s, live ? k * gap : -1); } catch (e) { this.send('log:sketch skipped ' + s.kind + ': ' + e.message); }
    });
    this.untangle();
    const focus = new Set(st.focus || []);
    for (const [id, it] of this.items) it.els.forEach((el) => el.classList.toggle('faint', focus.size > 0 && !focus.has(id) && it.step !== this.at));
  }

  drop(id) { const it = this.items.get(id); if (it) { it.els.forEach((e) => e.remove()); this.items.delete(id); } }

  add(tag, attrs, it) {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    this.svg.appendChild(e); it.els.push(e);
    return e;
  }

  stroke(d, s, it, delay, width = 3) {
    const c = COLOURS[s.color] || COLOURS.white, long = s.dashed ? {} : { pathLength: 1 };
    if (s.fill) this.show(this.add('path', { d, fill: c, class: 'sk-fill' }, it), delay);
    const lines = [];
    if (this.surface === 'screen') lines.push(this.add('path', { d, class: 'sk-line sk-halo', 'stroke-width': width + 4, ...long }, it));
    lines.push(this.add('path', { d, class: 'sk-line', stroke: c, 'stroke-width': width, ...long }, it));
    for (const l of lines) {
      if (s.dashed) { l.setAttribute('stroke-dasharray', '9 8'); this.show(l, delay); } else if (delay >= 0) this.trace(l, delay);
    }
  }

  trace(l, delay) {
    l.style.strokeDasharray = '1 1'; l.style.strokeDashoffset = '1';
    l.animate([{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], { duration: 620, delay, easing: 'cubic-bezier(.45,.05,.3,1)', fill: 'forwards' });
  }

  show(e, delay) {
    if (delay < 0) return;
    const to = getComputedStyle(e).opacity;
    e.animate([{ opacity: 0 }, { opacity: to }], { duration: 320, delay, fill: 'backwards', easing: 'ease-out' });
  }

  label(x, y, s, it, delay, tex) {
    const e = document.createElement('div');
    e.className = 'sk-label' + (tex ? ' sk-tex' : '');
    e.style.left = (100 * x) / this.W + '%'; e.style.top = (100 * y) / this.H + '%';
    e.style.fontSize = `calc(${SIZES[s.size] || SIZES.m} * 100vw / ${this.W})`;
    e.style.color = COLOURS[s.color] || COLOURS.white;
    if (s.start) e.style.transform = 'translate(0, -50%)';
    if (tex) { try { katex.render(String(s.text), e, { throwOnError: false }); } catch (_) { e.textContent = s.text; } } else e.textContent = s.text;
    this.labels.appendChild(e); it.els.push(e); it.labels.push(e);
    this.show(e, delay);
  }

  draw(s, delay) {
    const id = s.id || '_' + this.n++;
    this.drop(id);
    const it = { els: [], labels: [], step: this.at }; this.items.set(id, it);
    const a = s.at.map(Number), late = delay < 0 ? -1 : delay + 380;
    const named = (x, y) => { if (s.text) this.label(x, y, s, it, late, /[\\^_{]/.test(s.text)); };
    switch (s.kind) {
      case 'line': this.stroke(`M${a[0]},${a[1]} L${a[2]},${a[3]}`, s, it, delay); named((a[0] + a[2]) / 2, (a[1] + a[3]) / 2 - 16); break;
      case 'arrow': {
        const [x1, y1, x2, y2] = a, L = Math.hypot(x2 - x1, y2 - y1) || 1, ux = (x2 - x1) / L, uy = (y2 - y1) / L, h = Math.min(15, L * 0.45), w = h * 0.48;
        this.stroke(`M${x1},${y1} L${x2 - ux * h * 0.7},${y2 - uy * h * 0.7}`, s, it, delay, 3.4);
        const pts = `${x2},${y2} ${x2 - ux * h - uy * w},${y2 - uy * h + ux * w} ${x2 - ux * h + uy * w},${y2 - uy * h - ux * w}`;
        this.show(this.add('polygon', { points: pts, fill: COLOURS[s.color] || COLOURS.white, class: this.surface === 'screen' ? 'sk-head over' : 'sk-head' }, it), late);
        named(x2 + ux * 24, y2 + uy * 20); break;
      }
      case 'curve': this.stroke(smooth(pairs(a), s.closed), s, it, delay); break;
      case 'path': this.stroke('M' + pairs(a).map((q) => q.join(',')).join(' L') + (s.closed ? ' Z' : ''), s, it, delay); break;
      case 'box': case 'marker': {
        const [x, y, w, h] = a;
        if (s.kind === 'marker') this.show(this.add('rect', { x, y, width: w, height: h, rx: 5, fill: COLOURS[s.color] || COLOURS.amber, class: 'sk-marker' }, it), delay);
        else { const r = Math.min(8, w / 2, h / 2); this.stroke(`M${x + r},${y} H${x + w - r} Q${x + w},${y} ${x + w},${y + r} V${y + h - r} Q${x + w},${y + h} ${x + w - r},${y + h} H${x + r} Q${x},${y + h} ${x},${y + h - r} V${y + r} Q${x},${y} ${x + r},${y} Z`, s, it, delay); }
        if (s.text) { if (s.kind === 'box' && this.surface !== 'screen') named(x + w / 2, y + h / 2); else named(x + w / 2, y > 40 ? y - 18 : y + h + 18); }
        break;
      }
      case 'circle': case 'ellipse': {
        const [cx, cy, rx] = a, ry = s.kind === 'circle' ? rx : a[3];
        this.stroke(`M${cx + rx},${cy} A${rx},${ry} 0 1 0 ${cx - rx},${cy} A${rx},${ry} 0 1 0 ${cx + rx},${cy} Z`, s, it, delay);
        named(cx, rx > 26 && ry > 18 ? cy : cy - ry - 16); break;
      }
      case 'dot': {
        const c = COLOURS[s.color] || COLOURS.amber;
        this.show(this.add('circle', { cx: a[0], cy: a[1], r: a[2] || 7, fill: c, class: this.surface === 'screen' ? 'sk-head over' : 'sk-head' }, it), delay); named(a[0], a[1] - (a[2] || 7) - 15); break;
      }
      case 'arc': {  // angles in degrees, counted anticlockwise from the right, like in maths
        const [cx, cy, r, d0, d1] = a, n = Math.max(6, Math.ceil(Math.abs(d1 - d0) / 6)), q = [];
        for (let k = 0; k <= n; k++) { const g = ((d0 + ((d1 - d0) * k) / n) * Math.PI) / 180; q.push([cx + r * Math.cos(g), cy - r * Math.sin(g)]); }
        this.stroke(smooth(q, false), s, it, delay);
        const g = (((d0 + d1) / 2) * Math.PI) / 180; named(cx + (r + 17) * Math.cos(g), cy - (r + 17) * Math.sin(g)); break;
      }
      case 'orbit': {  // a dot that keeps moving round an ellipse
        const [cx, cy, rx, ry] = a, e = this.add('circle', { r: 7, fill: COLOURS[s.color] || COLOURS.amber, class: 'sk-head' }, it);
        const m = document.createElementNS(NS, 'animateMotion');
        for (const [k, v] of Object.entries({ dur: `${Math.min(12, Math.max(1, a[4] || 4))}s`, repeatCount: 'indefinite', path: `M${cx + rx},${cy} A${rx},${ry} 0 1 0 ${cx - rx},${cy} A${rx},${ry} 0 1 0 ${cx + rx},${cy}` })) m.setAttribute(k, v);
        e.appendChild(m); this.show(e, delay); break;
      }
      case 'text': this.label(a[0], a[1], s, it, delay, false); break;
      case 'math': this.label(a[0], a[1], s, it, delay, true); break;
      case 'plot': this.plot(s, a, it, delay); break;
      default: throw new Error('unknown shape');
    }
  }

  plot(s, [x, y, w, h], it, delay) {
    const [x0, x1, y0, y1] = s.range, px = (v) => x + ((v - x0) / (x1 - x0)) * w, py = (v) => y + h - ((v - y0) / (y1 - y0)) * h;
    const ax = Math.min(x1, Math.max(x0, 0)), ay = Math.min(y1, Math.max(y0, 0)), grey = { color: 'grey' };
    this.stroke(`M${x},${py(ay)} H${x + w}`, grey, it, delay, 2); this.stroke(`M${px(ax)},${y + h} V${y}`, grey, it, delay, 2);
    const [xn, yn] = String(s.text || 'x|y').split('|');
    this.label(x + w + 10, py(ay), { text: xn, size: 's', color: 'grey', start: true }, it, delay, true);
    this.label(px(ax), y - 14, { text: yn || '', size: 's', color: 'grey' }, it, delay, true);
    const step = (r) => { const m = 10 ** Math.floor(Math.log10(r / 4)); return [1, 2, 5, 10].map((k) => k * m).find((k) => r / k <= 6); };
    const mark = (v) => String(+v.toPrecision(3));
    for (let v = Math.ceil(x0 / step(x1 - x0)) * step(x1 - x0); v <= x1 + 1e-9; v += step(x1 - x0)) if (Math.abs(v) > 1e-9) this.label(px(v), py(ay) + 13, { text: mark(v), size: 's', color: 'grey' }, it, delay, false);
    for (let v = Math.ceil(y0 / step(y1 - y0)) * step(y1 - y0); v <= y1 + 1e-9; v += step(y1 - y0)) if (Math.abs(v) > 1e-9) this.label(px(ax) - 16, py(v), { text: mark(v), size: 's', color: 'grey' }, it, delay, false);
    (s.fn || []).slice(0, 4).forEach((src, k) => {
      const f = formula(src); let d = '', pen = false;
      for (let i = 0; i <= 240; i++) {
        const v = x0 + ((x1 - x0) * i) / 240, r = f(v);
        if (!isFinite(r) || r < y0 - (y1 - y0) * 0.02 || r > y1 + (y1 - y0) * 0.02) { pen = false; continue; }
        d += `${pen ? 'L' : 'M'}${px(v).toFixed(1)},${py(r).toFixed(1)} `; pen = true;
      }
      if (d) this.stroke(d, { color: k ? ['mint', 'coral', 'violet'][k - 1] : s.color || 'amber' }, it, delay < 0 ? -1 : delay + 350 + k * 400, 3.2);
    });
  }

  untangle() {  // nudge words that landed on top of each other
    const all = [...this.labels.children];
    for (let round = 0; round < 6; round++) {
      let moved = false;
      for (let i = 0; i < all.length; i++) for (let j = 0; j < i; j++) {
        const a = all[i].getBoundingClientRect(), b = all[j].getBoundingClientRect();
        const ox = Math.min(a.right, b.right) - Math.max(a.left, b.left), oy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
        if (ox <= 1 || oy <= 1) continue;
        const e = all[i], up = a.top + a.height / 2 < b.top + b.height / 2, left = a.left + a.width / 2 < b.left + b.width / 2;
        e._dx = (e._dx || 0) + (oy <= ox ? 0 : (left ? -1 : 1) * (ox + 3)); e._dy = (e._dy || 0) + (oy <= ox ? (up ? -1 : 1) * (oy + 3) : 0);
        e.style.marginLeft = e._dx + 'px'; e.style.marginTop = e._dy + 'px'; moved = true;
      }
      if (!moved) break;
    }
  }

  keys() { return this.p.talk ? `<b>${this.p.talk}</b> ask about it` : ''; }
}
