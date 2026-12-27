// Box-and-arrow diagram that builds itself step by step.
const NS = 'http://www.w3.org/2000/svg';

export class DiagramView {
  constructor(stage, p) {
    this.stage = stage; this.p = p;
    this.svg = document.createElementNS(NS, 'svg');
    this.svg.setAttribute('class', 'dg-svg');
    this.svg.innerHTML = `<defs>
      <marker id="ah" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
        <path d="M0,0 L10,5 L0,10 z" fill="rgba(255,255,255,.55)"/></marker>
      <marker id="ahh" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
        <path d="M0,0 L10,5 L0,10 z" fill="#5EE6A8"/></marker></defs>`;
    stage.appendChild(this.svg);
    this.cards = {};
    for (const n of p.nodes) {
      const c = document.createElement('div');
      c.className = 'dg-card';
      c.innerHTML = `<b></b><span></span>`;
      c.querySelector('b').textContent = n.label;
      c.querySelector('span').textContent = n.detail || '';
      if (!n.detail) c.querySelector('span').remove();
      stage.appendChild(c);
      this.cards[n.id] = c;
    }
    this.visible = new Set();
    this.drawn = new Set();
    this.place();
  }

  place() {
    const W = this.stage.clientWidth, H = this.stage.clientHeight;
    const cw = 250;
    for (const n of this.p.nodes) {
      const [px, py] = this.p.pos[n.id] || [0.5, 0.5];
      const x = Math.max(cw / 2 + 10, Math.min(W - cw / 2 - 10, px * W));
      const y = Math.max(60, Math.min(H - 60, py * H));
      Object.assign(this.cards[n.id].style, { left: x + 'px', top: y + 'px' });
      this.cards[n.id]._c = [x, y];
    }
    this.buildEdges();
  }

  rect(id) {
    const c = this.cards[id];
    const [x, y] = c._c;
    return { x, y, w: c.offsetWidth / 2 + 8, h: c.offsetHeight / 2 + 8 };
  }

  clip(r, dx, dy) {  // point on the rectangle edge in direction (dx, dy) from its centre
    const sx = dx ? r.w / Math.abs(dx) : Infinity, sy = dy ? r.h / Math.abs(dy) : Infinity;
    const s = Math.min(sx, sy);
    return [r.x + dx * s, r.y + dy * s];
  }

  buildEdges() {
    this.svg.querySelectorAll('g.e').forEach((g) => g.remove());
    this.edges = [];
    const W = this.stage.clientWidth, H = this.stage.clientHeight;
    const curved = this.p.layout === 'cycle';
    for (const e of this.p.edges) {
      const a = this.rect(e.from), b = this.rect(e.to);
      let path, mid;
      if (curved) {
        const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
        const ox = mx - W / 2, oy = my - H / 2, ol = Math.hypot(ox, oy) || 1;
        const len = Math.hypot(b.x - a.x, b.y - a.y);
        const cx = mx + (ox / ol) * len * 0.22, cy = my + (oy / ol) * len * 0.22;
        const p0 = this.clip(a, cx - a.x, cy - a.y), p1 = this.clip(b, cx - b.x, cy - b.y);
        path = `M${p0[0]},${p0[1]} Q${cx},${cy} ${p1[0]},${p1[1]}`;
        mid = [0.25 * p0[0] + 0.5 * cx + 0.25 * p1[0], 0.25 * p0[1] + 0.5 * cy + 0.25 * p1[1]];
      } else {
        const dx = b.x - a.x, dy = b.y - a.y;
        const p0 = this.clip(a, dx, dy), p1 = this.clip(b, -dx, -dy);
        path = `M${p0[0]},${p0[1]} L${p1[0]},${p1[1]}`;
        mid = [(p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2];
      }
      const g = document.createElementNS(NS, 'g');
      g.setAttribute('class', 'e');
      const pe = document.createElementNS(NS, 'path');
      pe.setAttribute('d', path);
      pe.setAttribute('class', 'dg-edge');
      pe.setAttribute('marker-end', 'url(#ah)');
      g.appendChild(pe);
      this.svg.appendChild(g);
      const L = pe.getTotalLength();
      pe.style.strokeDasharray = L;
      pe.style.strokeDashoffset = this.drawn.has(e) ? 0 : L;
      let lab = null;
      if (e.label) {
        lab = document.createElementNS(NS, 'g');
        const t = document.createElementNS(NS, 'text');
        t.setAttribute('class', 'dg-elabel'); t.setAttribute('x', mid[0]); t.setAttribute('y', mid[1] + 5);
        t.setAttribute('text-anchor', 'middle'); t.textContent = e.label;
        lab.appendChild(t); g.appendChild(lab);
        const bb = t.getBBox();
        const bg = document.createElementNS(NS, 'rect');
        bg.setAttribute('class', 'dg-lbg'); bg.setAttribute('rx', 6);
        bg.setAttribute('x', bb.x - 8); bg.setAttribute('y', bb.y - 4);
        bg.setAttribute('width', bb.width + 16); bg.setAttribute('height', bb.height + 8);
        lab.insertBefore(bg, t);
        lab.style.opacity = this.drawn.has(e) ? 1 : 0;
        lab.style.transition = 'opacity .4s .45s';
      }
      this.edges.push({ e, pe, lab, L });
    }
  }

  step(i, st) {
    const shown = new Set();
    this.p.steps.slice(0, i + 1).forEach((s) => (s.show || []).forEach((x) => shown.add(x)));
    for (const [id, c] of Object.entries(this.cards)) {
      c.classList.toggle('on', shown.has(id));
      c.classList.toggle('focus', st.focus === id);
      c.classList.toggle('dimmed', !!st.focus && st.focus !== id && shown.has(id));
    }
    for (const ed of this.edges) {
      const vis = shown.has(ed.e.from) && shown.has(ed.e.to);
      const hot = vis && st.focus && (ed.e.from === st.focus || ed.e.to === st.focus);
      ed.pe.style.transition = 'stroke-dashoffset .8s ease .25s, stroke .3s';
      ed.pe.style.strokeDashoffset = vis ? 0 : ed.L;
      ed.pe.classList.toggle('hot', !!hot);
      ed.pe.setAttribute('marker-end', hot ? 'url(#ahh)' : 'url(#ah)');
      if (ed.lab) ed.lab.style.opacity = vis ? 1 : 0;
      if (vis) this.drawn.add(ed.e); else this.drawn.delete(ed.e);
    }
  }

  resize() { this.place(); }
  destroy() {}
}
