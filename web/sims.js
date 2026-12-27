// Ten physics simulations driven by real equations. Each has sliders, live readouts and force arrows.
const C = { v: '#6CC8FF', f: '#FF6B5A', g: '#A79BFF', n: '#5EE6A8', fr: '#FFC857', a: '#FFC857', ink: '#F2F2F5',
  dim: 'rgba(255,255,255,.22)', faint: 'rgba(255,255,255,.08)' };
const deg = Math.PI / 180;
const fmt = (x, d = 2) => (Math.abs(x) >= 1000 ? x.toFixed(0) : x.toFixed(d));

function arrow(ctx, x, y, dx, dy, color, label, dashed) {
  const len = Math.hypot(dx, dy);
  if (len < 2) return;
  ctx.save();
  ctx.strokeStyle = color; ctx.fillStyle = color; ctx.lineWidth = 3.2; ctx.lineCap = 'round';
  ctx.shadowColor = color; ctx.shadowBlur = 10;
  if (dashed) ctx.setLineDash([7, 6]);
  const ux = dx / len, uy = dy / len, hx = x + dx - ux * 11, hy = y + dy - uy * 11;
  ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(hx, hy); ctx.stroke();
  ctx.setLineDash([]);
  ctx.beginPath(); ctx.moveTo(x + dx, y + dy);
  ctx.lineTo(hx - uy * 7, hy + ux * 7); ctx.lineTo(hx + uy * 7, hy - ux * 7); ctx.closePath(); ctx.fill();
  if (label) {
    ctx.shadowBlur = 0; ctx.font = '600 15px "Segoe UI Variable Text", "Segoe UI"';
    ctx.fillText(label, x + dx + ux * 10 + (ux >= 0 ? 4 : -ctx.measureText(label).width - 4), y + dy + uy * 10 + 5);
  }
  ctx.restore();
}
function ball(ctx, x, y, r, color = '#F2F2F5') {
  ctx.save(); ctx.shadowColor = color; ctx.shadowBlur = 22; ctx.fillStyle = color;
  ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill(); ctx.restore();
}
function text(ctx, s, x, y, color = C.ink, size = 15, align = 'left') {
  ctx.save(); ctx.fillStyle = color; ctx.font = `600 ${size}px "Segoe UI Variable Text", "Segoe UI"`;
  ctx.textAlign = align; ctx.fillText(s, x, y); ctx.restore();
}
function line(ctx, x1, y1, x2, y2, color = C.dim, w = 2, dash) {
  ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = w; if (dash) ctx.setLineDash(dash);
  ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke(); ctx.restore();
}
function graph(ctx, pts, x, y, w, h, color, label, ymax) {
  ctx.save(); ctx.strokeStyle = C.faint; ctx.lineWidth = 1; ctx.strokeRect(x, y, w, h);
  line(ctx, x, y + h / 2, x + w, y + h / 2, C.faint, 1);
  text(ctx, label, x + 8, y + 18, '#9A9AA6', 13);
  if (pts.length > 1) {
    const t0 = pts[0][0], t1 = Math.max(pts[pts.length - 1][0], t0 + 1e-6);
    ctx.strokeStyle = color; ctx.lineWidth = 2.4; ctx.shadowColor = color; ctx.shadowBlur = 8; ctx.beginPath();
    pts.forEach(([t, v], k) => {
      const px = x + ((t - t0) / (t1 - t0)) * w, py = y + h / 2 - (v / (ymax || 1)) * (h / 2 - 6);
      k ? ctx.lineTo(px, py) : ctx.moveTo(px, py);
    });
    ctx.stroke();
  }
  ctx.restore();
}

