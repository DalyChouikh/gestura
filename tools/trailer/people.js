// The cast.
import * as THREE from 'three';
import { sculpt, ball, egg, rod, slab, join, carve, step, blend, rgb } from './sculpt.js';
import { clay } from './clay.js';
import { Hand, Arm } from './hand.js';
import { clamp, mix } from './engine.js';

const shadow = (m) => { m.castShadow = m.receiveShadow = true; return m; };
const solid = (geometry, material) => shadow(new THREE.Mesh(geometry, material));

/** A head with a face that can look, blink, raise its brows, smile and open its mouth. Its centre is the origin. */
export class Head {
  constructor({ skin = '#c98d63', brow = '#2a1a14', hair, shape = (d) => d, cell = 0.0105 }) {
    this.group = new THREE.Group();
    const base = rgb(skin), blush = blend(base, rgb('#d9543f'), 0.42);
    const face = (p) => {
      let d = join(egg(p, 0, 0.025, 0, 0.2, 0.2, 0.19), egg(p, 0, -0.075, 0.025, 0.16, 0.13, 0.152), 0.09);
      const x = Math.abs(p[0]), q = [x, p[1], p[2]];
      d = join(d, ball(q, 0.092, -0.066, 0.106, 0.078), 0.05);
      d = carve(d, egg(q, 0.076, 0.012, 0.226, 0.05, 0.046, 0.044), 0.05);
      d = join(d, egg(p, 0, -0.03, 0.192, 0.036, 0.031, 0.034), 0.018);
      let ear = egg(q, 0.203, -0.02, -0.005, 0.026, 0.05, 0.038);
      ear = carve(ear, egg(q, 0.224, -0.018, 0.012, 0.014, 0.03, 0.02), 0.012);
      d = join(d, ear, 0.016);
      d = join(d, rod(p, [0, -0.14, -0.015], [0, -0.34, -0.03], 0.074, 0.082), 0.05);
      return shape(d, p);
    };
    const paint = (p) => {
      const x = Math.abs(p[0]);
      const cheek = Math.exp(-(((x - 0.105) / 0.042) ** 2 + ((p[1] + 0.052) / 0.034) ** 2)) * step(0.05, 0.1, p[2]);
      const nose = Math.exp(-((p[0] / 0.034) ** 2 + ((p[1] + 0.03) / 0.03) ** 2)) * step(0.17, 0.2, p[2]);
      const ear = step(0.19, 0.22, x);
      return blend(base, blush, clamp(cheek * 0.8 + nose * 0.6 + ear * 0.6));
    };
    this.group.add(solid(sculpt(face, { from: [-0.26, -0.36, -0.24], to: [0.26, 0.26, 0.26], cell, color: paint }), clay('#fff', { painted: true, rough: 0.6, fuzz: 0.22, skin: 0.8, grain: 0.05, scale: 60 })));
    if (hair) this.group.add(solid(sculpt(hair.f, { from: hair.from, to: hair.to, cell: hair.cell ?? 0.0115 }), clay(hair.color, { rough: 0.55, fuzz: 0.5, grain: 0.5, scale: 34 })));
    const black = clay('#120c0b', { rough: 0.08, fuzz: 0, env: 2.2 }), light = new THREE.MeshBasicMaterial({ color: new THREE.Color(2.4, 2.4, 2.4) });
    const ballShape = new THREE.SphereGeometry(1, 32, 24);
    this.eyes = [-1, 1].map((side) => {
      const eye = new THREE.Group(); eye.position.set(side * 0.074, 0.008, 0.183); eye.rotation.y = side * 0.24;
      const iris = new THREE.Mesh(ballShape, black); iris.scale.set(0.0255, 0.034, 0.014);
      const spark = new THREE.Mesh(ballShape, light); spark.scale.setScalar(0.0066); spark.position.set(0.0085, 0.0135, 0.0115);
      const spark2 = new THREE.Mesh(ballShape, light); spark2.scale.setScalar(0.003); spark2.position.set(-0.008, -0.011, 0.0118);
      const lid = new THREE.Mesh(new THREE.CapsuleGeometry(0.0042, 0.036, 6, 12), clay(brow, { rough: 0.7 })); lid.rotation.z = Math.PI / 2; lid.position.z = 0.009; lid.visible = false;
      eye.add(iris, spark, spark2, lid); eye.userData = { iris, spark, spark2, lid, side };
      this.group.add(eye);
      return eye;
    });
    this.brows = [-1, 1].map((side) => {
      const b = solid(new THREE.CapsuleGeometry(0.0088, 0.042, 6, 14), clay(brow, { rough: 0.7, fuzz: 0.4 }));
      this.group.add(b); b.userData.side = side; return b;
    });
    this.lips = new THREE.Mesh(new THREE.BufferGeometry(), clay('#6d2a22', { rough: 0.6, fuzz: 0 }));
    const bowl = new THREE.SphereGeometry(1, 36, 18, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2); // flat above, round below: a laugh
    this.mouth = new THREE.Mesh(bowl, clay('#4a1212', { rough: 0.5, fuzz: 0, side: THREE.DoubleSide }));
    this.tongue = new THREE.Mesh(ballShape, clay('#d4695f', { rough: 0.5, fuzz: 0.2 }));
    this.teeth = new THREE.Mesh(new THREE.SphereGeometry(1, 32, 12, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2), clay('#fff6ea', { rough: 0.4, fuzz: 0.1 }));
    this.group.add(this.lips, this.mouth, this.tongue, this.teeth);
    this.express({});
  }
  /** look: [x, y] in -1..1; blink 0..1; brow -1..1; tilt of the brows; smile -1..1; open 0..1; wide 0..1 */
  express({ look = [0, 0], blink = 0, brow = 0, tilt = 0, smile = 0.5, open = 0, wide = 0.5, big = 0 }) {
    for (const eye of this.eyes) {
      const { iris, spark, spark2, lid, side } = eye.userData, shut = clamp(1 - blink, 0.05, 1);
      eye.position.set(side * 0.074 + look[0] * 0.014, 0.008 + look[1] * 0.012, 0.184 - Math.abs(look[0]) * 0.003);
      iris.scale.set(0.0255 * (1 + 0.12 * big), 0.034 * shut * (1 + 0.16 * big), 0.014);
      spark.visible = spark2.visible = shut > 0.35; iris.visible = shut > 0.12; lid.visible = !iris.visible;
      // eyes that are shut and smile are drawn as arcs by raising the lid a little
      lid.position.y = smile > 0.4 ? 0.004 : -0.004;
    }
    for (const b of this.brows) {
      const s = b.userData.side;
      b.position.set(s * 0.077, 0.076 + brow * 0.02, 0.179 - brow * 0.006);
      b.rotation.set(-0.25, s * 0.35, Math.PI / 2 + s * (-0.12 + tilt * 0.45));
    }
    const w = 0.034 + 0.036 * wide, y = -0.088, bow = smile * 0.03, z = (x) => Math.sqrt(Math.max(0, 1 - (x / 0.2) ** 2)) * 0.186 + 0.004;
    const at = (k) => { const x = k * w, h = y + bow * (k * k) - bow * 0.35; return new THREE.Vector3(x, h, z(x)); };
    this.lips.visible = open < 0.08;
    if (this.lips.visible) {
      this.lips.geometry.dispose();
      this.lips.geometry = new THREE.TubeGeometry(new THREE.CatmullRomCurve3([-1, -0.5, 0, 0.5, 1].map(at)), 18, 0.0062, 8);
    }
    for (const m of [this.mouth, this.tongue, this.teeth]) m.visible = open >= 0.08;
    const h = 0.066 * open, m = w * 0.92, o = y + 0.012;
    this.mouth.position.set(0, o, 0.174); this.mouth.scale.set(m, h, 0.024); this.mouth.rotation.x = 0.1;
    this.tongue.position.set(0, o - h * 0.74, 0.183); this.tongue.scale.set(m * 0.55, h * 0.3, 0.0125);
    this.teeth.position.set(0, o - 0.0005, 0.1768); this.teeth.scale.set(m * 0.82, h * 0.24, 0.0225);
  }
}

