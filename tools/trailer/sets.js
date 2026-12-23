// The places.
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { sculpt, egg, rod, slab, join } from './sculpt.js';
import { clay } from './clay.js';
import { renderer } from './engine.js';

export const put = (parent, geometry, material, at = [0, 0, 0], turn = [0, 0, 0], shadow = true) => {
  const m = new THREE.Mesh(geometry, material); m.position.set(...at); m.rotation.set(...turn); m.castShadow = m.receiveShadow = shadow; parent.add(m); return m;
};
export const block = (w, h, d, r = 0.03, s = 4) => new RoundedBoxGeometry(w, h, d, s, Math.min(r, w / 2.01, h / 2.01, d / 2.01));
export const tube = (r1, r2, h, n = 40) => new THREE.CylinderGeometry(r1, r2, h, n);

/** Reflections for a set: a dark room with a few coloured panels. */
export function reflections(scene, panels, strength = 0.35, base = '#0b0d12') {
  const room = new THREE.Scene(); room.background = new THREE.Color(base);
  for (const { color, power, at, size } of panels) { const m = new THREE.Mesh(new THREE.PlaneGeometry(...size), new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(power), side: THREE.DoubleSide })); m.position.set(...at); m.lookAt(0, 0, 0); room.add(m); }
  const maker = new THREE.PMREMGenerator(renderer);
  scene.environment = maker.fromScene(room, 0.03).texture; scene.environmentIntensity = strength;
}

export function laptop(screen, { w = 0.74, h = 0.4625, open = 1.86, shell = '#aeb4bb' } = {}) {
  const g = new THREE.Group(), body = clay(shell, { rough: 0.35, metal: 0.7, fuzz: 0, env: 2 }), dark = clay('#15171a', { rough: 0.6, fuzz: 0 });
  put(g, block(w + 0.05, 0.022, 0.5, 0.011), body, [0, 0.011, 0.25]);
  const keys = new THREE.InstancedMesh(block(0.043, 0.006, 0.04, 0.003, 2), dark, 13 * 5), M = new THREE.Matrix4();
  for (let i = 0; i < 65; i++) keys.setMatrixAt(i, M.makeTranslation(-0.3 + (i % 13) * 0.05, 0.024, 0.07 + Math.floor(i / 13) * 0.047));
  g.add(keys); put(g, block(0.22, 0.002, 0.13, 0.001, 1), clay('#8f959c', { rough: 0.3, metal: 0.6, fuzz: 0 }), [0, 0.0225, 0.4], [0, 0, 0], false);
  const lid = new THREE.Group(); lid.position.set(0, 0.022, 0.004); lid.rotation.x = open - Math.PI; g.add(lid);
  // the lid is modelled standing up, looking to +z
  lid.rotation.x = -(open - Math.PI / 2);
  put(lid, block(w + 0.05, h + 0.055, 0.016, 0.02), body, [0, h / 2 + 0.03, -0.009]);
  put(lid, block(w + 0.036, h + 0.041, 0.004, 0.016), dark, [0, h / 2 + 0.03, 0.0006], [0, 0, 0], false);
  const glass = put(lid, new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: screen.texture }), [0, h / 2 + 0.028, 0.0032], [0, 0, 0], false);
  put(lid, new THREE.CircleGeometry(0.005, 20), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.6, 3.0, 1.8) }), [0, h + 0.04, 0.0034], [0, 0, 0], false);
  return Object.assign(g, { glass, lid });
}

/** Snow, falling the same way each time. */
export function snow(n, size, at, r = 0.014) {
  const m = new THREE.InstancedMesh(new THREE.SphereGeometry(r, 10, 8), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.72, 0.84, 1.0) }), n), M = new THREE.Matrix4();
  m.frustumCulled = false; m.position.set(...at);
  const at0 = Array.from({ length: n }, (_, i) => [(i * 0.6180339) % 1, (i * 0.7548776) % 1, (i * 0.5698402) % 1, 0.6 + ((i * 0.381966) % 1) * 0.8]);
  m.userData.fall = (t) => {
    at0.forEach(([a, b, c, s], i) => { const y = ((b - t * 0.16 * s) % 1 + 1) % 1; M.makeScale(s, s, s).setPosition((a - 0.5 + 0.03 * Math.sin(t * 0.9 * s + i)) * size[0], (y - 0.5) * size[1], (c - 0.5) * size[2]); m.setMatrixAt(i, M); });
    m.instanceMatrix.needsUpdate = true;
  };
  return m;
}

