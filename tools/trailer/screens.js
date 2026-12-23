// What the screens show: the music player, the recipe and the slides, drawn on canvases.
import * as THREE from 'three';
import { clamp, mix, outCubic, spring, inOut } from './engine.js';

const face = async (weight, file) => { const f = new FontFace('Gestura', `url(/fonts/${file})`, { weight }); document.fonts.add(await f.load()); };
await Promise.all([face('400', 'Inter-Regular.ttf'), face('500', 'Inter-Medium.ttf'), face('600', 'Inter-SemiBold.ttf'), face('700', 'Inter-Bold.ttf')]);
export const font = (c, size, weight = 600, spacing = -0.02) => { c.font = `${weight} ${size}px Gestura`; c.letterSpacing = `${(size * spacing).toFixed(2)}px`; };
const picture = (url) => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = url; });
export const glyphs = Object.fromEntries(await Promise.all(['point', 'pinch_index', 'open_palm', 'thumbs_up'].map(async (n) => [n, await picture(`/images/hands/${n}.png`)])));

export class Screen {
  constructor(w, h) {
    this.canvas = Object.assign(document.createElement('canvas'), { width: w, height: h });
    this.c = this.canvas.getContext('2d');
    this.texture = new THREE.CanvasTexture(this.canvas);
    this.texture.colorSpace = THREE.SRGBColorSpace;
    this.texture.anisotropy = 8;
    this.w = w; this.h = h;
  }
  paint(f) { const { c, w, h } = this; c.setTransform(1, 0, 0, 1, 0, 0); c.globalAlpha = 1; f(c, w, h); this.texture.needsUpdate = true; }
}
const box = (c, x, y, w, h, r, fill) => { c.beginPath(); c.roundRect(x, y, w, h, r); if (fill) { c.fillStyle = fill; c.fill(); } };
const disc = (c, x, y, r, fill) => { c.beginPath(); c.arc(x, y, r, 0, 7); c.fillStyle = fill; c.fill(); };
const poly = (c, points, fill) => { c.beginPath(); points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y))); c.closePath(); c.fillStyle = fill; c.fill(); };

export const TRACKS = {
  elise: { title: 'Für Elise', artist: 'Beethoven', color: '#2f5fb0', deep: '#12264d', length: '2:54' },
  turca: { title: 'Turkish March', artist: 'Mozart', color: '#f0762e', deep: '#6d2408', length: '3:27' },
  king: { title: 'Mountain King', artist: 'Grieg', color: '#8b4df0', deep: '#2b0f66', length: '2:33' },
};

