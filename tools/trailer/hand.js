// A hand around the 21 points that Gestura itself knows for each pose (src/gestura/ui/assets/hands.json).
import * as THREE from 'three';
import { sculpt, rod, ball, join, blend, rgb } from './sculpt.js';
import { clay } from './clay.js';

const shapes = await (await fetch('/hands.json')).json();
const FINGERS = [
  [[1, 2, 0.195, 0.17], [2, 3, 0.165, 0.152], [3, 4, 0.15, 0.13]],
  [[5, 6, 0.152, 0.138], [6, 7, 0.136, 0.126], [7, 8, 0.124, 0.112]],
  [[9, 10, 0.155, 0.142], [10, 11, 0.14, 0.13], [11, 12, 0.128, 0.115]],
  [[13, 14, 0.15, 0.136], [14, 15, 0.134, 0.124], [15, 16, 0.122, 0.11]],
  [[17, 18, 0.13, 0.118], [18, 19, 0.116, 0.108], [19, 20, 0.106, 0.096]],
];
const PALM = [[0, 5, 0.2, 0.165], [0, 9, 0.21, 0.17], [0, 13, 0.21, 0.165], [0, 17, 0.2, 0.145], [5, 17, 0.15, 0.135], [0, 1, 0.2, 0.2], [1, 5, 0.165, 0.14]];

/** Which pose at which time: `track` is [[time, pose], ...]; it bends from one into the next. */
export function posed(track, t, bend = 0.2) {
  let i = 0;
  while (i + 1 < track.length && track[i + 1][0] <= t) i++;
  const k = i ? Math.min(1, (t - track[i][0]) / bend) : 1;
  return [track[Math.max(0, i - 1)][1], track[i][1], k * k * (3 - 2 * k)];
}

export class Hand {
  /** @param side 'right' or 'left'; it looks towards +z with its palm, the fingers up. `flour` whitens it. */
  constructor({ side = 'right', skin = '#c98d63', flour = 0, size = 0.115, cell = 0.036, material } = {}) {
    this.flip = side === 'right' ? -1 : 1;
    this.cell = cell;
    this.skin = rgb(skin); this.blush = blend(rgb(skin), rgb('#d2553f'), 0.34); this.flour = flour;
    this.geometry = new THREE.BufferGeometry();
    this.mesh = new THREE.Mesh(this.geometry, material ?? clay('#ffffff', { painted: true, rough: 0.62, fuzz: 0.25, skin: 0.8, grain: 0.07, scale: 9 }));
    this.mesh.castShadow = this.mesh.receiveShadow = true;
    this.group = new THREE.Group();
    this.group.add(this.mesh);
    this.group.scale.setScalar(size);
    this.last = '';
  }
  points([a, b, k]) {
    return shapes[a].map((p, i) => {
      const q = shapes[b][i];
      return [(p[0] + (q[0] - p[0]) * k) * this.flip, -(p[1] + (q[1] - p[1]) * k), -(p[2] + (q[2] - p[2]) * k)];
    });
  }
  /** Gives it a pose; `arm` is the direction from the wrist to the elbow, in the hand's own space. */
  bend(pose, arm = [0, -1, 0]) {
    const key = pose[0] + pose[1] + pose[2].toFixed(3) + arm.map((x) => x.toFixed(2));
    if (key === this.last) return;
    this.last = key;
    const P = this.points(pose);
    const l = Math.hypot(...arm), end = P[0].map((x, i) => x + arm[i] / l * 1.15);
    const from = [0, 1, 2].map((i) => Math.min(end[i], ...P.map((p) => p[i])) - 0.3), to = [0, 1, 2].map((i) => Math.max(end[i], ...P.map((p) => p[i])) + 0.3);
    const f = (p) => {
      let palm = rod(p, P[0], end, 0.2, 0.262);
      for (const [a, b, ra, rb] of PALM) palm = join(palm, rod(p, P[a], P[b], ra, rb), 0.13);
      let d = palm;
      for (let i = 0; i < 5; i++) {
        let finger = 9;
        for (const [a, b, ra, rb] of FINGERS[i]) finger = join(finger, rod(p, P[a], P[b], ra * 1.04, rb * 1.04), 0.035);
        // a finger grows out of the palm softly, and only touches what it bends towards
        const root = Math.hypot(p[0] - P[FINGERS[i][0][0]][0], p[1] - P[FINGERS[i][0][0]][1], p[2] - P[FINGERS[i][0][0]][2]);
        d = join(d, finger, root < 0.42 ? 0.11 : root < 0.62 ? 0.11 - 0.085 * (root - 0.42) / 0.2 : 0.025);
      }
      return d;
    };
    const tips = [4, 8, 12, 16, 20].map((i) => P[i]), knuckles = [6, 10, 14, 18].map((i) => P[i]);
    const color = (p) => {
      let near = 9, joint = 9;
      for (const q of tips) near = Math.min(near, ball(p, ...q, 0));
      for (const q of knuckles) joint = Math.min(joint, ball(p, ...q, 0));
      let c = blend(this.skin, this.blush, Math.max(0, 0.75 - near * 2.1) + Math.max(0, 0.35 - joint * 1.4));
      if (this.flour) {
        const n = 0.5 + 0.28 * Math.sin(p[0] * 5.1 + 1.7 * Math.sin(p[1] * 4.3 + p[2] * 3)) + 0.22 * Math.sin(p[1] * 6.7 + p[2] * 5.9 + 1.3 * Math.sin(p[0] * 7.7));
        c = blend(c, [0.92, 0.88, 0.82], Math.min(1, Math.max(0, n * 0.62 + 0.75 - near * 1.5)) * this.flour * Math.max(0, Math.min(1, 1 + (p[1] - 0.15) * 1.6)));
      }
      return c;
    };
    sculpt(f, { from, to, cell: this.cell, color, into: this.geometry });
  }
}