const planks = (parent, w, d, at, color, n) => { for (let i = 0; i < n; i++) put(parent, block(w / n - 0.006, 0.05, d, 0.006, 2), clay(new THREE.Color(color).offsetHSL(0, 0, (((i * 37) % 11) / 11 - 0.5) * 0.03), { rough: 0.55, wood: 3.2, fuzz: 0.05 }), [at[0] - w / 2 + (i + 0.5) * w / n, at[1] - 0.025, at[2]]); };

/** The cold room: the hero sits at the origin and looks to +z, where the laptop is. */
export function room() {
  const g = new THREE.Group(), wall = clay('#35566b', { rough: 0.95, fuzz: 0.1, grain: 0.05, scale: 26 });
  planks(g, 7.2, 8, [0, 0, 1.4], '#6b4a36', 24);
  const rug = put(g, block(3.1, 0.03, 2.3, 0.015), clay('#c9604a', { rough: 1, fuzz: 0.9, grain: 0.6, scale: 90 }), [0, 0.012, 0.75]);
  put(g, block(2.75, 0.03, 1.95, 0.014), clay('#e8c8a4', { rough: 1, fuzz: 0.9, grain: 0.6, scale: 90 }), [0, 0.016, 0.75]); void rug;
  // behind the hero: the wall with the window
  const back = new THREE.Group(); back.position.z = -1.55; g.add(back);
  const [wx, wy, ww, wh] = [0.62, 1.72, 1.7, 1.55];
  put(back, block(7.2, wy - wh / 2, 0.12, 0.005, 1), wall, [0, (wy - wh / 2) / 2, 0]); put(back, block(7.2, 1.6, 0.12, 0.005, 1), wall, [0, wy + wh / 2 + 0.8, 0]);
  put(back, block(3.6 + wx - ww / 2, wh + 0.02, 0.12, 0.005, 1), wall, [(-3.6 + wx - ww / 2) / 2, wy, 0]); put(back, block(3.6 - wx - ww / 2, wh + 0.02, 0.12, 0.005, 1), wall, [(3.6 + wx + ww / 2) / 2, wy, 0]);
  const frame = clay('#efe7da', { rough: 0.6, fuzz: 0.15 });
  for (const s of [-1, 1]) { put(back, block(0.07, wh + 0.12, 0.17, 0.014), frame, [wx + s * ww / 2, wy, 0.02]); put(back, block(ww + 0.12, 0.07, 0.17, 0.014), frame, [wx, wy + s * wh / 2, 0.02]); }
  put(back, block(0.045, wh, 0.07, 0.01), frame, [wx, wy, -0.01]); put(back, block(ww, 0.045, 0.07, 0.01), frame, [wx, wy + 0.12, -0.01]);
  put(back, block(ww + 0.3, 0.05, 0.3, 0.015), frame, [wx, wy - wh / 2 - 0.045, 0.09]);
  const pile = sculpt((p) => { let d = egg(p, 0, -0.03, 0, 0.42, 0.10, 0.09); for (let i = 0; i < 6; i++) d = join(d, egg(p, -0.62 + i * 0.25, -0.03, 0, 0.2, 0.05 + 0.035 * Math.sin(i * 2.3 + 1), 0.08), 0.06); return d; }, { from: [-0.86, -0.08, -0.12], to: [0.9, 0.12, 0.12], cell: 0.018 });
  put(back, pile, clay('#f4f8ff', { rough: 0.9, fuzz: 0.5 }), [wx, wy - wh / 2 + 0.05, -0.12]);
  // the night outside
  const sky = document.createElement('canvas'); sky.width = 256; sky.height = 256; const c = sky.getContext('2d'), k = c.createLinearGradient(0, 0, 0, 256);
  k.addColorStop(0, '#0c1c3c'); k.addColorStop(0.55, '#2d5287'); k.addColorStop(0.75, '#6f9ccc'); k.addColorStop(1, '#c4dcf2'); c.fillStyle = k; c.fillRect(0, 0, 256, 256);
  c.fillStyle = '#dcebf8'; c.beginPath(); c.moveTo(0, 256); for (let i = 0; i <= 256; i += 4) c.lineTo(i, 206 + 10 * Math.sin(i / 31) + 5 * Math.sin(i / 11 + 1)); c.lineTo(256, 256); c.fill();
  for (const [x, y, s] of [[40, 208, 34], [66, 214, 24], [206, 206, 40], [232, 212, 26], [178, 214, 20]]) for (let i = 0; i < 4; i++) { c.fillStyle = ['#2c5470', '#34607d', '#3d6d8b', '#4b7c9a'][i]; c.beginPath(); const q = s * (1 - i * 0.2), yy = y - i * s * 0.34; c.moveTo(x - q / 2, yy); c.lineTo(x, yy - q * 0.8); c.lineTo(x + q / 2, yy); c.fill(); }
  const tex = new THREE.CanvasTexture(sky); tex.colorSpace = THREE.SRGBColorSpace;
  put(back, new THREE.PlaneGeometry(3.4, 2.7), new THREE.MeshBasicMaterial({ map: tex }), [wx, wy + 0.1, -1.1], [0, 0, 0], false);
  const flakes = snow(210, [2.6, 2.4, 0.8], [wx, wy, -0.55]); back.add(flakes);
  const cloth = clay('#b8493c', { rough: 0.95, fuzz: 0.6, weave: 0.12, scale: 40 });
  for (const s of [-1, 1]) {
    const curtain = new THREE.PlaneGeometry(0.62, 2.35, 60, 8), q = curtain.attributes.position;
    for (let i = 0; i < q.count; i++) { const x = q.getX(i), y = q.getY(i); q.setZ(i, 0.045 * Math.sin(x * 46 + 0.6 * Math.sin(y * 2)) * (0.75 - y * 0.2)); q.setX(i, x * (1 + 0.1 * (1 - y))); } curtain.computeVertexNormals(); cloth.side = THREE.DoubleSide;
    put(back, curtain, cloth, [wx + s * (ww / 2 + 0.24), 1.62, 0.22]);
  }
  put(back, tube(0.018, 0.018, 3.1), clay('#c99a55', { rough: 0.3, metal: 0.8, fuzz: 0 }), [wx, 2.82, 0.22], [0, 0, Math.PI / 2]);
  for (const [x, y, w, h, a, b] of [[-1.5, 1.95, 0.52, 0.66, '#e9b04c', '#355c5d'], [-2.12, 1.72, 0.4, 0.4, '#d5634b', '#f3e2c6'], [-2.12, 2.26, 0.34, 0.44, '#7fb3ad', '#2c3e50']]) {
    put(back, block(w, h, 0.04, 0.008), clay('#f3ece0', { rough: 0.6 }), [x, y, 0.08]); put(back, block(w - 0.09, h - 0.09, 0.012, 0.004), clay(b, {}), [x, y, 0.1]); put(back, new THREE.CircleGeometry(Math.min(w, h) * 0.24, 40), clay(a, {}), [x, y - 0.03, 0.108], [0, 0, 0], false);
  }
  // the sofa
  const sofa = new THREE.Group(), felt = clay('#3b7f83', { rough: 1, fuzz: 0.8, grain: 0.35, scale: 80 }); g.add(sofa);
  put(sofa, block(2.25, 0.26, 0.98, 0.1, 6), felt, [0, 0.2, 0.02]); for (const s of [-1, 1]) put(sofa, block(0.98, 0.2, 0.86, 0.085, 6), felt, [s * 0.5, 0.36, 0.09]);
  for (const s of [-1, 1]) put(sofa, block(1.0, 0.66, 0.27, 0.12, 6), felt, [s * 0.5, 0.74, -0.37], [-0.13, 0, 0]);
  for (const s of [-1, 1]) put(sofa, block(0.25, 0.52, 1.02, 0.11, 6), felt, [s * 1.16, 0.4, 0.03]);
  for (const x of [-1.05, 1.05]) for (const z of [-0.35, 0.4]) put(sofa, tube(0.03, 0.02, 0.12), clay('#7a5134', { rough: 0.5 }), [x, 0.05, z]);
  put(sofa, block(0.44, 0.42, 0.17, 0.08, 6), clay('#e6d6bd', { rough: 1, fuzz: 0.7, weave: 0.16, scale: 40 }), [0.83, 0.66, -0.08], [-0.25, -0.25, 0.12]);
  // a lamp in the corner
  const lamp = new THREE.Group(); lamp.position.set(-1.78, 0, -0.78); g.add(lamp);
  put(lamp, tube(0.17, 0.18, 0.035), clay('#c99a55', { rough: 0.35, metal: 0.8, fuzz: 0 }), [0, 0.02, 0]); put(lamp, tube(0.013, 0.013, 1.55, 16), clay('#c99a55', { rough: 0.35, metal: 0.8, fuzz: 0 }), [0, 0.8, 0]);
  const shade = put(lamp, new THREE.CylinderGeometry(0.17, 0.26, 0.32, 48, 1, true), new THREE.MeshStandardMaterial({ color: '#ffdca6', emissive: '#ffb35c', emissiveIntensity: 1.4, side: THREE.DoubleSide, roughness: 1 }), [0, 1.62, 0]); shade.castShadow = false;
  const bulb = new THREE.PointLight('#ffae5e', 5, 5, 2); bulb.position.set(0, 1.55, 0); lamp.add(bulb);
  // the far side: the table with the laptop, and a shelf
  const far = new THREE.Group(); far.position.set(0, 0, 2.62); g.add(far);
  const oak = clay('#b98253', { rough: 0.5, wood: 3.4, fuzz: 0.08 });
  put(far, block(2.0, 0.055, 0.86, 0.02), oak, [0, 0.665, 0]); for (const x of [-0.88, 0.88]) for (const z of [-0.33, 0.33]) put(far, tube(0.034, 0.02, 0.64), oak, [x, 0.33, z]);
  const mug = new THREE.Group(); mug.position.set(0.68, 0.692, -0.12); far.add(mug); const glaze = clay('#d5634b', { rough: 0.25, fuzz: 0 });
  put(mug, tube(0.05, 0.045, 0.11), glaze, [0, 0.055, 0]); put(mug, tube(0.043, 0.043, 0.002), clay('#4a2a1a', { rough: 0.2, fuzz: 0 }), [0, 0.111, 0]); put(mug, new THREE.TorusGeometry(0.032, 0.009, 12, 28), glaze, [0.06, 0.055, 0]);
  // a small lamp, a plant and a picture, so that the far side is somewhere one would like to be
  const small = new THREE.Group(); small.position.set(0.82, 0.692, 0.16); far.add(small);
  put(small, tube(0.075, 0.085, 0.16, 32), clay('#d5634b', { rough: 0.3, fuzz: 0 }), [0, 0.08, 0]);
  put(small, new THREE.CylinderGeometry(0.1, 0.165, 0.2, 40, 1, true), new THREE.MeshStandardMaterial({ color: '#ffdca6', emissive: '#ffae55', emissiveIntensity: 1.5, side: THREE.DoubleSide, roughness: 1 }), [0, 0.31, 0]).castShadow = false;
  const pot = new THREE.Group(); pot.position.set(-1.5, 0, 0.75); far.add(pot); put(pot, tube(0.2, 0.15, 0.36), clay('#e6d6bd', { rough: 0.8 }), [0, 0.18, 0]);
  const leaf = sculpt((p) => { const y = p[1], bend = 0.16 * y * y; return egg(p, bend, 0.42, 0, 0.085 * Math.sin(Math.min(1, Math.max(0.05, y / 0.9)) * 3) + 0.012, 0.44, 0.014); }, { from: [-0.14, -0.06, -0.05], to: [0.32, 0.92, 0.05], cell: 0.016 });
  for (let i = 0; i < 11; i++) { const l = put(pot, leaf, clay(i % 2 ? '#3f7d58' : '#54996a', { rough: 0.6, fuzz: 0.3 }), [0, 0.3, 0], [0, i * 2.4, 0.12 + (i % 3) * 0.13]); l.scale.setScalar(0.75 + (i % 4) * 0.13); }
  // the mouse, out of reach
  const mouse = sculpt((p) => { const d = join(egg(p, 0, 0.0, 0, 0.05, 0.036, 0.078), slab(p, 0, -0.012, 0, 0.044, 0.02, 0.07, 0.02), 0.02); return Math.max(d, -p[1] - 0.012) - 0.018 * 0 + 0.006 * Math.exp(-((p[0] / 0.0035) ** 2)) * (p[2] < -0.005 && p[1] > 0.008 ? 1 : 0); }, { from: [-0.07, -0.02, -0.1], to: [0.07, 0.06, 0.1], cell: 0.005 });
  put(far, mouse, clay('#f2f3f5', { rough: 0.3, fuzz: 0.05, env: 1.6 }), [-0.62, 0.706, -0.14], [0, 0.2, 0]);
  const farWall = new THREE.Group(); farWall.position.z = 1.5; far.add(farWall);
  put(farWall, block(7.2, 3.4, 0.1, 0.005, 1), clay('#5b6a68', { rough: 0.95, fuzz: 0.1 }), [0, 1.7, 0.1]);
  const shelf = clay('#8c5d3c', { rough: 0.6, wood: 3 }), books = ['#d5634b', '#e9b04c', '#7fb3ad', '#f1e4cf', '#476a9a', '#a94b5c', '#355c5d'];
  for (const y of [1.55, 2.05, 2.55]) { put(farWall, block(2.9, 0.04, 0.26, 0.01), shelf, [0, y, -0.1]); let x = -1.36, i = Math.round(y * 10); while (x < 1.3) { i++; const w = 0.035 + ((i * 7) % 5) * 0.011, h = 0.24 + ((i * 13) % 7) * 0.018; if ((i * 5) % 11 > 1) put(farWall, block(w, h, 0.17, 0.006, 2), clay(books[(i * 3) % 7], { rough: 0.8 }), [x + w / 2, y + 0.02 + h / 2, -0.09], [0, 0, (i * 5) % 11 === 2 ? 0.16 : 0]); x += w + 0.004 + ((i * 5) % 11 <= 1 ? 0.13 : 0); } }
  return Object.assign(g, { back, far, farWall, flakes, bulb, shade, sofa });
}