export const SIMS = {
  circular: {
    title: 'Circular motion', formula: 'F = \\dfrac{mv^2}{r}',
    params: [['m', 'Mass', 0.1, 5, 0.1, 1, 'kg'], ['r', 'Radius', 0.5, 3, 0.1, 1.5, 'm'], ['v', 'Speed', 1, 10, 0.1, 4, 'm/s']],
    overlays: ['velocity', 'force', 'angle'], keys: '<b>C</b> cut the string',
    init: (p) => ({ th: 0, cut: false, x: 0, y: 0, vx: 0, vy: 0, t: 0 }),
    update(s, p, dt) {
      s.t += dt;
      if (!s.cut) { s.th += (p.v / p.r) * dt; }
      else { s.x += s.vx * dt; s.y += s.vy * dt; if (Math.hypot(s.x, s.y) > p.r * 4) Object.assign(s, this.init(p)); }
    },
    action(s, p, k) {
      if (k === 'c' && !s.cut) {
        s.cut = true; s.x = p.r * Math.cos(s.th); s.y = p.r * Math.sin(s.th);
        s.vx = -p.v * Math.sin(s.th); s.vy = p.v * Math.cos(s.th);
      }
    },
    read: (s, p) => [['Angular speed ω = v/r', fmt(p.v / p.r) + ' rad/s'], ['Centripetal force', fmt(p.m * p.v * p.v / p.r) + ' N'], ['Acceleration', fmt(p.v * p.v / p.r) + ' m/s²'],
      ['Time per lap', fmt(2 * Math.PI * p.r / p.v) + ' s'], ['String', s.cut ? 'cut!' : 'attached']],
    draw(ctx, s, p, W, H, show) {
      const cx = W / 2, cy = H / 2, k = Math.min(W, H) * 0.46 / 3;
      const R = p.r * k;
      ctx.save(); ctx.strokeStyle = C.dim; ctx.setLineDash([6, 8]); ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
      ball(ctx, cx, cy, 5, '#9A9AA6');
      if (show.has('angle') && !s.cut) {
        const sweep = ((s.th % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI);
        line(ctx, cx, cy, cx + R, cy, 'rgba(255,200,87,.55)', 1.5, [5, 5]);
        ctx.save(); ctx.fillStyle = 'rgba(255,200,87,.13)'; ctx.strokeStyle = '#FFC857'; ctx.lineWidth = 2.5;
        ctx.beginPath(); ctx.moveTo(cx, cy); ctx.arc(cx, cy, R * 0.32, 0, sweep); ctx.closePath(); ctx.fill();
        ctx.beginPath(); ctx.arc(cx, cy, R * 0.32, 0, sweep); ctx.stroke(); ctx.restore();
        text(ctx, `θ = ${sweep.toFixed(2)} rad`, cx + R * 0.36 * Math.cos(sweep / 2) + 6, cy + R * 0.36 * Math.sin(sweep / 2) + 5, '#FFC857', 15);
        text(ctx, `ω = θ / t = ${(p.v / p.r).toFixed(2)} rad/s`, cx, cy + R + 44, '#FFC857', 17, 'center');
      }
      let bx, by;
      if (!s.cut) { bx = cx + R * Math.cos(s.th); by = cy + R * Math.sin(s.th); line(ctx, cx, cy, bx, by, 'rgba(255,255,255,.5)', 2); }
      else { bx = cx + s.x * k; by = cy + s.y * k; }
      const vs = 14 * Math.sqrt(p.v);
      if (show.has('velocity')) {
        const dir = s.cut ? [s.vx / p.v, s.vy / p.v] : [-Math.sin(s.th), Math.cos(s.th)];
        arrow(ctx, bx, by, dir[0] * vs * 3, dir[1] * vs * 3, C.v, 'v');
      }
      if (show.has('force') && !s.cut) {
        const F = Math.min(240, 40 * Math.sqrt(p.m * p.v * p.v / p.r));
        arrow(ctx, bx, by, -Math.cos(s.th) * F, -Math.sin(s.th) * F, C.f, 'F');
      }
      ball(ctx, bx, by, 9 + 4 * Math.sqrt(p.m));
      if (s.cut) text(ctx, 'No force toward the centre, so it flies off in a straight line', W / 2, H - 20, '#9A9AA6', 15, 'center');
    },
  },

  projectile: {
    title: 'Projectile motion', formula: 'R = \\dfrac{v^2 \\sin 2\\theta}{g}',
    params: [['v', 'Launch speed', 5, 40, 0.5, 20, 'm/s'], ['a', 'Angle', 10, 80, 1, 45, '°'], ['g', 'Gravity', 1.6, 20, 0.1, 9.81, 'm/s²']],
    overlays: ['velocity', 'components', 'gravity', 'trail'], keys: '<b>G</b> launch again',
    init: () => ({ t: 0, trail: [], hold: 0 }),
    update(s, p, dt) {
      const T = 2 * p.v * Math.sin(p.a * deg) / p.g;
      if (s.t >= T) { s.hold += dt; if (s.hold > 1.4) Object.assign(s, this.init()); return; }
      s.t = Math.min(T, s.t + dt);
      if (!s.trail.length || s.t - s.trail[s.trail.length - 1][0] > 0.03) s.trail.push([s.t]);
    },
    action(s, p, k) { if (k === 'g') Object.assign(s, this.init()); },
    read(s, p) {
      const th = p.a * deg, vx = p.v * Math.cos(th), vy = p.v * Math.sin(th) - p.g * s.t;
      return [['Range', fmt(p.v * p.v * Math.sin(2 * th) / p.g) + ' m'], ['Max height', fmt((p.v * Math.sin(th)) ** 2 / (2 * p.g)) + ' m'],
        ['Flight time', fmt(2 * p.v * Math.sin(th) / p.g) + ' s'], ['Horizontal speed', fmt(vx) + ' m/s'], ['Vertical speed', fmt(vy) + ' m/s']];
    },
    draw(ctx, s, p, W, H, show) {
      const th = p.a * deg, R = p.v * p.v / p.g, Hm = (p.v * p.v) / (2 * p.g);
      const k = Math.min((W - 120) / Math.max(R, 1), (H - 120) / Math.max(Hm, 1));
      const ox = 60, oy = H - 50;
      line(ctx, 20, oy, W - 20, oy, C.dim, 2);
      const pos = (t) => [ox + p.v * Math.cos(th) * t * k, oy - (p.v * Math.sin(th) * t - 0.5 * p.g * t * t) * k];
      if (show.has('trail')) s.trail.forEach(([t]) => { const [x, y] = pos(t); ball(ctx, x, y, 2.2, 'rgba(108,200,255,.6)'); });
      const [x, y] = pos(s.t);
      const vx = p.v * Math.cos(th), vy = p.v * Math.sin(th) - p.g * s.t, sc = 4;
      if (show.has('components')) { arrow(ctx, x, y, vx * sc, 0, C.v, 'vx', true); arrow(ctx, x, y, 0, -vy * sc, C.v, 'vy', true); }
      if (show.has('velocity')) arrow(ctx, x, y, vx * sc, -vy * sc, C.v, 'v');
      if (show.has('gravity')) arrow(ctx, x, y, 0, 50, C.g, 'mg');
      ball(ctx, x, y, 10);
    },
  },

  pendulum: {
    title: 'Pendulum', formula: 'T = 2\\pi\\sqrt{\\dfrac{L}{g}}',
    params: [['L', 'Length', 0.3, 3, 0.05, 1.5, 'm'], ['A', 'Release angle', 5, 80, 1, 30, '°'], ['g', 'Gravity', 1.6, 20, 0.1, 9.81, 'm/s²']],
    overlays: ['velocity', 'gravity', 'tension', 'energy'],
    init: (p) => ({ th: p.A * deg, w: 0, A: p.A, L: p.L }),
    update(s, p, dt) {
      if (s.A !== p.A || s.L !== p.L) Object.assign(s, this.init(p));
      const f = (th) => -(p.g / p.L) * Math.sin(th);
      // RK4 for the swing
      const k1t = s.w, k1w = f(s.th), k2t = s.w + k1w * dt / 2, k2w = f(s.th + k1t * dt / 2),
        k3t = s.w + k2w * dt / 2, k3w = f(s.th + k2t * dt / 2), k4t = s.w + k3w * dt, k4w = f(s.th + k3t * dt);
      s.th += dt / 6 * (k1t + 2 * k2t + 2 * k3t + k4t); s.w += dt / 6 * (k1w + 2 * k2w + 2 * k3w + k4w);
    },
    read(s, p) {
      const h = p.L * (1 - Math.cos(s.th)), v = Math.abs(s.w) * p.L;
      return [['Period', fmt(2 * Math.PI * Math.sqrt(p.L / p.g)) + ' s'], ['Speed', fmt(v) + ' m/s'], ['Height', fmt(h) + ' m'],
        ['Angle', fmt(s.th / deg, 1) + '°']];
    },
    draw(ctx, s, p, W, H, show) {
      const k = (H - 140) / 3, px = W / 2, py = 40, L = p.L * k;
      line(ctx, px - 80, py, px + 80, py, C.dim, 3);
      const bx = px + L * Math.sin(s.th), by = py + L * Math.cos(s.th);
      line(ctx, px, py, bx, by, 'rgba(255,255,255,.55)', 2);
      const tang = [Math.cos(s.th), -Math.sin(s.th)];
      if (show.has('velocity')) arrow(ctx, bx, by, tang[0] * s.w * L * 0.45, tang[1] * s.w * L * 0.45, C.v, 'v');
      if (show.has('gravity')) arrow(ctx, bx, by, 0, 70, C.g, 'mg');
      if (show.has('tension')) { const T = 60 * (Math.cos(s.th) + (s.w * s.w * p.L) / p.g); arrow(ctx, bx, by, (px - bx) / L * T, (py - by) / L * T, C.f, 'T'); }
      ball(ctx, bx, by, 15);
      if (show.has('energy')) {
        const htot = p.L * (1 - Math.cos(p.A * deg)) || 1e-6, pe = p.L * (1 - Math.cos(s.th)) / htot;
        const bxw = 26, bh = 160, x0 = 40, y0 = H - 30;
        [['KE', 1 - pe, C.v], ['PE', pe, C.g]].forEach(([n, f, c], i) => {
          ctx.fillStyle = C.faint; ctx.fillRect(x0 + i * 50, y0 - bh, bxw, bh);
          ctx.fillStyle = c; ctx.fillRect(x0 + i * 50, y0 - bh * Math.max(0, Math.min(1, f)), bxw, bh * Math.max(0, Math.min(1, f)));
          text(ctx, n, x0 + i * 50 + bxw / 2, y0 + 20, '#C9C9D3', 13, 'center');
        });
      }
    },
  },

  spring: {
    title: 'Mass on a spring', formula: 'T = 2\\pi\\sqrt{\\dfrac{m}{k}}',
    params: [['m', 'Mass', 0.2, 5, 0.1, 1, 'kg'], ['k', 'Spring stiffness', 5, 100, 1, 20, 'N/m'], ['A', 'Stretch', 0.1, 0.5, 0.01, 0.3, 'm']],
    overlays: ['force', 'velocity', 'graph'],
    init: () => ({ t: 0, pts: [] }),
    update(s, p, dt) {
      s.t += dt; const w = Math.sqrt(p.k / p.m); s.x = p.A * Math.cos(w * s.t); s.v = -p.A * w * Math.sin(w * s.t);
      s.pts.push([s.t, s.x]); while (s.pts.length && s.t - s.pts[0][0] > 6) s.pts.shift();
    },
    read: (s, p) => [['Period', fmt(2 * Math.PI * Math.sqrt(p.m / p.k)) + ' s'], ['Position', fmt(s.x || 0) + ' m'],
      ['Speed', fmt(Math.abs(s.v || 0)) + ' m/s'], ['Spring force', fmt(-p.k * (s.x || 0)) + ' N']],
    draw(ctx, s, p, W, H, show) {
      const k = (W - 200) / 1.6, wallX = 60, y = H * 0.33, rest = wallX + 0.8 * k, bx = rest + (s.x || 0) * k;
      line(ctx, wallX, y - 60, wallX, y + 60, C.dim, 4); line(ctx, wallX, y + 34, W - 40, y + 34, C.dim, 2);
      line(ctx, rest, y - 70, rest, y + 50, C.faint, 1, [4, 6]); text(ctx, 'rest', rest, y - 76, '#9A9AA6', 12, 'center');
      ctx.save(); ctx.strokeStyle = '#C9C9D3'; ctx.lineWidth = 2.4; ctx.beginPath(); ctx.moveTo(wallX, y);
      const coils = 14, len = bx - 30 - wallX;
      for (let i = 1; i <= coils; i++) ctx.lineTo(wallX + (len * i) / (coils + 1), y + (i % 2 ? -16 : 16));
      ctx.lineTo(bx - 30, y); ctx.stroke(); ctx.restore();
      ctx.save(); ctx.fillStyle = '#E8E8EE'; ctx.shadowColor = '#fff'; ctx.shadowBlur = 16;
      ctx.fillRect(bx - 30, y - 30, 60 + 10 * Math.sqrt(p.m), 60); ctx.restore();
      if (show.has('force')) arrow(ctx, bx + 5, y - 48, -p.k * (s.x || 0) * 9, 0, C.f, 'F');
      if (show.has('velocity')) arrow(ctx, bx + 5, y + 58, (s.v || 0) * 70, 0, C.v, 'v');
      if (show.has('graph')) graph(ctx, s.pts, 40, H * 0.58, W - 80, H * 0.38, C.n, 'position over time', p.A);
    },
  },

  incline: {
    title: 'Block on a slope', formula: 'a = g(\\sin\\theta - \\mu\\cos\\theta)',
    params: [['a', 'Slope angle', 5, 60, 1, 30, '°'], ['m', 'Mass', 1, 10, 0.5, 2, 'kg'], ['mu', 'Friction (μ)', 0, 1, 0.01, 0.3, '']],
    overlays: ['gravity', 'normal', 'friction', 'components'],
    init: () => ({ d: 0, v: 0, hold: 0 }),
    acc: (p) => 9.81 * (Math.sin(p.a * deg) - p.mu * Math.cos(p.a * deg)),
    update(s, p, dt) {
      const a = this.acc(p);
      if (a <= 0) { s.v = 0; return; }
      s.v += a * dt; s.d += s.v * dt;
      if (s.d > 4) { s.hold += dt; s.d = 4; if (s.hold > 1) Object.assign(s, this.init()); }
    },
    read(s, p) {
      const g = 9.81, th = p.a * deg, a = this.acc(p), slides = a > 0;
      return [['Down-slope pull', fmt(p.m * g * Math.sin(th)) + ' N'], ['Normal force', fmt(p.m * g * Math.cos(th)) + ' N'],
        ['Friction', fmt(slides ? p.mu * p.m * g * Math.cos(th) : p.m * g * Math.sin(th)) + ' N'],
        ['Acceleration', fmt(Math.max(0, a)) + ' m/s²'], ['Moving?', slides ? 'yes, slides' : 'no, friction holds it']];
    },
    draw(ctx, s, p, W, H, show) {
      const th = p.a * deg, len = Math.min(W - 120, (H - 80) / Math.sin(th) * 0.95), x0 = 60, y0 = H - 40;
      const x1 = x0 + len * Math.cos(th), y1 = y0 - len * Math.sin(th);
      ctx.save(); ctx.fillStyle = 'rgba(255,255,255,.06)'; ctx.strokeStyle = C.dim; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y0); ctx.lineTo(x1, y1); ctx.closePath(); ctx.fill(); ctx.stroke(); ctx.restore();
      const f = 1 - (s.d / 4) * 0.8 - 0.1, bxp = x0 + (x1 - x0) * f, byp = y0 + (y1 - y0) * f;
      const ux = -Math.cos(th), uy = Math.sin(th), nx = -Math.sin(th), ny = -Math.cos(th), size = 44;
      const cx = bxp + nx * size / 2, cy = byp + ny * size / 2;
      ctx.save(); ctx.translate(cx, cy); ctx.rotate(-th); ctx.fillStyle = '#E8E8EE'; ctx.shadowColor = '#fff'; ctx.shadowBlur = 14;
      ctx.fillRect(-size / 2, -size / 2, size, size); ctx.restore();
      const g = 9.81, sc = 4.2, W_ = p.m * g * sc * 0.6;
      if (show.has('gravity')) arrow(ctx, cx, cy, 0, W_, C.g, 'mg');
      if (show.has('components')) { arrow(ctx, cx, cy, ux * W_ * Math.sin(th), uy * W_ * Math.sin(th), C.g, 'mg sinθ', true);
        arrow(ctx, cx, cy, -nx * W_ * Math.cos(th), -ny * W_ * Math.cos(th), C.g, 'mg cosθ', true); }
      if (show.has('normal')) arrow(ctx, cx, cy, nx * W_ * Math.cos(th), ny * W_ * Math.cos(th), C.n, 'N');
      if (show.has('friction')) { const a = this.acc(p), fr = a > 0 ? p.mu * Math.cos(th) : Math.sin(th);
        arrow(ctx, cx, cy, -ux * W_ * fr, -uy * W_ * fr, C.fr, 'friction'); }
      text(ctx, `${p.a}°`, x0 + 70, y0 - 10, '#9A9AA6', 14);
    },
  },

  collision: {
    title: 'Collisions and momentum', formula: 'm_1u_1 + m_2u_2 = m_1v_1 + m_2v_2',
    params: [['m1', 'Mass 1', 0.5, 5, 0.1, 2, 'kg'], ['m2', 'Mass 2', 0.5, 5, 0.1, 1, 'kg'], ['u1', 'Speed 1', 0, 8, 0.1, 4, 'm/s'],
      ['u2', 'Speed 2', -8, 0, 0.1, -2, 'm/s'], ['e', 'Bounciness', 0, 1, 0.05, 1, '']],
    overlays: ['velocity', 'momentum'],
    init: (p) => ({ x1: -3, x2: 3, v1: p.u1, v2: p.u2, hit: false, hold: 0 }),
    update(s, p, dt) {
      const r1 = 0.25 + 0.12 * Math.sqrt(p.m1), r2 = 0.25 + 0.12 * Math.sqrt(p.m2);
      s.x1 += s.v1 * dt; s.x2 += s.v2 * dt;
      if (!s.hit && s.x2 - s.x1 <= r1 + r2) {
        const P = p.m1 * s.v1 + p.m2 * s.v2, rel = s.v1 - s.v2;
        s.v1 = (P - p.m2 * p.e * rel) / (p.m1 + p.m2); s.v2 = (P + p.m1 * p.e * rel) / (p.m1 + p.m2); s.hit = true;
      }
      if (Math.abs(s.x1) > 6 || Math.abs(s.x2) > 6 || (s.hit && Math.abs(s.v1) + Math.abs(s.v2) < 0.05)) {
        s.hold += dt; if (s.hold > 1) Object.assign(s, this.init(p));
      }
    },
    read(s, p) {
      const pb = p.m1 * p.u1 + p.m2 * p.u2, kb = 0.5 * p.m1 * p.u1 ** 2 + 0.5 * p.m2 * p.u2 ** 2;
      const pa = p.m1 * s.v1 + p.m2 * s.v2, ka = 0.5 * p.m1 * s.v1 ** 2 + 0.5 * p.m2 * s.v2 ** 2;
      return [['Momentum before', fmt(pb) + ' kg·m/s'], ['Momentum now', fmt(pa) + ' kg·m/s'], ['Energy before', fmt(kb) + ' J'], ['Energy now', fmt(ka) + ' J']];
    },
    draw(ctx, s, p, W, H, show) {
      const k = (W - 80) / 12, cy = H * 0.42, X = (x) => W / 2 + x * k;
      line(ctx, 20, cy + 60, W - 20, cy + 60, C.dim, 2);
      const r1 = (0.25 + 0.12 * Math.sqrt(p.m1)) * k, r2 = (0.25 + 0.12 * Math.sqrt(p.m2)) * k;
      ball(ctx, X(s.x1), cy + 60 - r1, r1, C.v); ball(ctx, X(s.x2), cy + 60 - r2, r2, C.f);
      text(ctx, `${p.m1} kg`, X(s.x1), cy + 60 - r1 + 5, '#0B0C10', 14, 'center'); text(ctx, `${p.m2} kg`, X(s.x2), cy + 60 - r2 + 5, '#0B0C10', 14, 'center');
      if (show.has('velocity')) { arrow(ctx, X(s.x1), cy - r1 * 2 + 30, s.v1 * 22, 0, C.v, 'v₁'); arrow(ctx, X(s.x2), cy - r2 * 2 + 30, s.v2 * 22, 0, C.f, 'v₂'); }
      if (show.has('momentum')) {
        const y = H - 40, sc = 18;
        text(ctx, 'momentum', 40, y - 30, '#9A9AA6', 13);
        [[p.m1 * s.v1, C.v], [p.m2 * s.v2, C.f]].reduce((x, [m, c]) => {
          ctx.fillStyle = c; ctx.fillRect(Math.min(x, x + m * sc), y - 16, Math.abs(m * sc), 16); return x + m * sc; }, W / 2);
        line(ctx, W / 2, y - 24, W / 2, y + 6, C.ink, 1);
      }
    },
  },

  orbit: {
    title: 'Orbits and gravity', formula: 'F = \\dfrac{GMm}{r^2}',
    params: [['f', 'Launch speed (× circular)', 0.5, 1.5, 0.01, 1, ''], ['M', 'Star mass', 0.5, 2, 0.05, 1, '× Sun']],
    overlays: ['velocity', 'gravity', 'trail'], keys: '<b>G</b> relaunch',
    init: (p) => ({ x: 1, y: 0, vx: 0, vy: p.f * Math.sqrt(p.M), trail: [], f: p.f, M: p.M }),
    update(s, p, dt) {
      if (s.f !== p.f || s.M !== p.M) Object.assign(s, this.init(p));
      for (let i = 0; i < 8; i++) {
        const h = dt * 0.9 / 8, r = Math.hypot(s.x, s.y), a = p.M / (r * r * r);
        s.vx -= a * s.x * h; s.vy -= a * s.y * h; s.x += s.vx * h; s.y += s.vy * h;
      }
      s.trail.push([s.x, s.y]); if (s.trail.length > 900) s.trail.shift();
      if (Math.hypot(s.x, s.y) > 8 || Math.hypot(s.x, s.y) < 0.08) Object.assign(s, this.init(p));
    },
    action(s, p, k) { if (k === 'g') Object.assign(s, this.init(p)); },
    read(s, p) {
      const r = Math.hypot(s.x, s.y), v = Math.hypot(s.vx, s.vy), E = v * v / 2 - p.M / r;
      const kind = p.f >= Math.SQRT2 - 0.005 ? 'escapes' : Math.abs(p.f - 1) < 0.02 ? 'circle' : 'ellipse';
      return [['Distance', fmt(r) + ' AU'], ['Speed', fmt(v * 29.8, 1) + ' km/s'], ['Orbit shape', kind], ['Energy', E < 0 ? 'bound' : 'unbound']];
    },
    draw(ctx, s, p, W, H, show) {
      const k = Math.min(W, H) / 5.2, cx = W / 2, cy = H / 2;
      ball(ctx, cx, cy, 16 + 6 * p.M, '#FFC857');
      if (show.has('trail')) { ctx.save(); ctx.strokeStyle = 'rgba(108,200,255,.45)'; ctx.lineWidth = 1.6; ctx.beginPath();
        s.trail.forEach(([x, y], i) => (i ? ctx.lineTo(cx + x * k, cy - y * k) : ctx.moveTo(cx + x * k, cy - y * k))); ctx.stroke(); ctx.restore(); }
      const px = cx + s.x * k, py = cy - s.y * k, r = Math.hypot(s.x, s.y);
      if (show.has('velocity')) arrow(ctx, px, py, s.vx * 70, -s.vy * 70, C.v, 'v');
      if (show.has('gravity')) { const g = Math.min(140, 60 * p.M / (r * r)); arrow(ctx, px, py, -s.x / r * g, s.y / r * g, C.f, 'F'); }
      ball(ctx, px, py, 9, '#6CC8FF');
    },
  },

  freefall: {
    title: 'Falling objects', formula: 'h = \\tfrac{1}{2}gt^2',
    params: [['h', 'Height', 2, 100, 1, 20, 'm'], ['m', 'Mass', 0.1, 10, 0.1, 1, 'kg'], ['c', 'Air resistance', 0, 1, 0.01, 0, '']],
    overlays: ['velocity', 'gravity', 'drag', 'graph'], keys: '<b>G</b> drop again',
    init: () => ({ y: 0, v: 0, t: 0, pts: [], hold: 0 }),
    update(s, p, dt) {
      if (s.y >= p.h) { s.hold += dt; if (s.hold > 1.3) Object.assign(s, this.init()); return; }
      const a = 9.81 - (p.c * 0.6 / p.m) * s.v * s.v;
      s.v += a * dt; s.y = Math.min(p.h, s.y + s.v * dt); s.t += dt; s.pts.push([s.t, s.v]);
    },
    action(s, p, k) { if (k === 'g') Object.assign(s, this.init()); },
    read: (s, p) => [['Time falling', fmt(s.t) + ' s'], ['Speed', fmt(s.v) + ' m/s'],
      ['No-air landing time', fmt(Math.sqrt(2 * p.h / 9.81)) + ' s'], ['No-air landing speed', fmt(Math.sqrt(2 * 9.81 * p.h)) + ' m/s']],
    draw(ctx, s, p, W, H, show) {
      const top = 40, bot = H - 40, x = W * 0.3, y = top + (s.y / p.h) * (bot - top);
      line(ctx, x - 90, bot + 14, x + 90, bot + 14, C.dim, 3); line(ctx, x - 60, top - 14, x + 60, top - 14, C.faint, 2);
      text(ctx, `${p.h} m`, x - 110, (top + bot) / 2, '#9A9AA6', 14, 'right');
      if (show.has('gravity')) arrow(ctx, x - 26, y, 0, 60, C.g, 'mg');
      if (show.has('drag') && p.c > 0) arrow(ctx, x + 26, y, 0, -Math.min(60, (p.c * 0.6 / p.m) * s.v * s.v / 9.81 * 60), C.fr, 'drag');
      if (show.has('velocity')) arrow(ctx, x, y, 0, Math.min(150, s.v * 4), C.v, 'v');
      ball(ctx, x, y, 12 + 3 * Math.sqrt(p.m));
      if (show.has('graph')) graph(ctx, s.pts, W * 0.52, top, W * 0.45, (bot - top) * 0.7, C.v, 'speed over time',
        Math.sqrt(2 * 9.81 * p.h) * 2);
    },
  },

  wave: {
    title: 'Waves', formula: 'v = f\\lambda',
    params: [['A', 'Amplitude', 0.1, 1, 0.01, 0.5, 'm'], ['f', 'Frequency', 0.2, 3, 0.05, 1, 'Hz'], ['l', 'Wavelength', 0.5, 4, 0.05, 2, 'm']],
    overlays: ['particle', 'crest'],
    init: () => ({ t: 0 }),
    update(s, p, dt) { s.t += dt; },
    read: (s, p) => [['Wave speed', fmt(p.f * p.l) + ' m/s'], ['Period', fmt(1 / p.f) + ' s'], ['Wavelength', fmt(p.l) + ' m']],
    draw(ctx, s, p, W, H, show) {
      const k = (W - 80) / 10, cy = H / 2, amp = p.A * k * 1.4, w = 2 * Math.PI * p.f, kk = 2 * Math.PI / p.l;
      const Y = (x) => cy - amp * Math.sin(kk * x - w * s.t);
      line(ctx, 40, cy, W - 40, cy, C.faint, 1);
      ctx.save(); ctx.strokeStyle = C.v; ctx.lineWidth = 3; ctx.shadowColor = C.v; ctx.shadowBlur = 12; ctx.beginPath();
      for (let px = 40; px <= W - 40; px += 3) { const x = (px - 40) / k; px === 40 ? ctx.moveTo(px, Y(x)) : ctx.lineTo(px, Y(x)); }
      ctx.stroke(); ctx.restore();
      if (show.has('particle')) { const x = 3; ball(ctx, 40 + x * k, Y(x), 9, '#FF6B5A'); line(ctx, 40 + x * k, cy - amp - 20, 40 + x * k, cy + amp + 20, 'rgba(255,107,90,.35)', 1, [4, 5]);
        text(ctx, 'this bit only moves up and down', 40 + x * k + 14, cy + amp + 34, '#FF6B5A', 13); }
      if (show.has('crest')) { const xc = (((w * s.t + Math.PI / 2) / kk) % 10 + 10) % 10; arrow(ctx, 40 + xc * k, cy - amp - 46, 50, 0, C.n, 'crest moves');
        line(ctx, 40 + 1 * k, cy + amp + 60, 40 + (1 + p.l) * k, cy + amp + 60, C.n, 2); text(ctx, 'λ', 40 + (1 + p.l / 2) * k, cy + amp + 80, C.n, 15, 'center'); }
    },
  },

  newton2: {
    title: "Newton's second law", formula: 'F = ma',
    params: [['F', 'Push force', 0, 50, 0.5, 10, 'N'], ['m', 'Mass', 1, 20, 0.5, 5, 'kg'], ['mu', 'Friction (μ)', 0, 0.5, 0.01, 0, '']],
    overlays: ['force', 'friction', 'acceleration'], keys: '<b>G</b> restart',
    init: () => ({ x: 0, v: 0, t: 0, hold: 0 }),
    net: (p) => Math.max(0, p.F - p.mu * p.m * 9.81),
    update(s, p, dt) {
      const a = this.net(p) / p.m;
      if (s.x > 20) { s.hold += dt; if (s.hold > 0.8) Object.assign(s, this.init()); return; }
      s.v += a * dt; s.x += s.v * dt; s.t += dt;
    },
    action(s, p, k) { if (k === 'g') Object.assign(s, this.init()); },
    read(s, p) { const n = this.net(p); return [['Net force', fmt(n) + ' N'], ['Acceleration', fmt(n / p.m) + ' m/s²'],
      ['Speed', fmt(s.v) + ' m/s'], ['Friction', fmt(Math.min(p.F, p.mu * p.m * 9.81)) + ' N']]; },
    draw(ctx, s, p, W, H, show) {
      const k = (W - 160) / 20, y = H * 0.55, x = 60 + s.x * k, bw = 60 + 4 * p.m, bh = 50;
      line(ctx, 20, y + bh / 2 + 14, W - 20, y + bh / 2 + 14, C.dim, 2);
      ctx.save(); ctx.fillStyle = '#E8E8EE'; ctx.shadowColor = '#fff'; ctx.shadowBlur = 14; ctx.fillRect(x, y - bh / 2, bw, bh); ctx.restore();
      ball(ctx, x + 14, y + bh / 2 + 6, 8, '#9A9AA6'); ball(ctx, x + bw - 14, y + bh / 2 + 6, 8, '#9A9AA6');
      if (show.has('force')) arrow(ctx, x - 4 - p.F * 3, y, p.F * 3, 0, C.f, 'F');
      if (show.has('friction') && p.mu > 0) arrow(ctx, x + bw / 2, y + bh / 2 + 2, -Math.min(p.F, p.mu * p.m * 9.81) * 3, 0, C.fr, 'friction');
      if (show.has('acceleration')) arrow(ctx, x + bw / 2, y - bh / 2 - 24, (this.net(p) / p.m) * 14, 0, C.a, 'a');
    },
  },
};