/** The covers. */
export function cover(c, id, x, y, s, r = 0.03) {
  c.save(); box(c, x, y, s, s, s * r); c.clip(); c.translate(x, y); c.scale(s, s);
  const g = c.createLinearGradient(0, 0, 0, 1);
  if (id === 'elise') {
    g.addColorStop(0, '#0d1c3f'); g.addColorStop(1, '#3d74c9'); c.fillStyle = g; c.fillRect(0, 0, 1, 1);
    for (let i = 0; i < 40; i++) disc(c, (i * 0.377) % 1, (i * 0.173) % 0.6, 0.003 + (i % 3) * 0.0016, 'rgba(255,255,255,.8)');
    disc(c, 0.62, 0.34, 0.2, '#fff3cf'); disc(c, 0.7, 0.29, 0.185, '#1d3870');
    for (let i = 0; i < 9; i++) { c.fillStyle = i % 2 ? '#e9eefc' : '#f8faff'; c.fillRect(i / 9, 0.72, 1 / 9 - 0.006, 0.28); }
    for (const i of [1, 2, 4, 5, 6, 8]) { c.fillStyle = '#0d1730'; c.fillRect(i / 9 - 0.03, 0.72, 0.06, 0.17); }
  } else if (id === 'turca') {
    c.fillStyle = '#ffb347'; c.fillRect(0, 0, 1, 1);
    for (let i = 0; i < 24; i += 2) { const a = i / 24 * Math.PI * 2, b = (i + 1) / 24 * Math.PI * 2; poly(c, [[0.5, 0.56], [0.5 + Math.cos(a) * 1.2, 0.56 + Math.sin(a) * 1.2], [0.5 + Math.cos(b) * 1.2, 0.56 + Math.sin(b) * 1.2]], '#f0622a'); }
    disc(c, 0.5, 0.56, 0.3, '#fff1d8'); disc(c, 0.5, 0.56, 0.235, '#d8322a'); disc(c, 0.5, 0.56, 0.07, '#fff1d8'); disc(c, 0.5, 0.56, 0.02, '#d8322a');
    c.strokeStyle = 'rgba(255,241,216,.28)'; c.lineWidth = 0.006; for (const q of [0.11, 0.145, 0.18, 0.21]) { c.beginPath(); c.arc(0.5, 0.56, q, 0, 7); c.stroke(); }
  } else {
    g.addColorStop(0, '#22084f'); g.addColorStop(0.6, '#8b36e8'); g.addColorStop(1, '#ff6fb0'); c.fillStyle = g; c.fillRect(0, 0, 1, 1);
    disc(c, 0.5, 0.42, 0.21, '#ffd76a');
    poly(c, [[-0.1, 1], [0.22, 0.46], [0.36, 0.64], [0.5, 0.4], [0.68, 0.66], [0.8, 0.52], [1.1, 1]], '#3a1180');
    poly(c, [[0.22, 0.46], [0.3, 0.565], [0.23, 0.6], [0.17, 0.555]], '#f3e4ff'); poly(c, [[0.5, 0.4], [0.59, 0.53], [0.5, 0.57], [0.42, 0.52]], '#f3e4ff');
    poly(c, [[0, 1], [0, 0.8], [0.3, 0.68], [0.55, 0.85], [0.8, 0.72], [1, 0.84], [1, 1]], '#1c0845');
    poly(c, [[0.4, 0.33], [0.4, 0.21], [0.45, 0.265], [0.5, 0.185], [0.55, 0.265], [0.6, 0.21], [0.6, 0.33]], '#fff3c4');
  }
  c.restore();
}

const icon = {
  play: (c, x, y, s) => poly(c, [[x - s * 0.36, y - s * 0.5], [x + s * 0.54, y], [x - s * 0.36, y + s * 0.5]], c.fillStyle),
  pause: (c, x, y, s) => { const f = c.fillStyle; box(c, x - s * 0.42, y - s * 0.48, s * 0.28, s * 0.96, s * 0.05, f); box(c, x + s * 0.14, y - s * 0.48, s * 0.28, s * 0.96, s * 0.05, f); },
  next: (c, x, y, s) => { const f = c.fillStyle; poly(c, [[x - s * 0.45, y - s * 0.45], [x + s * 0.28, y], [x - s * 0.45, y + s * 0.45]], f); c.fillRect(x + s * 0.28, y - s * 0.45, s * 0.16, s * 0.9); },
  prev: (c, x, y, s) => { const f = c.fillStyle; poly(c, [[x + s * 0.45, y - s * 0.45], [x - s * 0.28, y], [x + s * 0.45, y + s * 0.45]], f); c.fillRect(x - s * 0.44, y - s * 0.45, s * 0.16, s * 0.9); },
};

export function arrow(c, x, y, s, press = 0) {
  c.save(); c.translate(x, y); c.scale(s * (1 - 0.14 * press), s * (1 - 0.14 * press));
  c.beginPath(); [[0, 0], [0, 1], [0.235, 0.79], [0.375, 1.12], [0.53, 1.05], [0.39, 0.73], [0.71, 0.71]].forEach(([a, b], i) => (i ? c.lineTo(a, b) : c.moveTo(a, b))); c.closePath();
  c.shadowColor = 'rgba(0,0,0,.5)'; c.shadowBlur = 14; c.fillStyle = '#fff'; c.fill(); c.shadowBlur = 0; c.lineWidth = 0.07; c.strokeStyle = '#111'; c.lineJoin = 'round'; c.stroke(); c.restore();
}