/** The kitchen: the baker stands at the origin, the counter runs in front, the laptop stands to the right. */
export function kitchen() {
  const g = new THREE.Group();
  const plaster = clay('#f2b48c', { rough: 0.95, fuzz: 0.1, grain: 0.05, scale: 22 }), tileA = clay('#fbeedd', { rough: 0.22, fuzz: 0, env: 1.2 }), tileB = clay('#8fc4b7', { rough: 0.22, fuzz: 0, env: 1.2 });
  const back = new THREE.Group(); back.position.z = -1.35; g.add(back);
  put(back, block(16, 3.6, 0.1, 0.005, 1), plaster, [0, 1.8, -0.06]);
  const tile = block(0.205, 0.105, 0.03, 0.008, 2), M = new THREE.Matrix4();
  for (const [m, odd] of [[tileA, 0], [tileB, 1]]) { const at = []; for (let r = 0; r < 7; r++) for (let i = 0; i < 70; i++) if (((i * 7 + r * 13) % 9 === 0 ? 1 : 0) === odd) at.push([(i - 43) * 0.213 + (r % 2) * 0.106, 0.98 + r * 0.113]); const t = new THREE.InstancedMesh(tile, m, at.length); at.forEach(([x, y], i) => t.setMatrixAt(i, M.makeTranslation(x, y, 0))); t.receiveShadow = true; back.add(t); }
  const oak = clay('#c08a58', { rough: 0.5, wood: 3.2, fuzz: 0.08 });
  put(back, block(16, 0.06, 0.55, 0.02), oak, [0, 0.9, 0.24]); put(back, block(16, 0.86, 0.5, 0.01), clay('#3f7d78', { rough: 0.7, fuzz: 0.1 }), [0, 0.44, 0.22]);
  for (let i = -9; i <= 5; i++) { put(back, block(0.62, 0.7, 0.03, 0.02), clay('#4a8c86', { rough: 0.65, fuzz: 0.1 }), [i * 0.68, 0.45, 0.475]); put(back, tube(0.012, 0.012, 0.12, 14), clay('#d9a55a', { rough: 0.3, metal: 0.9, fuzz: 0, env: 2 }), [i * 0.68, 0.72, 0.505], [0, 0, Math.PI / 2]); }
  put(back, block(3.0, 0.05, 0.3, 0.015), oak, [0.5, 2.02, 0.14]);
  const jars = [['#e8c06a', 0.1, 0.2], ['#f4ead8', 0.085, 0.16], ['#b5563c', 0.095, 0.22], ['#7a9d5c', 0.08, 0.15], ['#f4ead8', 0.11, 0.25], ['#d98e4a', 0.085, 0.18]];
  jars.forEach(([c, r, h], i) => { const x = -0.8 + i * 0.29; put(back, tube(r, r, h, 32), clay(c, { rough: 0.35, fuzz: 0.1, env: 1.3 }), [x, 2.05 + h / 2, 0.14]); put(back, tube(r * 0.86, r * 0.86, 0.035, 32), oak, [x, 2.06 + h, 0.14]); });
  put(back, sculpt((p) => { let d = 9; for (let i = 0; i < 12; i++) { const a = i * 2.4, l = 0.1 + (i % 3) * 0.05; d = Math.min(d, egg(p, Math.cos(a) * l, 0.1 + (i % 4) * 0.055, Math.sin(a) * l * 0.7, 0.07, 0.026, 0.045)); } return join(d, rod(p, [0, -0.02, 0], [0, 0.2, 0], 0.02), 0.03); }, { from: [-0.34, -0.06, -0.24], to: [0.34, 0.36, 0.24], cell: 0.013 }), clay('#5f9a55', { rough: 0.7, fuzz: 0.4 }), [1.42, 2.24, 0.15]);
  put(back, tube(0.1, 0.075, 0.15), clay('#d5634b', { rough: 0.8 }), [1.42, 2.12, 0.15]);
  // pans on a rail
  const copper = clay('#d4814f', { rough: 0.22, metal: 0.95, fuzz: 0, env: 2.4 });
  put(back, tube(0.012, 0.012, 1.7, 16), clay('#d9a55a', { rough: 0.3, metal: 0.9, fuzz: 0, env: 2 }), [-1.75, 1.92, 0.08], [0, 0, Math.PI / 2]);
  [[-2.3, 0.15], [-1.9, 0.12], [-1.55, 0.17], [-1.15, 0.11]].forEach(([x, r]) => { put(back, new THREE.CylinderGeometry(r, r * 0.92, 0.06, 40), copper, [x, 1.92 - 0.24 - r, 0.07], [Math.PI / 2, 0, 0]); put(back, block(0.026, 0.26, 0.012, 0.005, 2), copper, [x, 1.8, 0.07]); });
  // the oven, warm
  put(back, block(0.94, 0.84, 0.56, 0.04), clay('#f6efe2', { rough: 0.3, fuzz: 0, env: 1.3 }), [2.15, 0.45, 0.27]); put(back, block(0.66, 0.4, 0.02, 0.03), new THREE.MeshStandardMaterial({ color: '#2a0f06', emissive: '#ff7a2a', emissiveIntensity: 1.1, roughness: 0.2 }), [2.15, 0.42, 0.555]);
  // the counter in front
  const counter = new THREE.Group(); counter.position.set(0.55, 0, 0.62); g.add(counter);
  put(counter, block(3.9, 0.075, 0.98, 0.025), oak, [0, 0.8, 0]); put(counter, block(3.7, 0.76, 0.8, 0.01), clay('#3f7d78', { rough: 0.7, fuzz: 0.1 }), [0, 0.38, -0.02]);
  for (let i = -3; i <= 3; i++) put(counter, block(0.5, 0.62, 0.03, 0.02), clay('#4a8c86', { rough: 0.65, fuzz: 0.1 }), [i * 0.53, 0.4, 0.39]);
  // flour on the wood
  const dust = document.createElement('canvas'); dust.width = dust.height = 512; const c = dust.getContext('2d');
  for (let i = 0; i < 900; i++) { const a = i * 2.39996, r = 235 * Math.pow((i * 0.754877) % 1, 0.8), q = 4 + ((i * 0.5698) % 1) * 26 * (1 - r / 300); c.fillStyle = `rgba(255,252,244,${0.05 + 0.10 * ((i * 0.317) % 1)})`; c.beginPath(); c.arc(256 + Math.cos(a) * r, 256 + Math.sin(a) * r * 0.9, q, 0, 7); c.fill(); }
  const tex = new THREE.CanvasTexture(dust); tex.colorSpace = THREE.SRGBColorSpace;
  put(counter, new THREE.PlaneGeometry(1.25, 0.86), new THREE.MeshStandardMaterial({ map: tex, transparent: true, roughness: 1, polygonOffset: true, polygonOffsetFactor: -2 }), [-0.5, 0.8385, 0.0], [-Math.PI / 2, 0, 0], false).receiveShadow = true;
  const dough = put(counter, sculpt((p) => join(join(egg(p, 0, 0.05, 0, 0.185, 0.095, 0.15), egg(p, 0.07, 0.085, 0.02, 0.1, 0.07, 0.09), 0.06), egg(p, -0.08, 0.08, 0.01, 0.09, 0.065, 0.09), 0.05), { from: [-0.22, -0.03, -0.19], to: [0.22, 0.19, 0.19], cell: 0.012 }), clay('#f7e6c6', { rough: 0.7, fuzz: 0.4, skin: 0.25, grain: 0.12, scale: 30 }), [-0.5, 0.84, 0.02]);
  const pin = new THREE.Group(); pin.position.set(-1.18, 0.88, 0.3); pin.rotation.y = 0.5; counter.add(pin); put(pin, tube(0.04, 0.04, 0.4), clay('#e0b27a', { rough: 0.5, wood: 5 }), [0, 0, 0], [0, 0, Math.PI / 2]); for (const s of [-1, 1]) put(pin, new THREE.CapsuleGeometry(0.018, 0.075, 8, 16), clay('#b5563c', { rough: 0.5 }), [s * 0.25, 0, 0], [0, 0, Math.PI / 2]);
  const bowl = put(counter, new THREE.LatheGeometry([[0.001, 0.004], [0.07, 0.004], [0.13, 0.05], [0.158, 0.13], [0.152, 0.134], [0.12, 0.06], [0.06, 0.018], [0.001, 0.016]].map(([a, b]) => new THREE.Vector2(a, b)), 48), clay('#d5634b', { rough: 0.25, fuzz: 0, env: 1.4, side: THREE.DoubleSide }), [-1.22, 0.838, -0.18]); void bowl;
  put(counter, new THREE.SphereGeometry(1, 32, 20), clay('#fffaf0', { rough: 1, fuzz: 0.5 }), [-1.22, 0.925, -0.18]).scale.set(0.125, 0.04, 0.125);
  for (const [x, z, q] of [[-0.02, 0.33, 0.3], [0.08, 0.37, -0.4], [0.05, 0.27, 1.1]]) { const e = put(counter, new THREE.SphereGeometry(1, 28, 20), clay('#f0c9a2', { rough: 0.45, fuzz: 0.1 }), [x, 0.866, z], [0, q, 0]); e.scale.set(0.038, 0.029, 0.029); }
  return Object.assign(g, { counter, dough, back });
}

