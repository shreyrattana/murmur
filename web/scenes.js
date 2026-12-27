// Labelled pictures of common physics setups. Every part has a key so a step can light it up.
// Shared keys: F (main contact force N or T), Fv (its vertical part), Fh (its inward part), mg, f (friction),
// accel, theta, R, r, L, axis, omega, body, center, surface.
const COL = { F: '#5EE6A8', mg: '#FF6B5A', accel: '#FFC857', geo: '#6CC8FF', f: '#FFC857', ink: '#F2F2F5', dim: 'rgba(255,255,255,.28)' };
const deg = Math.PI / 180;

function defs() {
  const m = (id, c) => `<marker id="${id}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="${c}"/></marker>`;
  return `<defs>${m('aF', COL.F)}${m('amg', COL.mg)}${m('aac', COL.accel)}${m('ageo', COL.geo)}${m('aink', COL.ink)}
    <filter id="glow" filterUnits="userSpaceOnUse" x="-100" y="-100" width="700" height="660"><feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>`;
}
const arrow = (x1, y1, x2, y2, c, mk, dash, w = 4) =>
  `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${c}" stroke-width="${w}" ${dash ? 'stroke-dasharray="9 7"' : ''} marker-end="url(#${mk})" filter="url(#glow)"/>`;
const label = (x, y, t, c, size = 22, anchor = 'middle') =>
  `<text x="${x}" y="${y}" fill="${c}" font-size="${size}" font-weight="700" text-anchor="${anchor}" font-family="Segoe UI Variable Text, Segoe UI">${t}</text>`;
const g = (k, inner) => `<g data-k="${k}">${inner}</g>`;
const dashed = (x1, y1, x2, y2, c, w = 2) => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${c}" stroke-width="${w}" stroke-dasharray="6 7"/>`;
function angleArc(cx, cy, r, a0, a1, c) {   // angles in screen radians (0 = right, clockwise positive)
  const p0 = [cx + r * Math.cos(a0), cy + r * Math.sin(a0)], p1 = [cx + r * Math.cos(a1), cy + r * Math.sin(a1)];
  return `<path d="M${p0[0]},${p0[1]} A${r},${r} 0 0 ${a1 > a0 ? 1 : 0} ${p1[0]},${p1[1]}" fill="none" stroke="${c}" stroke-width="3"/>`;
}
const spin = (x, y, c = COL.ink) => `<path d="M${x - 46},${y} A46,13 0 1 0 ${x + 46},${y}" fill="none" stroke="${c}" stroke-width="2.5" marker-end="url(#aink)"/>` + label(x + 64, y + 8, 'ω', c, 24);

