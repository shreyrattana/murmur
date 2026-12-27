// The board: runs a step-by-step explanation in one of four views, synced to the narration voice.
import { DiagramView } from './diagram.js';
import { MathView } from './mathview.js';
import { SimView } from './sims.js';
import { ModelView, modelSteps, modelTitle } from './models3d.js';
import { SketchView } from './sketch.js';

const VIEWS = { diagram: DiagramView, math: MathView, sim: SimView, model: ModelView, sketch: SketchView };
const $ = (s) => document.querySelector(s);
const send = (m) => console.log('MURMUR:' + m);

let view = null, payload = null, steps = [], idx = -1;
let playing = true, muted = false, waiting = false, timer = null;
let coming = false, held = false;  // a lesson still being written, and one paused while the user talks

function setHint() {
  const extra = view && view.keys ? view.keys() : '';
  $('#hint').innerHTML = '<b>← →</b> step &nbsp; <b>Space</b> pause &nbsp; <b>M</b> mute &nbsp; <b>R</b> replay &nbsp; <b>Esc</b> close' +
    (extra ? ' &nbsp; ' + extra : '');
}

function mount(mode, p) {
  if (view) { try { view.destroy(); } catch (e) {} }
  $('#stage').innerHTML = '';
  const V = VIEWS[mode] || DiagramView;
  view = new V($('#stage'), p, { send });
  setHint();
}

function show(p) {
  clearTimeout(timer);
  if (p.mode === 'model') { if (!p.steps || !p.steps.length) p.steps = modelSteps(p.model); p.title = p.title || modelTitle(p.model); }
  payload = p;
  muted = !!p.muted;
  $('#mutebtn').style.opacity = muted ? .45 : 1;
  steps = (p.steps && p.steps.length) ? p.steps : [{ say: p.summary || '' }];
  $('#title').textContent = p.title || '';
  $('#dots').innerHTML = steps.map(() => '<i></i>').join('');
  $('#say').textContent = '';
  document.body.classList.add('on');
  mount(p.mode, p);
  idx = -1; playing = true; updatePlay();
  coming = p.mode === 'sketch'; held = false;
  document.body.classList.remove('pointing');
  timer = setTimeout(() => go(0), p.mode === 'sketch' ? 250 : 650);
}

function go(i) {
  clearTimeout(timer);
  if (i < 0 || i >= steps.length) return;
  idx = i;
  const st = steps[i];
  view.step(i, st);
  document.querySelectorAll('#dots i').forEach((d, k) => { d.className = k < i ? 'done' : k === i ? 'now' : ''; });
  const say = $('#say');
  say.classList.add('fade');
  setTimeout(() => { say.textContent = st.say || ''; say.classList.remove('fade'); }, 180);
  waiting = false;
  if (st.say) {
    waiting = true;
    if (muted) timer = setTimeout(spoken, 1100 + 330 * st.say.split(/\s+/).length);
    else send('say:' + st.say);
  } else {
    next(2200);
  }
}

function spoken() {
  if (!waiting) return;
  waiting = false;
  next(650);
}

function next(ms) {
  clearTimeout(timer);
  if (playing && !held && idx < steps.length - 1) timer = setTimeout(() => go(idx + 1), ms);
}

// Lessons from PC Pilot arrive one step at a time.
function dots() { $('#dots').innerHTML = steps.map((_, k) => `<i class="${k < idx ? 'done' : k === idx ? 'now' : ''}"></i>`).join(''); }
function add(st) {
  steps.push(st); coming = true; dots();
  if (idx === steps.length - 2 && !waiting) next(300);  // the last step has already been said, so carry on
}
function finish() {  // no more steps. A single step over the screen is just pointing at something.
  coming = false;
  if (steps.length === 1 && steps[0].surface === 'screen') { document.body.classList.add('pointing'); send('pointing'); }
}
function hold(on) {  // the user is talking
  held = on; clearTimeout(timer);
  if (on) { send('hush'); waiting = false; } else if (playing) next(400);
}
function follow() { held = false; playing = true; updatePlay(); if (idx < steps.length - 1) { steps.length = idx + 1; dots(); } }

function updatePlay() { $('#playbtn').innerHTML = playing ? '&#x275A;&#x275A;' : '&#x25B6;&#xFE0E;'; }

function close() {
  clearTimeout(timer);
  send('hush');
  document.body.classList.remove('on');
  setTimeout(() => { if (view) { try { view.destroy(); } catch (e) {} view = null; } $('#stage').innerHTML = ''; send('close'); }, 420);
}

function key(k, e) {
  if (k === 'Escape') return close();
  if (k === 'ArrowRight' || k === 'Enter') { send('hush'); return go(Math.min(idx + 1, steps.length - 1)); }
  if (k === 'ArrowLeft') { send('hush'); return go(Math.max(idx - 1, 0)); }
  if (k === ' ') { playing = !playing; updatePlay(); if (playing && !waiting) next(300); return; }
  if (k === 'm' || k === 'M') {
    muted = !muted; send(muted ? 'mute' : 'unmute'); $('#mutebtn').style.opacity = muted ? .45 : 1;
    if (muted && waiting) timer = setTimeout(spoken, 1500);
    return;
  }
  if (k === 'r' || k === 'R') { send('hush'); playing = true; updatePlay(); return go(0); }
  if (k === 's' || k === 'S') {
    if (payload && payload.sim && payload.mode !== 'sim') {
      send('hush');
      const p = { mode: 'sim', title: payload.sim.title || 'Simulation', sim: payload.sim.id, params: payload.sim.params || {},
        steps: [{ say: 'Here it is as a simulation. Drag the sliders to change the numbers.', show: ['velocity', 'force'] }] };
      payload = p; steps = p.steps; $('#title').textContent = p.title; $('#dots').innerHTML = '<i></i>';
      mount('sim', p); return go(0);
    }
  }
  if (view && view.key) view.key(k, e);
}

document.addEventListener('keydown', (e) => {
  if (e.target && e.target.tagName === 'INPUT' && e.key.startsWith('Arrow')) return;
  key(e.key, e);
  if ([' ', 'ArrowLeft', 'ArrowRight'].includes(e.key)) e.preventDefault();
});
document.querySelectorAll('#controls button').forEach((b) => b.addEventListener('click', () => key(b.dataset.k)));
window.addEventListener('resize', () => view && view.resize && view.resize());
window.addEventListener('error', (e) => send('log:error ' + e.message + ' @' + e.filename + ':' + e.lineno));

window.Murmur = { show, spoken, go, add, finish, hold, follow, close, _state: () => ({ idx, steps: steps.length, mode: payload && payload.mode, waiting, coming, held }) };
send('log:board ready');