/** Flour in the air: puffs that fly from a point. */
export function puff(n = 90, r = 0.012, color = '#fffaf0', bright = false) {
  const m = new THREE.InstancedMesh(new THREE.SphereGeometry(1, 8, 6), bright ? new THREE.MeshBasicMaterial({ color }) : clay(color, { rough: 1, fuzz: 0.3 }), n), M = new THREE.Matrix4();
  m.frustumCulled = false; m.castShadow = false;
  const seeds = Array.from({ length: n }, (_, i) => [(i * 0.6180339) % 1, (i * 0.7548776) % 1, (i * 0.5698402) % 1]);
  /** age in seconds since the puff, from where, in which direction */
  m.userData.burst = (age, from, way, spread = 1) => {
    m.visible = age >= 0 && age < 1.5; if (!m.visible) return;
    seeds.forEach(([a, b, c], i) => { const k = 1 - Math.exp(-age * (4 + 3 * a)), an = b * 6.283, q = (0.05 + 0.2 * c) * k * spread, s = r * (0.25 + a * a) * Math.max(0, 1 - age / (0.7 + 0.8 * c)) * Math.min(1, age * 25);
      M.makeScale(s, s, s).setPosition(from.x + way.x * k * (0.15 + 0.5 * a) + Math.cos(an) * q, from.y + way.y * k * (0.15 + 0.5 * a) + Math.sin(an) * q - 0.35 * age * age * a, from.z + way.z * k * a + Math.sin(an * 2.3) * q); m.setMatrixAt(i, M); });
    m.instanceMatrix.needsUpdate = true;
  };
  return m;
}