/** An arm: a tube from the shoulder over the elbow to the wrist, with a cuff. */
export class Arm {
  constructor({ upper = 0.075, lower = 0.056, material, cuff = true, rings = 22, sides = 20, lengths = [0.34, 0.34], until = 1 }) {
    this.until = until; this.rings = rings; this.sides = sides; this.upper = upper; this.lower = lower; this.lengths = lengths;
    const g = this.geometry = new THREE.BufferGeometry(), n = (rings + 1) * (sides + 1), index = [];
    for (let i = 0; i < rings; i++) for (let j = 0; j < sides; j++) { const a = i * (sides + 1) + j, b = a + sides + 1; index.push(a, a + 1, b, b, a + 1, b + 1); }
    g.setIndex(index);
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(n * 3), 3));
    g.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(n * 3), 3));
    this.mesh = new THREE.Mesh(g, material);
    this.mesh.castShadow = this.mesh.receiveShadow = true;
    this.mesh.frustumCulled = false;
    this.group = new THREE.Group().add(this.mesh);
    if (cuff) {
      this.cuff = new THREE.Mesh(new THREE.TorusGeometry(lower * 0.93, lower * 0.17, 12, 28), material);
      this.cuff.castShadow = this.cuff.receiveShadow = true;
      this.group.add(this.cuff);
    }
    this.elbow = new THREE.Vector3(); this.along = new THREE.Vector3(0, -1, 0);
  }
  /** Shoulder, wrist and the side the elbow points to. Afterwards `along` is the direction from the wrist to the elbow. */
  reach(S, Wrist, pole) {
    const [a, b] = this.lengths, line = Wrist.clone().sub(S), d = Math.min(line.length(), (a + b) * 0.995);
    line.normalize();
    const x = (a * a - b * b + d * d) / (2 * d), h = Math.sqrt(Math.max(0, a * a - x * x));
    const out = pole.clone().addScaledVector(line, -pole.dot(line)).normalize();
    const E = this.elbow.copy(S).addScaledVector(line, x).addScaledVector(out, h);
    this.along.copy(E).sub(Wrist).normalize();
    const end = Wrist.clone().addScaledVector(this.along, this.lower * 1.25);
    const pos = this.geometry.attributes.position, nor = this.geometry.attributes.normal;
    const c = new THREE.CatmullRomCurve3([S.clone(), S.clone().lerp(E, 0.55), E.clone().addScaledVector(out, -0.012), E.clone().lerp(end, 0.45), end], false, 'centripetal');
    let u = new THREE.Vector3(0, 1, 0.01), v = new THREE.Vector3();
    for (let i = 0; i <= this.rings; i++) {
      const k = i / this.rings * this.until, q = c.getPoint(k), T = c.getTangent(k);
      u.addScaledVector(T, -u.dot(T)).normalize(); v.crossVectors(T, u);
      const fold = 1 + 0.05 * Math.sin(k * 34) * Math.exp(-(((k - 0.5) / 0.16) ** 2)) + 0.02 * Math.sin(k * 60);
      const r = (this.upper + (this.lower * 1.1 - this.upper) * k) * fold;
      for (let j = 0; j <= this.sides; j++) {
        const w = j / this.sides * Math.PI * 2, cu = Math.cos(w), cv = Math.sin(w), m = i * (this.sides + 1) + j;
        const nx = u.x * cu + v.x * cv, ny = u.y * cu + v.y * cv, nz = u.z * cu + v.z * cv;
        pos.setXYZ(m, q.x + nx * r, q.y + ny * r, q.z + nz * r); nor.setXYZ(m, nx, ny, nz);
      }
    }
    pos.needsUpdate = nor.needsUpdate = true;
    if (this.cuff) {
      const r = this.upper + (this.lower * 1.1 - this.upper) * this.until;
      this.cuff.position.copy(c.getPoint(this.until)); this.cuff.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), c.getTangent(this.until)); this.cuff.scale.setScalar(r / this.lower);
    }
    return this;
  }
}

const Q = new THREE.Quaternion(), D = new THREE.Vector3();
/** Puts a hand at a wrist with a turn (Euler angles), and bends it so that it grows out of the arm. */
export function hold(hand, arm, wrist, turn, pose, sculptNow) {
  hand.group.position.copy(wrist);
  hand.group.rotation.set(...turn);
  if (!sculptNow) return;
  Q.copy(hand.group.quaternion).invert();
  D.copy(arm.along).applyQuaternion(Q);
  hand.bend(pose, D.toArray().map((x) => Math.round(x * 12) / 12));
}
