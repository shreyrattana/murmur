// Worked maths: each step reveals the next line of the solution, typeset with KaTeX.
import { drawScene } from './scenes.js';
export class MathView {
  constructor(stage, p) {
    this.p = p;
    this.root = document.createElement('div');
    this.root.className = 'mx';
    stage.appendChild(this.root);
    if (p.given && p.given.length) {
      const g = document.createElement('div');
      g.className = 'mx-given';
      for (const t of p.given) {
        const s = document.createElement('span');
        try { katex.render(t, s, { throwOnError: false }); } catch (e) { s.textContent = t; }
        g.appendChild(s);
      }
      this.root.appendChild(g);
    }
    this.lines = (p.lines || []).map((ln, k) => {
      const row = document.createElement('div');
      row.className = 'mx-line' + (k === p.lines.length - 1 ? ' final' : '');
      const tex = document.createElement('div');
      tex.className = 'tex';
      try { katex.render(ln.tex, tex, { throwOnError: false, displayMode: false }); } catch (e) { tex.textContent = ln.tex; }
      const note = document.createElement('div');
      note.className = 'note';
      note.textContent = ln.note || '';
      row.append(tex, note);
      this.root.appendChild(row);
      return row;
    });
    if (p.sim) {
      const s = document.createElement('div');
      s.className = 'mx-sim';
      s.innerHTML = 'Press <b>S</b> to watch it as a simulation';
      this.root.appendChild(s);
    }
    this.scene = null;
    if (p.scene) {
      const box = document.createElement('div');
      box.className = 'scene';
      stage.appendChild(box);
      this.scene = drawScene(box, p.scene);
      if (this.scene) this.root.classList.add('with-scene'); else box.remove();
    }
    if (!this.scene && p.fbd && p.fbd.forces && p.fbd.forces.length) this.drawFbd(stage, p.fbd);
    this.fit();
  }

  drawFbd(stage, fbd) {
    this.root.classList.add('with-fbd');
    const box = document.createElement('div');
    box.className = 'fbd';
    const cx = 160, cy = 160, L = 115;
    const palette = ['#5EE6A8', '#FF6B5A', '#A79BFF', '#6CC8FF', '#FFC857'];
    const arrow = (ang, len, color, label, dashed) => {
      const a = (ang * Math.PI) / 180, x = cx + Math.cos(a) * len, y = cy - Math.sin(a) * len;
      const hx = cx + Math.cos(a) * (len - 14), hy = cy - Math.sin(a) * (len - 14);
      const px = -Math.sin(a) * 8, py = -Math.cos(a) * 8;
      const lx = cx + Math.cos(a) * (len + 22), ly = cy - Math.sin(a) * (len + 22) + 6;
      return `<line x1="${cx}" y1="${cy}" x2="${hx}" y2="${hy}" stroke="${color}" stroke-width="4" ${dashed ? 'stroke-dasharray="8 6"' : ''}
                style="filter: drop-shadow(0 0 6px ${color})"/>
              <polygon points="${x},${y} ${hx + px},${hy + py} ${hx - px},${hy - py}" fill="${color}"/>
              <text x="${lx}" y="${ly}" fill="${color}" text-anchor="middle">${label}</text>`;
    };
    const esc = (t) => String(t).replace(/[<>&]/g, (c) => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;' }[c]));
    let svg = `<line x1="${cx - 140}" y1="${cy}" x2="${cx + 140}" y2="${cy}" stroke="rgba(255,255,255,.12)" stroke-dasharray="4 6"/>
               <line x1="${cx}" y1="${cy - 140}" x2="${cx}" y2="${cy + 140}" stroke="rgba(255,255,255,.12)" stroke-dasharray="4 6"/>`;
    fbd.forces.slice(0, 5).forEach((f, i) => { svg += arrow(Number(f.angle) || 0, L, palette[i % palette.length], esc(f.label || ''), false); });
    if (fbd.accel && fbd.accel.angle != null) svg += arrow(Number(fbd.accel.angle), L * 0.75, '#FFC857', esc(fbd.accel.label || 'a'), true);
    svg += `<circle cx="${cx}" cy="${cy}" r="11" fill="#F2F2F5" style="filter: drop-shadow(0 0 10px #fff)"/>`;
    box.innerHTML = `<h3>Forces on the object</h3><svg viewBox="-20 -20 360 360">${svg}</svg>`;
    stage.appendChild(box);
  }

  fit() {  // shrink the type if a long solution won't fit
    const n = this.lines.length;
    const size = n > 7 ? 26 : n > 5 ? 31 : 38;
    this.root.querySelectorAll('.tex').forEach((t) => (t.style.fontSize = size + 'px'));
  }

  step(i, st) {
    const upto = st.line != null ? st.line : i;
    if (this.scene) this.scene.highlight(st.show || []);
    this.root.style.opacity = upto < 0 ? 0.0 : 1;
    this.lines.forEach((row, k) => {
      row.classList.toggle('on', k <= upto);
      row.classList.toggle('now', k === upto);
    });
  }

  keys() { return this.p.sim ? '<b>S</b> simulate' : ''; }
  destroy() {}
}