/** The stage: a wall of light, beams, a floor that mirrors it. */
export function stage(screen) {
  const g = new THREE.Group(), W = 5.6, H = 3.15, z = -1.9;
  const light = new THREE.MeshBasicMaterial({ map: screen.texture });
  const wall = put(g, new THREE.PlaneGeometry(W, H), light, [0, 0.42 + H / 2, z], [0, 0, 0], false);
  put(g, block(W + 0.12, H + 0.12, 0.1, 0.03), clay('#0b0d16', { rough: 0.5 }), [0, 0.42 + H / 2, z - 0.06]);
  const mirror = put(g, new THREE.PlaneGeometry(W, H), light, [0, -0.42 - H / 2, z], [0, 0, 0], false); mirror.scale.y = -1; mirror.material = light.clone(); mirror.material.side = THREE.DoubleSide;
  const floor = new THREE.MeshStandardMaterial({ color: '#141830', roughness: 0.35, metalness: 0.2, transparent: true, opacity: 0.86, envMapIntensity: 0.6 });
  put(g, new THREE.PlaneGeometry(16, 4.6), floor, [0, 0, -0.3], [-Math.PI / 2, 0, 0], false).receiveShadow = true;
  put(g, block(16, 0.7, 0.1, 0.02), clay('#0c0e1a', { rough: 0.6 }), [0, -0.36, 2.0]);
  put(g, new THREE.PlaneGeometry(16, 0.022), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.55, 1.2, 1.9) }), [0, -0.03, 2.052], [0, 0, 0], false);
  put(g, new THREE.PlaneGeometry(24, 12), clay('#070913', { rough: 1, fuzz: 0 }), [0, 3, -3], [0, 0, 0], false);
  // beams
  const beams = [];
  const shader = { transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, uniforms: { color: { value: new THREE.Color('#7fb4ff') }, k: { value: 0.2 } },
    vertexShader: 'varying float h; varying vec3 n, v; void main(){ h = uv.y; vec4 p = modelViewMatrix * vec4(position, 1.0); v = normalize(-p.xyz); n = normalize(normalMatrix * normal); gl_Position = projectionMatrix * p; }',
    fragmentShader: 'varying float h; varying vec3 n, v; uniform vec3 color; uniform float k; void main(){ float e = pow(abs(dot(normalize(n), normalize(v))), 1.6); gl_FragColor = vec4(color * k * e * pow(h, 1.7), 1.0); }' };
  for (let i = 0; i < 8; i++) {
    const m = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.55, 5.2, 32, 1, true), new THREE.ShaderMaterial({ ...shader, uniforms: THREE.UniformsUtils.clone(shader.uniforms) })); m.geometry.translate(0, -2.6, 0);
    m.position.set((i - 3.5) * 0.95, 4.35, -1.2 + (i % 2) * 0.9); g.add(m); beams.push(m);
    const can = put(g, tube(0.07, 0.1, 0.2, 20), clay('#14161f', { rough: 0.5 }), [m.position.x, 4.42, m.position.z]); void can;
  }
  put(g, tube(0.03, 0.03, 9, 12), clay('#1b1e29', { rough: 0.4, metal: 0.7, fuzz: 0 }), [0, 4.55, -0.75], [0, 0, Math.PI / 2]);
  return Object.assign(g, { wall, beams, light, mirror });
}