export class SimView {
  constructor(stage, p) {
    this.sim = SIMS[p.sim] || SIMS.circular;
    this.params = {};
    for (const [key, , lo, hi, , def] of this.sim.params) {
      const v = p.params && p.params[key] != null ? Number(p.params[key]) : def;
      this.params[key] = Math.min(hi, Math.max(lo, isFinite(v) ? v : def));
    }
    this.show = new Set(this.sim.overlays);
    this.canvas = document.createElement('canvas'); this.canvas.className = 'sim-canvas';
    this.panel = document.createElement('div'); this.panel.className = 'sim-panel';
    stage.append(this.canvas, this.panel);
    this.buildPanel();
    this.state = this.sim.init(this.params);
    this.resize();
    this.last = performance.now();
    const loop = (t) => {
      const dt = Math.min(0.05, (t - this.last) / 1000); this.last = t;
      for (let i = 0; i < 4; i++) this.sim.update(this.state, this.params, dt / 4);
      this.draw(); this.raf = requestAnimationFrame(loop);
    };
    this.raf = requestAnimationFrame(loop);
    this.readTimer = setInterval(() => this.updateReadouts(), 120);
  }

  buildPanel() {
    const s = this.sim;
    const legendNames = { velocity: ['velocity', '#6CC8FF'], force: ['force', '#FF6B5A'], gravity: ['gravity', '#A79BFF'], normal: ['normal', '#5EE6A8'],
      friction: ['friction', '#FFC857'], tension: ['tension', '#FF6B5A'], acceleration: ['acceleration', '#FFC857'], drag: ['drag', '#FFC857'] };
    const legend = s.overlays.filter((o) => legendNames[o]).map((o) => `<span><i style="background:${legendNames[o][1]}"></i>${legendNames[o][0]}</span>`).join('');
    this.panel.innerHTML = `<h3>Key formula</h3><div class="sim-formula"></div>
      ${legend ? `<div class="sim-legend">${legend}</div>` : ''}
      <div class="sim-read"></div><div class="sim-ctls"></div>
      <div class="sim-keys">Drag the sliders to change the numbers.${s.keys ? '<br>' + s.keys : ''}</div>`;
    katex.render(s.formula, this.panel.querySelector('.sim-formula'), { throwOnError: false });
    const box = this.panel.querySelector('.sim-ctls');
    for (const [key, label, lo, hi, step, , unit] of s.params) {
      const d = document.createElement('div'); d.className = 'sim-ctl';
      d.innerHTML = `<label><span>${label}</span><b></b></label><input type="range" min="${lo}" max="${hi}" step="${step}">`;
      const inp = d.querySelector('input'), out = d.querySelector('b');
      inp.value = this.params[key];
      const upd = () => { this.params[key] = parseFloat(inp.value); out.textContent = `${inp.value} ${unit}`; };
      inp.addEventListener('input', upd); upd();
      inp.addEventListener('keydown', (e) => { if (e.key === 'Escape') inp.blur(); });
      box.appendChild(d);
    }
    this.readEl = this.panel.querySelector('.sim-read');
  }

  updateReadouts() {
    const rows = this.sim.read(this.state, this.params);
    this.readEl.innerHTML = rows.map(([a, b]) => `<span>${a}</span><span>${b}</span>`).join('');
  }

  resize() {
    const r = this.canvas.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    this.canvas.width = r.width * dpr; this.canvas.height = r.height * dpr;
    this.W = r.width; this.H = r.height; this.dpr = dpr;
  }

  draw() {
    const ctx = this.canvas.getContext('2d');
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.clearRect(0, 0, this.W, this.H);
    this.sim.draw(ctx, this.state, this.params, this.W, this.H, this.show);
  }

  step(i, st) {
    if (st.show && st.show.length) {
      const valid = st.show.filter((x) => this.sim.overlays.includes(x));
      if (valid.length) this.show = new Set(valid);
    } else this.show = new Set(this.sim.overlays);
    if (st.action && this.sim.action) this.sim.action(this.state, this.params, st.action);
  }

  key(k) { if (this.sim.action) this.sim.action(this.state, this.params, k.toLowerCase()); }
  keys() { return this.sim.keys || ''; }
  destroy() { cancelAnimationFrame(this.raf); clearInterval(this.readTimer); }
}