/** Gestura's capsule in the corner of the screen: the hand it sees, and what it did. */
export function capsule(c, w, h, { mode = 'Mouse', did = '', pose = 'point', show = 1, k = 1 }) {
  if (show <= 0) return;
  const accent = mode === 'Mouse' ? '#7ee6bd' : '#8fc3ff', H = 96 * k;
  font(c, 30 * k, 600); const a = c.measureText(mode).width; font(c, 24 * k, 500); const b = did ? c.measureText(did).width : 0;
  const W = 118 * k + Math.max(a, b) + 34 * k, x = w - W - 28 * k, y = h - H - 28 * k;
  c.save(); c.globalAlpha = show; c.shadowColor = 'rgba(0,0,0,.55)'; c.shadowBlur = 34 * k; c.shadowOffsetY = 8 * k;
  const g = c.createLinearGradient(0, y, 0, y + H); g.addColorStop(0, '#2b3036'); g.addColorStop(1, '#171a1d'); box(c, x, y, W, H, H / 2, g);
  c.shadowColor = 'transparent'; c.lineWidth = 2 * k; const e = c.createLinearGradient(0, y, 0, y + H); e.addColorStop(0, 'rgba(255,255,255,.55)'); e.addColorStop(1, 'rgba(255,255,255,.08)'); c.strokeStyle = e; c.stroke();
  disc(c, x + H / 2, y + H / 2, H * 0.4, accent + '38');
  const m = capsule.m ??= document.createElement('canvas'), s = Math.round(H * 0.6); m.width = m.height = s; const q = m.getContext('2d');
  const i = glyphs[pose], f = Math.min(s / i.width, s / i.height); q.drawImage(i, (s - i.width * f) / 2, (s - i.height * f) / 2, i.width * f, i.height * f); q.globalCompositeOperation = 'source-in'; q.fillStyle = accent; q.fillRect(0, 0, s, s);
  c.drawImage(m, x + H / 2 - s / 2, y + H / 2 - s / 2);
  c.fillStyle = '#f5f7f9'; c.textAlign = 'left'; c.textBaseline = 'alphabetic'; font(c, 30 * k, 600);
  c.fillText(mode, x + 112 * k, y + (did ? 43 : 58) * k);
  if (did) { font(c, 24 * k, 500); c.fillStyle = 'rgba(255,255,255,.72)'; c.fillText(did, x + 112 * k, y + 73 * k); }
  c.restore();
}

/**
 * The player, laid out like the one everybody knows.
 * state: {track, before, move: 0..1 of the change, way: 1 right / -1 left, playing, at: seconds, volume, press, cursor: [x, y, pressed], capsule}
 */