/** Somebody who would rather not come out: a quilt with a face in it, and one hand. The origin is where they sit. */
export function quilted() {
  const group = new THREE.Group(), body = new THREE.Group();
  group.add(body);
  const outer = rgb('#e9a233'), inner = rgb('#f4e2c0'), seam = rgb('#b87418');
  const plain = (p) => {
    let d = egg(p, 0, 0.965, -0.015, 0.315, 0.33, 0.31);
    d = join(d, egg(p, 0, 0.55, 0.0, 0.445, 0.40, 0.36), 0.2);
    d = join(d, egg(p, 0.02, 0.15, 0.1, 0.62, 0.27, 0.56), 0.24);
    d = join(d, egg(p, 0.24, 0.17, 0.42, 0.25, 0.2, 0.28), 0.16);
    d = join(d, egg(p, -0.22, 0.16, 0.44, 0.25, 0.2, 0.28), 0.16);
    return d;
  };
  const uv = (p) => { const a = Math.atan2(p[0], p[2] + 0.02); return [a * 0.42, p[1] + 0.05 * Math.sin(a * 2)]; };
  const cloth = (p) => {
    let d = plain(p);
    if (d > 0.14 || d < -0.2) return d;
    // quilting: pillows between seams; and the long folds of something heavy wrapped around somebody
    const [u, v] = uv(p), s = 0.158, a = Math.abs(Math.sin(Math.PI * (u + v * 0.82) / s)), b = Math.abs(Math.sin(Math.PI * (u - v * 0.82) / s));
    const calm = step(1.31, 1.12, p[1]); d -= (0.036 * Math.pow(a * b + 0.012, 0.45) - 0.012) * calm + 0.012 * (1 - calm);
    const ang = Math.atan2(p[0], p[2]);
    d -= 0.020 * Math.sin(ang * 5 + p[1] * 7 + 1.2) * step(0.95, 0.55, p[1]) + 0.012 * Math.sin(ang * 9 - p[1] * 5) * calm;
    // the edge where one side lies over the other
    const over = p[0] + 0.07 - (0.74 - p[1]) * 0.42;
    if (p[2] > 0 && p[1] < 0.8) d -= 0.03 * step(-0.012, 0.012, over) * step(0.42, 0.06, over) * step(0.0, 0.12, p[2]);
    return d;
  };
  const quilt = (p) => {
    let d = cloth(p);
    // the opening, with a thick rolled hem
    const hole = egg(p, 0, 0.945, 0.33, 0.196, 0.222, 0.36);
    d = join(d, Math.hypot(d + 0.004, egg(p, 0, 0.945, 0.29, 0.215, 0.242, 0.34)) - 0.036, 0.03);
    return carve(d, hole, 0.03);
  };
  const paint = (p) => {
    const inside = egg(p, 0, 0.945, 0.33, 0.196, 0.222, 0.36);
    const [u, v] = uv(p), s = 0.158, a = Math.abs(Math.sin(Math.PI * (u + v * 0.82) / s)), b = Math.abs(Math.sin(Math.PI * (u - v * 0.82) / s));
    const c = blend(outer, seam, step(0.16, 0.0, a * b) * 0.85 * step(1.3, 1.16, p[1]));
    return blend(inner, c, step(0.004, 0.03, inside));
  };
  body.add(solid(sculpt(quilt, { from: [-0.76, -0.1, -0.62], to: [0.76, 1.36, 0.84], cell: 0.0102, color: paint }), clay('#fff', { painted: true, rough: 0.92, fuzz: 0.75, grain: 0.16, scale: 70, side: THREE.DoubleSide })));
  const hair = {
    color: '#3a2219', from: [-0.26, -0.06, -0.24], to: [0.26, 0.3, 0.27], f: (p) => {
      let d = carve(egg(p, 0, 0.05, -0.02, 0.216, 0.214, 0.212), egg(p, 0, -0.06, 0.2, 0.2, 0.165, 0.2), 0.03);
      for (const [x, y, z, a, b] of [[-0.13, 0.14, 0.13, 0.05, 0.035], [-0.06, 0.13, 0.185, 0.055, 0.034], [0.02, 0.145, 0.19, 0.06, 0.036], [0.1, 0.14, 0.16, 0.055, 0.036]])
        d = join(d, rod(p, [x, y + 0.03, z - 0.03], [x + 0.035, y - 0.032, z + 0.012], a * 0.7, 0.012), 0.02);
      return d;
    },
  };
  const head = new Head({ skin: '#d29a72', brow: '#38211a', hair });
  head.group.position.set(0, 0.945, 0.055);
  body.add(head.group);
  const knit = clay('#3f6f8f', { rough: 0.95, fuzz: 0.7, weave: 0.22, scale: 34 });
  const arm = new Arm({ upper: 0.082, lower: 0.044, material: knit, lengths: [0.41, 0.41] });
  const hand = new Hand({ side: 'right', skin: '#d29a72', size: 0.128 });
  body.add(arm.group, hand.group);
  return { group, body, head, arm, hand };
}