const SCENES = {
  bowl() {
    const C = [250, 110], R = 210, th = 42 * deg;
    const P = [C[0] + R * Math.sin(th), C[1] + R * Math.cos(th)];
    const nx = (C[0] - P[0]) / R, ny = (C[1] - P[1]) / R, NL = 130;
    const N = [P[0] + nx * NL, P[1] + ny * NL];
    return [
      g('surface', `<path d="M${C[0] - R},${C[1]} A${R},${R} 0 0 0 ${C[0] + R},${C[1]}" fill="rgba(255,255,255,.04)" stroke="#AEB4C0" stroke-width="7"/>`),
      g('axis', dashed(C[0], C[1] - 60, C[0], C[1] + R + 30, COL.dim) + label(C[0] - 10, C[1] + R + 52, 'axis', '#9A9AA6', 17, 'middle')),
      g('omega', spin(C[0], C[1] - 40)),
      g('center', `<circle cx="${C[0]}" cy="${C[1]}" r="6" fill="#9A9AA6"/>` + label(C[0] - 16, C[1] - 10, 'centre', '#9A9AA6', 16, 'end')),
      g('R', dashed(C[0], C[1], P[0], P[1], COL.geo, 2.5) + label((C[0] + P[0]) / 2 + 22, (C[1] + P[1]) / 2 - 6, 'R', COL.geo)),
      g('theta', angleArc(C[0], C[1], 58, Math.PI / 2 - th, Math.PI / 2, COL.geo) + label(C[0] + 30, C[1] + 86, 'θ', COL.geo)),
      g('r', dashed(C[0], P[1], P[0], P[1], COL.geo, 2.5) + label((C[0] + P[0]) / 2, P[1] + 30, 'r', COL.geo)),
      g('mg', arrow(P[0], P[1], P[0], P[1] + 105, COL.mg, 'amg') + label(P[0] + 30, P[1] + 100, 'mg', COL.mg)),
      g('F', arrow(P[0], P[1], N[0], N[1], COL.F, 'aF') + label(N[0] - 8, N[1] - 12, 'N', COL.F)),
      g('Fv', arrow(P[0], P[1], P[0], P[1] + ny * NL, COL.F, 'aF', true, 3) + label(P[0] + 52, P[1] + ny * NL + 6, 'N cos θ', COL.F, 18)),
      g('Fh', arrow(P[0], P[1], P[0] + nx * NL, P[1], COL.F, 'aF', true, 3) + label(P[0] + nx * NL - 8, P[1] - 14, 'N sin θ', COL.F, 18, 'end')),
      g('accel', arrow(P[0] - 30, P[1] - 62, P[0] - 150, P[1] - 62, COL.accel, 'aac', true, 3) + label(P[0] - 158, P[1] - 56, 'a = ω²r', COL.accel, 18, 'end')),
      g('body', `<circle cx="${P[0]}" cy="${P[1]}" r="14" fill="#F2F2F5" filter="url(#glow)"/>`),
    ].join('');
  },

  conical() {
    const O = [250, 40], L = 300, th = 32 * deg;
    const P = [O[0] + L * Math.sin(th), O[1] + L * Math.cos(th)];
    const ux = (O[0] - P[0]) / L, uy = (O[1] - P[1]) / L, TL = 140;
    return [
      g('surface', `<rect x="170" y="${O[1] - 14}" width="160" height="14" fill="#AEB4C0"/>`),
      g('axis', dashed(O[0], O[1], O[0], P[1] + 70, COL.dim)),
      g('omega', `<ellipse cx="${O[0]}" cy="${P[1]}" rx="${P[0] - O[0]}" ry="34" fill="none" stroke="rgba(255,255,255,.2)" stroke-dasharray="5 7"/>`),
      g('L', `<line x1="${O[0]}" y1="${O[1]}" x2="${P[0]}" y2="${P[1]}" stroke="${COL.geo}" stroke-width="2.5"/>` + label((O[0] + P[0]) / 2 - 26, (O[1] + P[1]) / 2 + 20, 'L', COL.geo)),
      g('theta', angleArc(O[0], O[1], 70, Math.PI / 2 - th, Math.PI / 2, COL.geo) + label(O[0] + 22, O[1] + 100, 'θ', COL.geo)),
      g('r', dashed(O[0], P[1], P[0], P[1], COL.geo, 2.5) + label((O[0] + P[0]) / 2, P[1] - 10, 'r', COL.geo)),
      g('mg', arrow(P[0], P[1], P[0], P[1] + 110, COL.mg, 'amg') + label(P[0] + 30, P[1] + 104, 'mg', COL.mg)),
      g('F', arrow(P[0], P[1], P[0] + ux * TL, P[1] + uy * TL, COL.F, 'aF') + label(P[0] + ux * TL + 22, P[1] + uy * TL, 'T', COL.F)),
      g('Fv', arrow(P[0], P[1], P[0], P[1] + uy * TL, COL.F, 'aF', true, 3) + label(P[0] + 54, P[1] + uy * TL + 4, 'T cos θ', COL.F, 18)),
      g('Fh', arrow(P[0], P[1], P[0] + ux * TL, P[1], COL.F, 'aF', true, 3) + label(P[0] + ux * TL - 6, P[1] + 30, 'T sin θ', COL.F, 18, 'end')),
      g('accel', arrow(P[0] - 16, P[1] + 62, P[0] - 120, P[1] + 62, COL.accel, 'aac', true, 3) + label(P[0] - 126, P[1] + 68, 'a = v²/r', COL.accel, 18, 'end')),
      g('body', `<circle cx="${P[0]}" cy="${P[1]}" r="15" fill="#F2F2F5" filter="url(#glow)"/>`),
    ].join('');
  },

  banked() {
    const th = 24 * deg, A = [60, 380], len = 380, B = [A[0] + len * Math.cos(th), A[1] - len * Math.sin(th)];
    const P = [A[0] + 0.55 * len * Math.cos(th), A[1] - 0.55 * len * Math.sin(th)];
    const n = [-Math.sin(th), -Math.cos(th)], NL = 140, c = [P[0] + n[0] * 26, P[1] + n[1] * 26];
    return [
      g('surface', `<path d="M${A[0]},${A[1]} L${B[0]},${B[1]} L${B[0]},${A[1]} Z" fill="rgba(255,255,255,.05)" stroke="#AEB4C0" stroke-width="5"/>`),
      g('theta', angleArc(A[0], A[1], 70, -th, 0, COL.geo) + label(A[0] + 92, A[1] - 12, 'θ', COL.geo)),
      g('center', label(30, c[1] - 120, '← centre of the curve', '#9A9AA6', 17, 'start')),
      g('mg', arrow(c[0], c[1], c[0], c[1] + 110, COL.mg, 'amg') + label(c[0] + 30, c[1] + 104, 'mg', COL.mg)),
      g('F', arrow(c[0], c[1], c[0] + n[0] * NL, c[1] + n[1] * NL, COL.F, 'aF') + label(c[0] + n[0] * NL - 14, c[1] + n[1] * NL - 10, 'N', COL.F)),
      g('Fv', arrow(c[0], c[1], c[0], c[1] + n[1] * NL, COL.F, 'aF', true, 3) + label(c[0] + 50, c[1] + n[1] * NL + 6, 'N cos θ', COL.F, 18)),
      g('Fh', arrow(c[0], c[1], c[0] + n[0] * NL, c[1], COL.F, 'aF', true, 3) + label(c[0] + n[0] * NL - 8, c[1] + 26, 'N sin θ', COL.F, 18, 'end')),
      g('accel', arrow(c[0] - 20, c[1] - 160, c[0] - 140, c[1] - 160, COL.accel, 'aac', true, 3) + label(c[0] - 146, c[1] - 154, 'a = v²/r', COL.accel, 18, 'end')),
      g('body', `<g transform="translate(${c[0]},${c[1]}) rotate(${-th / deg})"><rect x="-40" y="-22" width="80" height="40" rx="8" fill="#E8E8EE" filter="url(#glow)"/></g>`),
    ].join('');
  },

  vertical() {
    const C = [250, 230], R = 150, P = [C[0], C[1] - R];
    return [
      g('surface', `<circle cx="${C[0]}" cy="${C[1]}" r="${R}" fill="none" stroke="rgba(255,255,255,.25)" stroke-dasharray="7 8" stroke-width="2"/>`),
      g('center', `<circle cx="${C[0]}" cy="${C[1]}" r="6" fill="#9A9AA6"/>` + label(C[0] + 14, C[1] + 22, 'centre', '#9A9AA6', 16, 'start')),
      g('r', `<line x1="${C[0]}" y1="${C[1]}" x2="${P[0]}" y2="${P[1]}" stroke="${COL.geo}" stroke-width="2.5"/>` + label(C[0] - 18, C[1] - R / 2, 'r', COL.geo)),
      g('F', arrow(P[0] + 18, P[1], P[0] + 18, P[1] + 95, COL.F, 'aF') + label(P[0] + 46, P[1] + 70, 'T', COL.F)),
      g('mg', arrow(P[0] - 18, P[1], P[0] - 18, P[1] + 95, COL.mg, 'amg') + label(P[0] - 52, P[1] + 70, 'mg', COL.mg)),
      g('accel', arrow(P[0] + 90, P[1] - 10, P[0] + 90, P[1] + 70, COL.accel, 'aac', true, 3) + label(P[0] + 100, P[1] + 40, 'a = v²/r', COL.accel, 18, 'start')),
      g('body', `<circle cx="${P[0]}" cy="${P[1]}" r="15" fill="#F2F2F5" filter="url(#glow)"/>` + label(P[0], P[1] - 26, 'top', '#9A9AA6', 16)),
    ].join('');
  },

  rotor() {
    const C = [250, 230], W = 170, P = [C[0] + W - 18, C[1]];
    return [
      g('surface', `<line x1="${C[0] + W}" y1="60" x2="${C[0] + W}" y2="400" stroke="#AEB4C0" stroke-width="8"/><line x1="${C[0] - W}" y1="60" x2="${C[0] - W}" y2="400" stroke="#AEB4C0" stroke-width="8"/>`),
      g('axis', dashed(C[0], 50, C[0], 410, COL.dim)),
      g('omega', spin(C[0], 70)),
      g('r', dashed(C[0], C[1] + 90, P[0], C[1] + 90, COL.geo, 2.5) + label((C[0] + P[0]) / 2, C[1] + 118, 'r', COL.geo)),
      g('F', arrow(P[0], P[1], P[0] - 130, P[1], COL.F, 'aF') + label(P[0] - 140, P[1] + 8, 'N', COL.F, 22, 'end')),
      g('f', arrow(P[0], P[1], P[0], P[1] - 110, COL.f, 'aac') + label(P[0] - 14, P[1] - 116, 'friction f', COL.f, 18, 'end')),
      g('mg', arrow(P[0], P[1], P[0], P[1] + 110, COL.mg, 'amg') + label(P[0] - 14, P[1] + 124, 'mg', COL.mg, 22, 'end')),
      g('accel', arrow(P[0] - 20, P[1] - 50, P[0] - 120, P[1] - 50, COL.accel, 'aac', true, 3) + label(P[0] - 126, P[1] - 44, 'a = ω²r', COL.accel, 18, 'end')),
      g('body', `<rect x="${P[0] - 14}" y="${P[1] - 40}" width="26" height="80" rx="12" fill="#F2F2F5" filter="url(#glow)"/>`),
    ].join('');
  },

  flatcurve() {
    const P = [300, 240];
    return [
      g('surface', `<line x1="40" y1="${P[1] + 24}" x2="470" y2="${P[1] + 24}" stroke="#AEB4C0" stroke-width="6"/>`),
      g('center', label(40, P[1] - 150, '← centre of the curve', '#9A9AA6', 17, 'start')),
      g('F', arrow(P[0], P[1], P[0], P[1] - 115, COL.F, 'aF') + label(P[0] + 24, P[1] - 104, 'N', COL.F)),
      g('mg', arrow(P[0], P[1], P[0], P[1] + 115, COL.mg, 'amg') + label(P[0] + 30, P[1] + 110, 'mg', COL.mg)),
      g('f', arrow(P[0] - 40, P[1] + 18, P[0] - 160, P[1] + 18, COL.f, 'aac') + label(P[0] - 168, P[1] + 24, 'friction f = μN', COL.f, 18, 'end')),
      g('accel', arrow(P[0] - 20, P[1] - 60, P[0] - 140, P[1] - 60, COL.accel, 'aac', true, 3) + label(P[0] - 146, P[1] - 54, 'a = v²/r', COL.accel, 18, 'end')),
      g('body', `<rect x="${P[0] - 50}" y="${P[1] - 22}" width="100" height="40" rx="9" fill="#E8E8EE" filter="url(#glow)"/>`),
    ].join('');
  },

  orbit() {
    const C = [230, 230], R = 170, P = [C[0] + R * Math.cos(-35 * deg), C[1] + R * Math.sin(-35 * deg)];
    const ux = (C[0] - P[0]) / R, uy = (C[1] - P[1]) / R;
    return [
      g('surface', `<circle cx="${C[0]}" cy="${C[1]}" r="${R}" fill="none" stroke="rgba(255,255,255,.22)" stroke-dasharray="7 8"/>`),
      g('center', `<circle cx="${C[0]}" cy="${C[1]}" r="46" fill="#4D8DFF" filter="url(#glow)"/>` + label(C[0], C[1] + 8, 'M', '#0B0C10', 22)),
      g('r', `<line x1="${C[0]}" y1="${C[1]}" x2="${P[0]}" y2="${P[1]}" stroke="${COL.geo}" stroke-width="2.5" stroke-dasharray="6 6"/>` + label((C[0] + P[0]) / 2 - 10, (C[1] + P[1]) / 2 - 10, 'r', COL.geo)),
      g('F', arrow(P[0], P[1], P[0] + ux * 110, P[1] + uy * 110, COL.mg, 'amg') + label(P[0] + ux * 120 + 10, P[1] + uy * 120 + 30, 'GMm/r²', COL.mg, 18)),
      g('accel', arrow(P[0], P[1], P[0] + uy * 120, P[1] - ux * 120, '#6CC8FF', 'ageo') + label(P[0] + uy * 132 + 14, P[1] - ux * 132, 'v', '#6CC8FF')),
      g('body', `<circle cx="${P[0]}" cy="${P[1]}" r="12" fill="#F2F2F5" filter="url(#glow)"/>`),
    ].join('');
  },
};

export function drawScene(container, id) {
  const make = SCENES[id];
  if (!make) return null;
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 500 460');
  svg.setAttribute('class', 'scene-svg');
  svg.innerHTML = defs() + make();
  container.appendChild(svg);
  const parts = [...svg.querySelectorAll('[data-k]')];
  return {
    highlight(keys) {
      const on = new Set(keys || []);
      const context = ['surface', 'body', 'axis', 'center'];
      for (const p of parts) {
        const k = p.dataset.k;
        p.style.transition = 'opacity .45s';
        p.style.opacity = !on.size || on.has(k) ? 1 : context.includes(k) ? 0.5 : 0.1;
      }
    },
  };
}
export const SCENE_IDS = Object.keys(SCENES);