export function player(c, w, h, s) {
  const T = TRACKS[s.track], O = TRACKS[s.before ?? s.track], m = s.move ?? 1, ease = outCubic(m), way = s.way ?? 1;
  c.fillStyle = '#000'; c.fillRect(0, 0, w, h);
  const bar = 128, side = 236, gap = 12, top = 12, mh = h - bar - top - gap;
  // library
  box(c, gap, top, side, mh, 14, '#121212');
  c.fillStyle = '#b3b3b3'; font(c, 24, 700); c.textAlign = 'left'; c.textBaseline = 'middle'; c.fillText('Your Library', gap + 22, top + 40);
  Object.entries(TRACKS).forEach(([id, t], i) => {
    const y = top + 84 + i * 98, on = id === s.track;
    if (on) box(c, gap + 8, y - 8, side - 16, 90, 10, '#232323');
    cover(c, id, gap + 18, y, 74, 0.08);
    font(c, 21, 600); c.fillStyle = on && s.playing ? '#1ed760' : '#fff'; c.fillText(t.title.split(' ')[0], gap + 106, y + 25); font(c, 18, 400); c.fillStyle = '#a7a7a7'; c.fillText(t.artist, gap + 106, y + 51);
  });
  // the page of the track
  const x = gap * 2 + side, pw = w - x - gap;
  c.save(); box(c, x, top, pw, mh, 14); c.clip();
  const page = (t, id, shift, alpha) => {
    c.save(); c.globalAlpha = alpha; c.translate(shift, 0);
    const g = c.createLinearGradient(0, top, 0, top + mh); g.addColorStop(0, t.color); g.addColorStop(0.62, t.deep); g.addColorStop(1, '#121212'); c.fillStyle = g; c.fillRect(x - 2, top, pw + 4, mh);
    const q = 372; c.shadowColor = 'rgba(0,0,0,.5)'; c.shadowBlur = 50; c.shadowOffsetY = 14; box(c, x + 44, top + 48, q, q, 12, '#000'); c.shadowColor = 'transparent';
    cover(c, id, x + 44, top + 48, q, 0.03);
    const tx = x + 44 + q + 40; c.textAlign = 'left'; c.textBaseline = 'alphabetic';
    font(c, 24, 600); c.fillStyle = 'rgba(255,255,255,.85)'; c.fillText('Song', tx, top + 190);
    let size = 92; font(c, size, 700, -0.045); const room = pw - (tx - x) - 26; const wide = c.measureText(t.title).width; if (wide > room) { size *= room / wide; font(c, size, 700, -0.045); }
    c.fillStyle = '#fff'; c.fillText(t.title, tx, top + 288);
    font(c, 30, 600); c.fillText(t.artist, tx, top + 344); const aw = c.measureText(t.artist).width; font(c, 26, 400); c.fillStyle = 'rgba(255,255,255,.7)'; c.fillText('  •  ' + t.length, tx + aw, top + 344);
    c.restore();
  };
  if (m < 1) page(O, s.before, way * ease * pw, 1);
  page(T, s.track, m < 1 ? -way * (1 - ease) * pw : 0, 1);
  // play button and a few rows
  const by = top + 500, press = s.press ?? 0;
  disc(c, x + 88, by, 46 * (1 - 0.1 * press), '#1ed760'); c.fillStyle = '#000'; icon[s.playing ? 'pause' : 'play'](c, x + 88 + (s.playing ? 0 : 3), by, 40 * (1 - 0.1 * press));
  c.fillStyle = 'rgba(255,255,255,.65)'; for (let i = 0; i < 3; i++) disc(c, x + 182 + i * 15, by, 4.6, 'rgba(255,255,255,.65)');
  c.strokeStyle = '#1ed760'; c.lineWidth = 4;
  if (s.playing) for (let i = 0; i < 4; i++) { const hgt = 10 + 34 * Math.abs(Math.sin(s.at * (7 + i * 2.3) + i * 1.7)) * (0.35 + 0.65 * (s.beat ?? 1)); box(c, x + 262 + i * 13, by + 22 - hgt, 8, hgt, 3, '#1ed760'); }
  c.restore();
  // the bar at the bottom
  const y = h - bar, cy = y + bar / 2;
  cover(c, s.track, 24, y + 22, 84, 0.07);
  c.textAlign = 'left'; c.textBaseline = 'alphabetic'; font(c, 23, 600); c.fillStyle = '#fff'; c.fillText(T.title, 126, cy - 4); font(c, 19, 400); c.fillStyle = '#b3b3b3'; c.fillText(T.artist, 126, cy + 24);
  const mid = w / 2; disc(c, mid, cy - 18, 28, '#fff'); c.fillStyle = '#000'; icon[s.playing ? 'pause' : 'play'](c, mid + (s.playing ? 0 : 2), cy - 18, 24);
  const lit = (k) => (m < 1 && way === k ? '#fff' : '#b3b3b3'); c.fillStyle = lit(1); icon.next(c, mid + 72, cy - 18, 30); c.fillStyle = lit(-1); icon.prev(c, mid - 72, cy - 18, 30);
  const lw = w * 0.36, done = clamp((s.at + 24) / 170); box(c, mid - lw / 2, cy + 32, lw, 7, 4, '#4d4d4d'); box(c, mid - lw / 2, cy + 32, lw * done, 7, 4, '#fff');
  const vw = 130, v = s.volume ?? 0.5, vx = w - vw - 40; box(c, vx, cy - 3, vw, 7, 4, '#4d4d4d'); box(c, vx, cy - 3, vw * v, 7, 4, s.loud ? '#1ed760' : '#fff'); if (s.loud) disc(c, vx + vw * v, cy, 11, '#fff');
  c.strokeStyle = '#b3b3b3'; c.lineWidth = 3.4; c.lineCap = 'round'; poly(c, [[vx - 50, cy - 6], [vx - 42, cy - 6], [vx - 32, cy - 15], [vx - 32, cy + 15], [vx - 42, cy + 6], [vx - 50, cy + 6]], '#b3b3b3'); c.beginPath(); c.arc(vx - 31, cy, 12, -0.9, 0.9); c.stroke();
  if (s.capsule) { c.save(); c.translate(0, -bar + 6); capsule(c, w, h, s.capsule); c.restore(); }
  if (s.cursor) arrow(c, s.cursor[0], s.cursor[1], 54, s.cursor[2] ?? 0);
}
/** Where the big play button is, for the cursor. */
export const PLAY = [12 * 2 + 236 + 88, 12 + 500];