const stripes = (a, b, size) => (p) => blend(a, b, step(0.38, 0.62, Math.abs((((p[1] / size) % 1) + 1) % 1 - 0.5) * 2));

/** The baker. The origin is on the floor, looking to +z. */
export function baker() {
  const group = new THREE.Group(), body = new THREE.Group();
  group.add(body);
  const shirt = stripes(rgb('#f6efe2'), rgb('#2f5d73'), 0.058), linen = rgb('#f3ead9'), trouser = rgb('#3d4a57'), tape = rgb('#c9604a');
  const trunk = (p) => {
    let d = join(rod(p, [0, 0.62, 0], [0, 0.93, -0.005], 0.205, 0.172), egg(p, 0, 0.7, 0.045, 0.215, 0.19, 0.2), 0.1);
    d = join(d, rod(p, [-0.14, 0.975, -0.005], [0.14, 0.975, -0.005], 0.082), 0.09);
    for (const s of [-1, 1]) d = join(d, rod(p, [s * 0.1, 0.55, 0], [s * 0.115, 0.05, 0], 0.115, 0.085), 0.05);
    return d;
  };
  const e = 0.006, apron = (p) => step(-0.05, -0.03, p[2]) * step(0.952 + e, 0.952 - e, p[1]) * step(0.2, 0.21, p[1]) * step(e, -e, Math.abs(p[0]) - 0.125 - 0.13 * step(0.9, 0.7, p[1]));
  const strap = (p) => step(0.94, 0.95, p[1]) * step(0.021, 0.013, Math.abs(Math.abs(p[0]) - 0.1));
  const waist = (p) => step(0.02, 0.012, Math.abs(p[1] - 0.665));
  const f = (p) => { const d = trunk(p); return d > 0.06 ? d : d - 0.014 * Math.max(apron(p), strap(p)) - 0.006 * waist(p); };
  const paint = (p) => blend(blend(p[1] < 0.56 ? trouser : shirt(p), linen, apron(p)), tape, Math.max(strap(p), waist(p)));
  body.add(solid(sculpt(f, { from: [-0.34, 0.4, -0.3], to: [0.34, 1.12, 0.34], cell: 0.0082, color: paint }), clay('#fff', { painted: true, rough: 0.95, fuzz: 0.5, grain: 0.12, scale: 90 })));
  for (const s of [-1, 1]) { const shoe = solid(new THREE.SphereGeometry(1, 28, 20), clay('#2b2420', { rough: 0.5 })); shoe.scale.set(0.085, 0.06, 0.14); shoe.position.set(s * 0.115, 0.045, 0.05); body.add(shoe); }
  const skin = '#8f5a3b', dark = '#1d1512';
  const hair = { color: dark, from: [-0.25, -0.17, -0.25], to: [0.25, 0.2, 0.2], cell: 0.0115, f: (p) => { // short at the sides
    let d = carve(egg(p, 0, 0.03, -0.018, 0.213, 0.2, 0.2), egg(p, 0, -0.02, 0.2, 0.25, 0.3, 0.19), 0.02);
    d = carve(d, egg(p, 0, -0.24, 0, 0.3, 0.15, 0.3), 0.02);
    return d; } };
  const head = new Head({ skin, brow: dark, hair });
  head.group.position.set(0, 1.27, 0.02); body.add(head.group);
  // moustache
  const mustache = (p) => { const q = [Math.abs(p[0]), p[1], p[2]]; let d = rod(q, [0.012, -0.066, 0.205], [0.058, -0.078, 0.194], 0.021, 0.0165); d = join(d, rod(q, [0.058, -0.078, 0.194], [0.098, -0.058, 0.172], 0.0165, 0.006), 0.015); return d; };
  head.group.add(solid(sculpt(mustache, { from: [-0.13, -0.12, 0.13], to: [0.13, -0.03, 0.24], cell: 0.0056 }), clay(dark, { rough: 0.6, fuzz: 0.6, grain: 0.5, scale: 90 })));
  // the hat
  const hat = (p) => { const a = Math.atan2(p[0], p[2]); let d = egg(p, 0.02, 0.33, -0.03, 0.225, 0.115, 0.215); d -= 0.013 * Math.sin(a * 11) * step(0.19, 0.27, p[1]); const band = Math.max(Math.hypot(p[0], p[2] + 0.012) - 0.192, Math.abs(p[1] - 0.2) - 0.065) - 0.008; return join(d, band, 0.03); };
  head.group.add(solid(sculpt(hat, { from: [-0.28, 0.1, -0.28], to: [0.28, 0.48, 0.24], cell: 0.0105 }), clay('#fbf7ef', { rough: 0.95, fuzz: 0.6, grain: 0.1, scale: 60 })));
  const cloth = clay('#2f5d73', { rough: 0.95, fuzz: 0.5, weave: 0.06, scale: 40 }), bare = clay(skin, { rough: 0.62, fuzz: 0.25, skin: 0.8, grain: 0.06, scale: 60 });
  const arms = [-1, 1].map((s) => {
    const sleeve = new Arm({ upper: 0.083, lower: 0.056, material: cloth, lengths: [0.33, 0.33], until: 0.45 }), arm = new Arm({ upper: 0.052, lower: 0.0285, material: bare, cuff: false, lengths: [0.33, 0.33] });
    const hand = new Hand({ side: s < 0 ? 'right' : 'left', skin, size: 0.118, flour: 0.95 });
    body.add(sleeve.group, arm.group, hand.group);
    return { arm, hand, reach: (S, W, pole) => { sleeve.reach(S, W, pole); arm.reach(S, W, pole); } };
  });
  return { group, body, head, right: arms[0], left: arms[1] };
}

/** The presenter, in a wheelchair. The origin is on the floor, looking to +z. */
export function presenter() {
  const group = new THREE.Group(), body = new THREE.Group();
  group.add(body);
  const jacket = rgb('#f2664f'), top = rgb('#fff3e2'), jeans = rgb('#27364a'), white = '#f5f1ea';
  const trunk = (p) => {
    let d = rod(p, [0, 0.56, -0.02], [0, 0.86, -0.03], 0.158, 0.142);
    d = join(d, rod(p, [-0.115, 0.905, -0.03], [0.115, 0.905, -0.03], 0.074), 0.08);
    for (const s of [-1, 1]) { d = join(d, rod(p, [s * 0.075, 0.545, 0.0], [s * 0.095, 0.545, 0.36], 0.098, 0.078), 0.05); d = join(d, rod(p, [s * 0.095, 0.545, 0.36], [s * 0.085, 0.17, 0.42], 0.076, 0.056), 0.03); }
    return d;
  };
  const open = (p) => step(0.0, 0.02, p[2]) * step(0.006, -0.006, Math.abs(p[0]) - 0.022 - 0.075 * step(0.6, 0.93, p[1])) * step(0.59, 0.6, p[1]);
  const isJacket = (p) => step(0.548, 0.56, p[1]) * step(0.21, 0.19, p[2]) * (1 - open(p));
  const f = (p) => { const d = trunk(p); return d > 0.06 ? d : d - 0.014 * isJacket(p); };
  body.add(solid(sculpt(f, { from: [-0.28, 0.08, -0.24], to: [0.28, 1.06, 0.54], cell: 0.0088, color: (p) => blend(p[1] > 0.6 && p[2] < 0.22 ? top : jeans, jacket, isJacket(p)) }), clay('#fff', { painted: true, rough: 0.9, fuzz: 0.5, grain: 0.12, scale: 90 })));
  for (const s of [-1, 1]) { const shoe = solid(new THREE.SphereGeometry(1, 28, 20), clay(white, { rough: 0.6 })); shoe.scale.set(0.056, 0.048, 0.105); shoe.position.set(s * 0.085, 0.125, 0.47); body.add(shoe); }
  const skin = '#b87a52', dark = '#2a1712';
  const hair = { color: dark, from: [-0.28, -0.2, -0.33], to: [0.28, 0.46, 0.26], cell: 0.0125, f: (p) => {
    let d = carve(egg(p, 0, 0.04, -0.02, 0.224, 0.22, 0.222), egg(p, 0.03, -0.075, 0.2, 0.2, 0.2, 0.2), 0.035);
    d = carve(d, egg(p, 0, -0.3, 0, 0.35, 0.18, 0.35), 0.03);
    d = join(d, ball(p, 0, 0.3, -0.05, 0.098), 0.03);
    const a = Math.atan2(p[1] - 0.3, p[0]); return d - 0.006 * Math.sin(a * 9 + p[2] * 40) * step(0.21, 0.26, p[1]) - 0.004 * Math.sin(p[0] * 70 + p[1] * 25); } };
  const head = new Head({ skin, brow: dark, hair });
  head.group.position.set(0, 1.18, -0.01); body.add(head.group);
  const wire = clay('#e9b04c', { rough: 0.25, metal: 0.9, fuzz: 0, env: 2.5 });
  for (const s of [-1, 1]) { const rim = solid(new THREE.TorusGeometry(0.05, 0.0052, 12, 44), wire); rim.position.set(s * 0.077, 0.006, 0.205); rim.rotation.y = s * 0.2; head.group.add(rim); const arm = solid(new THREE.CylinderGeometry(0.004, 0.004, 0.2, 10), wire); arm.position.set(s * 0.168, 0.012, 0.1); arm.rotation.set(Math.PI / 2, 0, s * 0.38); head.group.add(arm); }
  const bridge = solid(new THREE.CapsuleGeometry(0.0045, 0.034, 4, 10), wire); bridge.rotation.z = Math.PI / 2; bridge.position.set(0, 0.012, 0.214); head.group.add(bridge);
  // the chair
  const chair = new THREE.Group(); group.add(chair);
  const steel = clay('#dfe4ea', { rough: 0.22, metal: 0.95, fuzz: 0, env: 2.6 }), frame = clay('#2fb8a0', { rough: 0.35, metal: 0.3, fuzz: 0.1, env: 1.6 }), rubber = clay('#17181b', { rough: 0.85, fuzz: 0.1 }), pad = clay('#20242b', { rough: 0.95, fuzz: 0.5 });
  const wheels = [-1, 1].map((s) => {
    const w = new THREE.Group(); w.position.set(s * 0.275, 0.31, -0.05); w.rotation.set(0, 0, s * 0.07);
    const spin = new THREE.Group(); w.add(spin); chair.add(w);
    const ring = (r, q, m, x) => { const t = solid(new THREE.TorusGeometry(r, q, 14, 72), m); t.rotation.y = Math.PI / 2; t.position.x = x; spin.add(t); };
    ring(0.292, 0.018, rubber, 0); ring(0.27, 0.008, steel, 0); ring(0.255, 0.0075, steel, s * 0.04);
    for (let i = 0; i < 18; i++) { const a = i / 18 * Math.PI * 2, sp = solid(new THREE.CylinderGeometry(0.0021, 0.0021, 0.27, 6), steel); sp.position.set((i % 2 ? 1 : -1) * 0.006, Math.cos(a) * 0.135, Math.sin(a) * 0.135); sp.rotation.x = a; spin.add(sp); }
    const hub = solid(new THREE.CylinderGeometry(0.03, 0.03, 0.05, 24), frame); hub.rotation.z = Math.PI / 2; spin.add(hub);
    return spin;
  });
  const bar = (a, b, r, m = frame) => { const A = new THREE.Vector3(...a), B = new THREE.Vector3(...b), d = B.clone().sub(A), c = solid(new THREE.CapsuleGeometry(r, d.length(), 6, 14), m); c.position.copy(A).add(B).multiplyScalar(0.5); c.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.normalize()); chair.add(c); };
  for (const s of [-1, 1]) { bar([s * 0.19, 0.43, -0.2], [s * 0.19, 0.43, 0.3], 0.0135); bar([s * 0.19, 0.43, 0.3], [s * 0.13, 0.09, 0.44], 0.0135); bar([s * 0.19, 0.31, -0.05], [s * 0.19, 0.43, -0.05], 0.013); bar([s * 0.19, 0.43, -0.2], [s * 0.18, 0.79, -0.25], 0.0135);
    bar([s * 0.17, 0.4, 0.22], [s * 0.17, 0.1, 0.24], 0.01); const c = solid(new THREE.TorusGeometry(0.045, 0.016, 12, 32), rubber); c.position.set(s * 0.17, 0.062, 0.22); c.rotation.y = Math.PI / 2; chair.add(c); }
  bar([-0.13, 0.075, 0.45], [0.13, 0.075, 0.45], 0.013); bar([-0.2, 0.31, -0.05], [0.2, 0.31, -0.05], 0.012);
  chair.add(Object.assign(solid(new THREE.BoxGeometry(0.4, 0.05, 0.46), pad), {})); chair.children.at(-1).position.set(0, 0.455, 0.04);
  const rest = solid(new THREE.BoxGeometry(0.36, 0.26, 0.03), pad); rest.position.set(0, 0.69, -0.225); rest.rotation.x = -0.13; chair.add(rest);
  const cloth = clay('#f2664f', { rough: 0.9, fuzz: 0.5, grain: 0.1, scale: 80 });
  const arms = [-1, 1].map((s) => {
    const arm = new Arm({ upper: 0.071, lower: 0.0385, material: cloth, lengths: [0.31, 0.31] }), hand = new Hand({ side: s < 0 ? 'right' : 'left', skin, size: 0.108 });
    body.add(arm.group, hand.group);
    return { arm, hand, reach: (S, W, pole) => arm.reach(S, W, pole) };
  });
  return { group, body, chair, head, wheels, right: arms[0], left: arms[1] };
}

/** People in the dark, seen from behind. */
export function audience(rows) {
  const group = new THREE.Group(), base = clay('#0d0f1a', { rough: 0.8, fuzz: 0.9 });
  const shape = sculpt((p) => join(join(egg(p, 0, 0.27, 0, 0.105, 0.13, 0.115), rod(p, [0, 0.16, 0], [0, 0.05, 0], 0.05, 0.06), 0.03), rod(p, [-0.13, -0.05, 0], [0.13, -0.05, 0], 0.085), 0.09), { from: [-0.26, -0.18, -0.15], to: [0.26, 0.43, 0.15], cell: 0.021 });
  const all = [];
  rows.forEach(({ z, y, n, gap }, r) => { for (let i = 0; i < n; i++) { const m = new THREE.Mesh(shape, base), k = (i * 7 + r * 5) % 11 / 11; m.position.set((i - (n - 1) / 2) * gap + (k - 0.5) * 0.1, y + (k - 0.5) * 0.07, z + k * 0.08); m.rotation.y = (k - 0.5) * 0.4; m.scale.setScalar(0.94 + k * 0.14); m.userData = { y: m.position.y, k }; group.add(m); all.push(m); } });
  return Object.assign(group, { all });
}