/** Pages that a flick pushes up or down. state: {from, to, move, way: 1 up / -1 down} */
function pushed(c, w, h, { from, to, move = 1, way = 1 }, page) {
  const e = outCubic(move);
  if (move < 1) { c.save(); c.translate(0, -way * e * h); page(from); c.restore(); }
  c.save(); c.translate(0, move < 1 ? way * (1 - e) * h : 0); page(to); c.restore();
}

const STEPS = [['Mix', '500 g flour', '400 g water', '#f6d9a8'], ['Fold', 'Four times', 'Then let it rest', '#cfe3d4'], ['Press', 'Olive oil, salt', 'Rosemary', '#f5c4a1'], ['Bake', '220 \u00b0C', '25 minutes', '#f2a98c']];
/** The recipe. */
export function recipe(c, w, h, s) {
  pushed(c, w, h, s, (i) => {
    const [title, a, b, tint] = STEPS[i]; c.fillStyle = '#fdf7ec'; c.fillRect(0, 0, w, h + 2);
    const x = w * 0.46; c.fillStyle = tint; c.fillRect(x, 0, w - x, h + 2);
    c.textAlign = 'left'; c.textBaseline = 'alphabetic'; c.fillStyle = '#c9604a'; font(c, 46, 600); c.fillText(`Focaccia  ${i + 1}/4`, 66, 128);
    c.fillStyle = '#2b1d16'; font(c, 158, 700, -0.045); c.fillText(title, 58, 336); font(c, 54, 500); c.fillStyle = '#6b5648'; c.fillText(a, 66, 450); c.fillText(b, 66, 524);
    c.save(); c.translate(x + (w - x) / 2, h * 0.5); const R = 218;
    c.shadowColor = 'rgba(80,40,10,.28)'; c.shadowBlur = 40; c.shadowOffsetY = 18;
    if (i === 0) { // a bowl from the side, flour falling into it
      c.fillStyle = '#fffaf0'; c.beginPath(); c.moveTo(-R * 0.82, R * 0.12); c.bezierCurveTo(-R * 0.4, -R * 0.42, R * 0.4, -R * 0.42, R * 0.82, R * 0.12); c.fill();
      c.beginPath(); c.moveTo(-R, R * 0.08); c.lineTo(R, R * 0.08); c.bezierCurveTo(R * 0.94, R * 0.72, R * 0.5, R * 0.95, 0, R * 0.95); c.bezierCurveTo(-R * 0.5, R * 0.95, -R * 0.94, R * 0.72, -R, R * 0.08); c.fillStyle = '#d5634b'; c.fill(); c.shadowColor = 'transparent';
      box(c, -R * 1.05, R * 0.02, R * 2.1, R * 0.14, R * 0.07, '#e57a60'); poly(c, [[-R * 0.09, -R * 1.1], [R * 0.09, -R * 1.1], [R * 0.15, -R * 0.26], [-R * 0.15, -R * 0.26]], 'rgba(255,250,240,.95)');
      for (let k = 0; k < 14; k++) disc(c, ((k * 0.618) % 1 - 0.5) * R * 1.1, -R * (0.35 + ((k * 0.7548) % 1) * 0.6), 4 + (k % 3) * 3, '#fffaf0'); }
    if (i === 1) { box(c, -R, -R * 0.62, R * 2, R * 1.3, R * 0.5, '#f3deb8'); c.shadowColor = 'transparent'; box(c, -R, -R * 0.62, R * 1.12, R * 1.3, R * 0.48, '#fbeed3'); c.strokeStyle = '#c9604a'; c.lineWidth = 14; c.lineCap = 'round'; c.beginPath(); c.arc(R * 0.1, -R * 0.62, R * 0.52, -Math.PI * 0.95, -Math.PI * 0.12); c.stroke(); poly(c, [[-R * 0.52, -R * 0.68], [-R * 0.24, -R * 0.78], [-R * 0.44, -R * 0.42]], '#c9604a'); }
    if (i >= 2) { c.rotate(-0.12); box(c, -R * 1.02, -R * 0.78, R * 2.04, R * 1.56, 60, i === 3 ? '#c9762e' : '#eec98a'); c.shadowColor = 'transparent'; box(c, -R * 0.95, -R * 0.71, R * 1.9, R * 1.42, 50, i === 3 ? '#dd8f3f' : '#f6dba6');
      for (let k = 0; k < 26; k++) disc(c, ((k * 0.618) % 1 - 0.5) * R * 1.65, ((k * 0.7548) % 1 - 0.5) * R * 1.2, 13 + (k % 4) * 5, i === 3 ? (k % 2 ? '#c2702a' : '#f0b660') : (k % 2 ? '#e9c27d' : '#fbeac4'));
      for (let k = 0; k < 13; k++) { c.save(); c.translate(((k * 0.5698 + 0.2) % 1 - 0.5) * R * 1.6, ((k * 0.382 + 0.1) % 1 - 0.5) * R * 1.15); c.rotate(k * 1.9); box(c, -22, -4, 44, 8, 4, '#5f8a48'); c.restore(); } }
    c.restore();
  });
  if (s.capsule) capsule(c, w, h, s.capsule);
}

const whale = (c, x, y, s, fill, belly, flip = 1) => {
  c.save(); c.translate(x, y); c.scale(s * flip, s);
  c.beginPath(); c.moveTo(-1, 0.02); c.bezierCurveTo(-0.96, -0.2, -0.55, -0.27, -0.12, -0.23); c.bezierCurveTo(0.3, -0.19, 0.62, -0.09, 0.84, -0.06); c.bezierCurveTo(0.93, -0.12, 0.98, -0.24, 1.1, -0.29); c.bezierCurveTo(1.09, -0.16, 1.05, -0.06, 0.97, 0.0); c.bezierCurveTo(1.05, 0.05, 1.1, 0.13, 1.12, 0.24); c.bezierCurveTo(1.0, 0.2, 0.92, 0.1, 0.83, 0.03); c.bezierCurveTo(0.55, 0.12, 0.2, 0.22, -0.2, 0.22); c.bezierCurveTo(-0.62, 0.22, -0.98, 0.19, -1, 0.02); c.closePath(); c.fillStyle = fill; c.fill();
  c.save(); c.clip(); c.beginPath(); c.moveTo(-1.02, 0.05); c.bezierCurveTo(-0.75, 0.1, -0.3, 0.07, 0.1, 0.16); c.lineTo(0.1, 0.4); c.lineTo(-1.1, 0.4); c.fillStyle = belly; c.fill();
  c.strokeStyle = fill; c.lineWidth = 0.008; for (let i = 0; i < 7; i++) { c.beginPath(); c.moveTo(-0.97 + i * 0.015, 0.075 + i * 0.022); c.bezierCurveTo(-0.7, 0.115 + i * 0.022, -0.35, 0.1 + i * 0.022, 0.02, 0.16 + i * 0.022); c.stroke(); } c.restore();
  c.beginPath(); c.moveTo(-0.42, 0.13); c.bezierCurveTo(-0.36, 0.28, -0.22, 0.4, -0.06, 0.44); c.bezierCurveTo(-0.1, 0.3, -0.18, 0.18, -0.24, 0.12); c.closePath(); c.fillStyle = fill; c.fill();
  c.beginPath(); c.moveTo(0.44, -0.14); c.bezierCurveTo(0.5, -0.2, 0.57, -0.23, 0.63, -0.23); c.bezierCurveTo(0.6, -0.17, 0.6, -0.12, 0.61, -0.1); c.fill();
  disc(c, -0.7, -0.005, 0.017, '#fff'); disc(c, -0.704, -0.005, 0.011, '#07162e'); c.restore();
};
/** The slides of a talk. `t` moves them, `pulse` is the beat. */
export function slides(c, w, h, s) {
  const { t, pulse } = s;
  pushed(c, w, h, s, (i) => {
    const g = c.createLinearGradient(0, 0, 0, h), [a, b] = [['#0a8fd0', '#052a63'], ['#ff7a5c', '#d42a4d'], ['#7a3df0', '#2a0f78'], ['#ffc247', '#f5762e'], ['#1b0b45', '#0b0522']][i]; g.addColorStop(0, a); g.addColorStop(1, b); c.fillStyle = g; c.fillRect(0, 0, w, h + 2);
    c.textAlign = 'left'; c.textBaseline = 'alphabetic'; c.fillStyle = '#fff';
    if (i === 0) {
      for (let k = 0; k < 7; k++) { c.fillStyle = 'rgba(255,255,255,.055)'; const x = 160 + k * 230 + 30 * Math.sin(t * 0.6 + k); c.beginPath(); c.moveTo(x, 0); c.lineTo(x + 90, 0); c.lineTo(x - 130, h); c.lineTo(x - 330, h); c.fill(); }
      whale(c, w * 0.56 - (t % 60) * 5, h * 0.6 + 14 * Math.sin(t * 1.2), 640, '#0b3f7d', '#9fd4f2'); whale(c, w * 0.88 - (t % 60) * 5, h * 0.84 + 10 * Math.sin(t * 1.4 + 1), 190, '#0b3f7d', '#9fd4f2');
      for (let k = 0; k < 22; k++) disc(c, (k * 0.618 % 1) * w, h - ((t * 60 * (0.4 + k % 3 * 0.3) + k * 97) % (h + 40)), 4 + k % 4 * 2, 'rgba(255,255,255,.35)');
      c.fillStyle = '#fff'; font(c, 150, 700, -0.045); c.fillText('The blue whale', 90, 210);
    } else if (i === 1) {
      const k = 1 + 0.12 * pulse, x = w * 0.82, y = h * 0.3, r = 165 * k; c.beginPath(); c.moveTo(x, y + r * 0.95); c.bezierCurveTo(x - r * 1.5, y, x - r * 0.9, y - r * 1.05, x, y - r * 0.35); c.bezierCurveTo(x + r * 0.9, y - r * 1.05, x + r * 1.5, y, x, y + r * 0.95); c.fillStyle = '#fff'; c.fill();
      c.strokeStyle = '#d42a4d'; c.lineWidth = 16; c.lineJoin = c.lineCap = 'round'; c.beginPath(); [[-0.72, 0.05], [-0.34, 0.05], [-0.2, -0.3], [0.02, 0.42], [0.18, -0.12], [0.28, 0.05], [0.7, 0.05]].forEach(([u, v], n) => (n ? c.lineTo(x + u * r, y + v * r) : c.moveTo(x + u * r, y + v * r))); c.stroke();
      c.fillStyle = '#fff'; font(c, 440, 700, -0.05); c.fillText('2', w * 0.365, 420); font(c, 130, 700, -0.04); c.fillText('heartbeats', w * 0.375, 590); c.fillText('a minute', w * 0.375, 730);
    } else if (i === 2) {
      for (let k = 0; k < 46; k++) { const u = k / 45, a = 0.12 + 0.88 * Math.abs(Math.sin(u * 9 + t * 5) * Math.sin(u * 23 - t * 3.1)) * (0.45 + 0.55 * pulse), bh = a * 300 * Math.sin(Math.PI * (0.06 + 0.88 * u)) + 14; box(c, 92 + u * (w - 200), h * 0.72 - bh / 2, 17, bh, 9, `hsl(${265 + 75 * u}, 100%, ${74 + 8 * pulse}%)`); }
      c.fillStyle = '#fff'; font(c, 140, 700, -0.045); c.fillText('Heard', 300, 190); c.fillText('1,000 km away', 300, 335);
    } else if (i === 4) { // the drop: rings that leave the middle on every beat
      const colors = ['#ff4f8a', '#ffb52e', '#3fd0ff', '#8a55ff', '#7ee6bd'];
      for (let k = 9; k >= 0; k--) { const r = (k + 1 - (s.beat % 1)) * 128; if (r <= 0) continue; disc(c, w / 2, h / 2, r, colors[(((k + Math.floor(s.beat)) % 5) + 5) % 5]); disc(c, w / 2, h / 2, Math.max(0, r - 62), '#160a3a'); }
      disc(c, w / 2, h / 2, 44 + 46 * pulse, '#fff');
    } else {
      font(c, 250, 700, -0.05); c.fillText('Questions?', 90, 400); whale(c, w * 0.66, h * 0.83 + 12 * Math.sin(t * 1.5), 420, '#8a2f1c', '#ffe2b0'); c.fillStyle = '#c24a22'; c.beginPath(); c.moveTo(0, h); for (let x = 0; x <= w; x += 20) c.lineTo(x, h * 0.9 + 14 * Math.sin(x / 90 + t * 2)); c.lineTo(w, h + 4); c.lineTo(0, h + 4); c.fill();
    }
  });
}
