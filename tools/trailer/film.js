// The trailer, shot by shot. Everything is a function of the time, so any frame can be drawn on its own.
import * as THREE from 'three';
import { Lights, clamp, mix, smooth, spring, wander, outCubic, inOut } from './engine.js';
import * as sets from './sets.js';
import * as people from './people.js';
import { posed, hold } from './hand.js';
import * as screens from './screens.js';

const V = (...a) => new THREE.Vector3(...a);
export const line = await (await fetch('/timeline.json')).json();
const at = line.at;
const { font } = screens;

// --- the music ---------------------------------------------------------------------------------------------------------
/** What plays: the track, the beat since it began, and a pulse that is 1 on each beat and fades. */
export function music(t) {
  const m = line.music.find((x) => t >= x.from && t < x.to);
  if (!m) return { track: null, beat: 0, pulse: 0, bar: 0 };
  const beat = (t - m.from) * line.bpm[m.track] / 60, f = beat % 1;
  return { track: m.track, beat, pulse: Math.exp(-f * 4.2), bar: Math.floor(beat / 4), f };
}
const MOODS = {
  none: { key: '#a9c4ff', power: 11, one: '#5d8fe0', two: '#ff9a4d', party: 0, sky: 0.62 },
  elise: { key: '#cfdcff', power: 26, one: '#6fa3ff', two: '#ffb45e', party: 0.35, sky: 0.95 },
  turca: { key: '#ffe9d2', power: 21, one: '#ff7a1a', two: '#ff2f5e', party: 1.0, sky: 0.8 },
  king: { key: '#efe2ff', power: 21, one: '#9a3dff', two: '#1fc4ff', party: 1.2, sky: 0.75 },
};

// --- movements ---------------------------------------------------------------------------------------------------------
/** A flick: the hand draws back a little, shoots over, and comes back at leisure. It arrives at `when`. */
const flick = (t, when) => {
  const x = t - when;
  return -0.3 * smooth(-0.48, -0.2, x) * (1 - smooth(-0.15, -0.03, x)) + smooth(-0.15, 0.015, x) * (1 - smooth(0.2, 0.75, x));
};
const changed = (t, when, long = 0.42) => clamp((t - when) / long);
const blinks = (t, list) => Math.max(0, ...list.map((b) => 1 - Math.abs(t - b) / 0.085));

// --- the cold room -----------------------------------------------------------------------------------------------------
const cold = new THREE.Scene(); cold.background = new THREE.Color('#0b1420');
const place = sets.room(); cold.add(place);
const playerScreen = new screens.Screen(1280, 800), computer = sets.laptop(playerScreen, { w: 1.04, h: 0.65 });
computer.position.set(0, 0.692, 2.9); computer.rotation.y = Math.PI; cold.add(computer);
const hero = people.quilted(); hero.group.position.set(0, 0.44, 0); cold.add(hero.group);
sets.reflections(cold, [{ color: '#9cc4ff', power: 5, at: [2, 2, -4], size: [3, 3] }, { color: '#ffb066', power: 4, at: [-4, 2, -1], size: [1.5, 2] }, { color: '#dfe9ff', power: 6, at: [0, 0.6, 4], size: [2, 1.2] }]);
const coldLights = new Lights(cold, { key: { color: '#cfe0ff', power: 26, from: [0.35, 1.75, 2.9], to: [0, 0.95, 0], size: 0.45, angle: 0.8 }, sky: { left: '#ff9a4d', right: '#5d8fe0', front: '#8fb0e8', above: '#3f63a8', power: 1 }, reach: 2.7, at: [0, 0.8, 0.3] });
const moon = new THREE.DirectionalLight('#8db8ff', 2.2); moon.position.set(1.6, 2.6, -3); cold.add(moon);
const party = [0, 1].map(() => { const l = new THREE.PointLight('#fff', 0, 6, 1.6); cold.add(l); return l; });
const farLight = new THREE.PointLight('#ffb067', 2.6, 4, 2); farLight.position.set(0.82, 1.06, 2.55); cold.add(farLight);
// breath in cold air
const mist = [0, 1, 2, 3].map(() => {
  const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d'), g = x.createRadialGradient(64, 64, 0, 64, 64, 64); g.addColorStop(0, 'rgba(225,238,255,.55)'); g.addColorStop(0.5, 'rgba(225,238,255,.2)'); g.addColorStop(1, 'rgba(225,238,255,0)'); x.fillStyle = g; x.fillRect(0, 0, 128, 128);
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), transparent: true, depthWrite: false, opacity: 0 })); cold.add(s); return s;
});

function mood(t, behind) {
  const m = music(t), now = MOODS[m.track ?? 'none'];
  // a change of track sweeps through the room in a fifth of a second
  const prev = MOODS[music(Math.max(0, t - 0.22)).track ?? 'none'], start = line.music.find((x) => x.track === m.track && t >= x.from && t < x.to)?.from ?? at.pause, k = smooth(0, 0.2, t - start);
  const c = (a, b) => new THREE.Color(a).lerp(new THREE.Color(b), k), n = (a) => mix(prev[a], now[a], k);
  const flash = m.track && t > at.right1 - 0.1 ? Math.exp(-(t - start) * 5) * 0.8 : 0, soft = m.track === 'elise' ? 0.25 : 1;
  coldLights.key.color.copy(c(prev.key, now.key)); coldLights.key.intensity = n('power') * (1 + flash + 0.35 * m.pulse * soft * now.party);
  coldLights.power = n('sky') * (1 + 0.15 * m.pulse * soft);
  party.forEach((l, i) => {
    const a = m.beat * Math.PI / 2 * (i ? -1 : 1) + i * 2;
    l.color.copy(i ? c(prev.two, now.two) : c(prev.one, now.one)); l.intensity = (behind ? 3.2 : 8.5) * n('party') * (0.45 + 0.75 * m.pulse * soft + flash);
    l.position.set((i ? 1.5 : -1.45) + 0.3 * Math.sin(a), 1.55 + 0.25 * Math.cos(a), (behind ? 1.9 : -0.35) + 0.35 * Math.cos(a));
  });
  place.shade.material.emissiveIntensity = 1.3; place.bulb.intensity = 4.4;
}

/** What the player shows. */
function playing(t) {
  const m = music(t), changes = [[at.right1, 'elise', 1], [at.right2, 'turca', 1], [at.left, 'king', -1], [at.right3, 'turca', 1]].filter(([w]) => t >= w).at(-1);
  const on = t >= at.play && t < at.pause, late = t >= at.pause;
  const track = late ? 'king' : m.track ?? 'elise', move = changes ? changed(t, changes[0]) : 1;
  const swipe = t > at.groove + 0.8 && t < 40, did = changes && t - changes[0] < 1.5 ? (changes[2] > 0 ? 'Next track' : 'Previous track') : '';
  const k = inOut((t - at.point - 0.35) / (at.play - at.point - 0.75)), [px, py] = screens.PLAY;
  const cursor = !swipe ? [mix(1010, px, k) + 5 * wander(t, 1), mix(640, py, k) + 90 * Math.sin(k * Math.PI) * -1 + 4 * wander(t, 2), smooth(-0.1, 0, t - (late ? at.pause : at.play)) * (1 - smooth(0.12, 0.3, t - (late ? at.pause : at.play)))] : null;
  if (t > 40 && cursor) { cursor[0] = px; cursor[1] = py; }
  const pinch = (t > at.play - 0.12 && t < at.play + 0.35) || t > at.pause - 0.12;
  return { track, before: changes?.[1], move, way: changes?.[2] ?? 1, playing: on, at: on ? t - (line.music.find((x) => t >= x.from && t < x.to)?.from ?? 0) : 0, beat: m.pulse, volume: 0.42, press: cursor?.[2] ?? 0, cursor,
    capsule: t > at.wake ? { mode: swipe ? 'Swipe' : 'Mouse', did: swipe ? did : pinch ? 'Click' : '', pose: !swipe && pinch ? 'pinch_index' : 'point', show: smooth(at.wake, at.wake + 0.25, t) } : null };
}

const HERO = [[0, 'fist'], [at.pop + 0.06, 'open_palm'], [at.point, 'point'], [at.play - 0.18, 'pinch_index'], [at.play + 0.32, 'relaxed'], [at.over - 0.1, 'point'], [at.right1 + 0.9, 'fist'], [at.over + 4.75, 'point'], [at.volume - 0.4, 'thumbs_up'], [at.drop, 'open_palm'], [at.app, 'point'], [at.pause - 0.2, 'pinch_index'], [at.pause + 0.35, 'relaxed'], [at.hide + 0.1, 'fist']];
/** The hero at a time. `now` also shapes the hand, once per frame. */
function beHero(t, now) {
  const m = music(t), out = t < at.volume ? spring(t - at.pop, 0.32, 9) : 1 - smooth(at.hide, at.hide + 0.55, t), dance = m.track && t > at.play + 0.2 ? (m.track === 'elise' ? 0.45 : 1) : 0;
  const shiver = smooth(at.shiver, at.shiver + 0.1, t) * (1 - smooth(at.shiver + 0.75, at.shiver + 0.95, t));
  const bob = dance * Math.abs(Math.sin(Math.PI * m.beat)), sway = dance * Math.sin(Math.PI * m.beat / (m.track === 'elise' ? 2 : 1));
  const x = flick(t, at.right1) + flick(t, at.right2) - flick(t, at.left);
  const pop = Math.exp(-Math.max(0, t - at.pop) * 6) * Math.sin(Math.max(0, t - at.pop) * 26) * (t > at.pop ? 1 : 0), breath = Math.sin(t * 2.1) * 0.006;
  hero.body.position.set(0.007 * shiver * Math.sin(t * 92) + 0.03 * sway, 0.034 * bob, 0);
  hero.body.scale.set(1 + 0.022 * (0.5 - bob) * dance + 0.03 * pop, 1 + breath + 0.035 * (bob - 0.5) * dance - 0.035 * pop, 1 + 0.02 * (0.5 - bob) * dance);
  hero.body.rotation.set(0.03 * dance * (0.5 - bob), 0.07 * sway, 0.045 * sway);
  // the wrist: hidden, up in front, towards the screen, and dancing in between
  const idle = V(-0.42, 0.9, 0.5), aim = V(-0.8, 0.84, 0.5), aiming = Math.max(smooth(at.point - 0.2, at.point + 0.3, t) * (1 - smooth(at.play + 0.5, at.play + 1.0, t)), smooth(at.over - 0.4, at.over, t) * (1 - smooth(at.right1 + 0.9, at.right1 + 1.3, t)), smooth(at.right2 - 0.85, at.right2 - 0.5, t) * (1 - smooth(at.left + 0.8, at.left + 1.2, t)), smooth(at.app, at.app + 0.1, t) * (1 - smooth(at.pause + 0.3, at.pause + 0.8, t)));
  const wrist = idle.lerp(aim, aiming).add(V(-0.17 * x, 0.02 * Math.abs(x), 0.02));
  const follow = smooth(at.point + 0.3, at.play - 0.3, t) * (1 - smooth(at.play, at.play + 0.6, t));
  wrist.x += 0.13 * (0.5 - follow) * smooth(at.point, at.point + 0.3, t) * (1 - smooth(at.play, at.play + 0.6, t)) * -1; wrist.y += 0.05 * Math.sin(follow * Math.PI);
  wrist.y += (1 - aiming) * dance * (0.06 * bob + 0.02 * sway); wrist.x += (1 - aiming) * dance * -0.05 * sway;
  wrist.x += 0.006 * wander(t * 1.4, 3); wrist.y += 0.006 * wander(t * 1.4, 5);
  const louder = smooth(at.volume - 0.3, at.volume, t) * (1 - smooth(at.drop - 0.1, at.drop, t)); wrist.lerp(V(-0.4, 0.86, 0.6), louder); wrist.y += louder * 0.05 * m.pulse;
  const W = V(-0.17, 0.42, 0.2).lerp(wrist, out);
  hero.arm.reach(V(-0.13, 0.5, 0.12), W, V(-1, -0.75, 0.1));
  const wave = smooth(at.wake - 0.2, at.wake, t) * (1 - smooth(at.point - 0.2, at.point, t)) * Math.sin((t - at.wake) * 13);
  hold(hero.hand, hero.arm, W, [-0.06 - 0.1 * aiming, 0.18 * (1 - aiming), 0.13 * (1 - louder) - 0.34 * louder + 0.16 * wave + 0.62 * x + 0.1 * sway * (1 - aiming)], posed(HERO, t), now);
  hero.hand.group.visible = hero.arm.group.visible = out > 0.02;
  // the face
  const awake = smooth(at.eyes, at.eyes + 0.14, t), happy = Math.max(smooth(at.pop, at.pop + 0.4, t) * 0.7, m.track && m.track !== 'elise' ? 1 : 0), asleep = smooth(at.hide + 0.35, at.hide + 0.6, t);
  const sees = t > at.pop && t < at.point - 0.1 ? [-0.75, 0.2] : t < at.eyes + 0.6 ? [0.55 * Math.sin((t - at.eyes) * 6), 0] : [0, 0];
  const song = m.track === 'elise' && t > at.groove - 0.2 && t < at.over ? smooth(at.groove, at.groove + 0.3, t) : 0;
  hero.head.express({ look: sees, blink: Math.max(1 - awake, blinks(t, [1.25, 3.9, 6.2, 14.9, 20.3, 44.9]), song, asleep), brow: shiver * 0.9 + (t > at.pop && t < at.pop + 0.8 ? 0.9 : 0) + happy * 0.35 * m.pulse, tilt: t < at.pop ? -0.75 : 0, big: t > at.pop && t < at.pop + 0.6 ? 1 : 0,
    smile: t < at.pop ? -0.42 + 0.22 * shiver * Math.sin(t * 80) : 0.75 + 0.2 * happy, open: t > at.right1 && t < at.pause && !asleep ? 0.35 + 0.65 * happy * (0.5 + 0.5 * m.pulse) : 0, wide: t < at.pop ? 0.15 : 0.55 + 0.35 * happy });
  hero.head.group.rotation.set(0.05 * dance * (bob - 0.4) + 0.05 * asleep, 0.12 * sway - (t > at.pop && t < at.point ? 0.16 : 0), 0.1 * sway + 0.1 * asleep);
  hero.head.group.position.y = 0.945 - 0.012 * (1 - awake) - 0.02 * asleep;
  mist.forEach((s, i) => { const a = (t - at.eyes - 0.35 - i * 0.07) % 1.9, on = t > at.eyes + 0.3 && t < at.front && a > 0; s.material.opacity = on ? 0.2 * smooth(0, 0.12, a) * (1 - smooth(0.25, 1.25, a)) : 0; s.position.set(0.05 + 0.2 * a + 0.03 * i, 1.27 + 0.1 * a + 0.02 * i, 0.4 + 0.3 * a); s.scale.setScalar(0.08 + 0.3 * a + 0.03 * i); });
  place.flakes.userData.fall(t);
  if (now) playerScreen.paint((c, w, h) => screens.player(c, w, h, playing(t)));
}

// --- the kitchen -------------------------------------------------------------------------------------------------------
const kitchen = new THREE.Scene(); kitchen.background = new THREE.Color('#f0c8a4');
const cook = sets.kitchen(); kitchen.add(cook);
const recipeScreen = new screens.Screen(1280, 800), tablet = sets.laptop(recipeScreen, { w: 0.86, h: 0.5375 });
tablet.position.set(1.06, 0.838, 0.5); tablet.rotation.y = -0.98; kitchen.add(tablet);
const baker = people.baker(); baker.group.position.set(0.05, 0, 0.02); kitchen.add(baker.group);
sets.reflections(kitchen, [{ color: '#fff4e2', power: 9, at: [-4, 3, 2], size: [2, 2.4] }, { color: '#dfeaff', power: 2, at: [4, 1, 2], size: [3, 3] }], 0.45, '#5b4a40');
const kitchenLights = new Lights(kitchen, { key: { color: '#fff0d6', power: 88, from: [-2.6, 3.0, 2.8], to: [0.2, 1, 0], size: 0.35, angle: 0.72 }, sky: { left: '#fff2dc', right: '#d5e2ff', front: '#f4f1ea', above: '#ffffff', power: 1.25 }, reach: 2.4, at: [0.3, 1, 0.1] });
const puffs = [0, 1, 2].map(() => { const p = sets.puff(); kitchen.add(p); return p; }), tossed = new THREE.Group(); kitchen.add(tossed);

const BAKER = [[0, 'relaxed'], [at.up1 - 0.75, 'point'], [at.down + 0.75, 'relaxed'], [at.right3 - 0.62, 'point'], [at.right3 + 0.8, 'fist'], [at.volume, 'fist'], [at.volume + 0.62, 'thumbs_up'], [at.drop - 0.1, 'open_palm']];
const KNEAD = [[0, 'relaxed'], [at.drop - 0.1, 'open_palm'], [at.app, 'relaxed']];
function beBaker(t, now) {
  const m = music(t), up = flick(t, at.up1) + flick(t, at.up2) - flick(t, at.down), side = flick(t, at.right3);
  const asking = Math.max(smooth(at.up1 - 0.75, at.up1 - 0.4, t) * (1 - smooth(at.down + 0.6, at.down + 0.95, t)), smooth(at.right3 - 0.65, at.right3 - 0.35, t) * (1 - smooth(at.right3 + 0.8, at.right3 + 1.2, t)));
  const thumb = smooth(at.volume + 0.5, at.volume + 0.8, t) * (1 - smooth(at.drop - 0.1, at.drop, t)), drop = t >= at.drop - 0.05 ? 1 : 0, busy = (1 - asking) * (1 - thumb) * (1 - drop);
  const bob = Math.abs(Math.sin(Math.PI * m.beat)), press = Math.exp(-m.f * 5) * busy, sway = Math.sin(Math.PI * m.beat / 2);
  baker.body.rotation.y = mix(mix(0.42, 0.98, Math.max(asking * (t < at.down + 1 ? 1 : 0.0), 0)), 0.1, Math.max(thumb, drop)); baker.body.rotation.z = 0.035 * sway; baker.body.rotation.x = 0.1 * press;
  baker.body.position.y = 0.014 * bob - 0.03 * press;
  const kneadR = V(-0.13, 0.985 - 0.085 * press + 0.05 * bob * busy, 0.42), kneadL = V(0.12, 0.985 - 0.085 * press + 0.05 * bob * busy, 0.42);
  // the left hand asks: it is the one near the screen
  const hand = V(0.27, 1.24 + 0.17 * up, 0.42 + 0.03 * Math.abs(up)); if (t > at.down + 1) hand.set(0.33 - 0.27 * side, 1.2, 0.42);
  hand.x += 0.005 * wander(t * 1.4, 2); hand.y += 0.005 * wander(t * 1.4, 4);
  const L = kneadL.lerp(hand, asking).lerp(V(0.33, 1.16 + 0.05 * m.pulse, 0.44), thumb).lerp(V(0.42, 1.42 + 0.06 * bob, 0.2), drop), R = kneadR.lerp(V(-0.2, 0.96, 0.4), Math.max(asking, thumb) * 0.7).lerp(V(-0.42, 1.42 + 0.06 * bob, 0.2), drop);
  baker.right.reach(V(-0.15, 0.985, 0), R, V(-1, -0.6, -0.4)); baker.left.reach(V(0.15, 0.985, 0), L, V(1, -0.7, -0.3));
  const down = 1 - Math.max(asking, thumb, drop);
  hold(baker.left.hand, baker.left.arm, L, [mix(-0.42 * up, 1.25, down), 0, mix(-0.12 + 0.55 * side - 0.3 * drop + 0.46 * thumb, -0.25, down)], posed(BAKER, t), now);
  hold(baker.right.hand, baker.right.arm, R, [mix(1.25, 0, drop), 0, 0.25 + 0.05 * drop], posed(KNEAD, t), now);
  const wink = smooth(at.right3 - 0.75, at.right3 - 0.6, t) * (1 - smooth(at.right3 - 0.4, at.right3 - 0.3, t));
  baker.head.express({ look: asking && t < at.down + 1 ? [0.5, 0] : busy ? [0.2, -0.7] : [0, 0], blink: blinks(t, [21.9, 24.4, 36.0]), brow: 0.3 + 0.8 * Math.max(wink, up > 0.3 ? 1 : 0, thumb * m.pulse), smile: 0.9, wide: 0.7, open: Math.max(drop, thumb * 0.7, up > 0.4 ? 0.5 : 0) });
  baker.head.group.rotation.set(0.16 * busy + 0.05 * press - 0.12 * drop, mix(0, -0.3, asking * (t < at.down + 1 ? 1 : 0)) + 0.06 * sway, 0.05 * sway);
  cook.dough.visible = !drop; cook.dough.scale.set(1 + 0.16 * press, 1 - 0.28 * press, 1 + 0.16 * press);
  // the dough flies on the drop
  if (!tossed.children.length) { const d = cook.dough.clone(); d.position.set(0, 0, 0); d.scale.set(1.25, 0.42, 1.25); d.visible = true; tossed.add(d); }
  const fly = clamp((t - at.drop - 0.9375) / 0.95); tossed.visible = !!drop; tossed.position.set(0.05, 1.62 + 1.5 * fly * (1 - fly) * 1.5, 0.2); tossed.rotation.set(0.5 * Math.sin(fly * 7), fly * 14, 0.3);
  const tip = V(0.05, 0, 0.02).add(V(L.x, L.y + 0.15, L.z).applyAxisAngle(V(0, 1, 0), baker.body.rotation.y));
  const events = [[at.up1, V(0, 0.55, 0)], [at.up2, V(0, 0.55, 0)], [at.down, V(0, -0.35, 0)], [at.right3, V(-0.5, 0.05, 0.3)], [at.volume + 0.9375, V(0, 0.3, 0)], [at.drop + 0.9375, V(0, 0.8, 0.2)], [21.875, V(0, 0.12, 0.1)], [20.88, V(0, 0.12, 0.1)]];
  puffs.forEach((p, i) => { const mine = events.filter((_, k) => k % 3 === i % 3 && events[k]).filter(([w]) => t >= w).sort((a, b) => a[0] - b[0]).at(-1); if (!mine) { p.visible = false; return; }
    const from = mine[0] < 22 ? V(0.05, 0.95, 0.6) : mine[0] > at.drop ? V(0.05, 1.3, 0.5) : tip.clone().addScaledVector(mine[1], -0.25); p.userData.from ??= {}; const key = mine[0]; p.userData.from[key] ??= from.clone(); p.userData.burst(t - mine[0], p.userData.from[key], mine[1], mine[0] > at.drop ? 3.4 : 1); });
  if (now) {
    const steps = [[-1, 0, 0, 1], [at.up1, 0, 1, 1], [at.up2, 1, 2, 1], [at.down, 2, 1, -1]].filter(([w]) => t >= w).at(-1), next = t >= at.right3;
    recipeScreen.paint((c, w, h) => screens.recipe(c, w, h, { from: steps[1], to: steps[2], move: changed(t, steps[0]), way: steps[3], capsule: { mode: 'Swipe', pose: 'point', did: next ? 'Next track' : t - steps[0] < 0.85 && steps[0] > 0 ? (steps[3] > 0 ? 'Next' : 'Previous') : '' } }));
  }
}

// --- the stage ---------------------------------------------------------------------------------------------------------
const hall = new THREE.Scene(); hall.background = new THREE.Color('#05060d');
const slideScreen = new screens.Screen(1600, 900), show = sets.stage(slideScreen); hall.add(show);
const she = people.presenter(); she.group.position.set(-1.15, 0, 0.35); hall.add(she.group);
const crowd = people.audience([{ z: 3.15, y: 0.06, n: 10, gap: 0.6 }, { z: 3.95, y: 0.1, n: 9, gap: 0.64 }]); hall.add(crowd);
sets.reflections(hall, [{ color: '#7fb4ff', power: 6, at: [0, 3, -4], size: [5, 3] }, { color: '#ffd9b0', power: 8, at: [2, 4, 3], size: [1, 1] }], 0.4, '#05060d');
const hallLights = new Lights(hall, { key: { color: '#fff0dc', power: 145, from: [0.0, 3.6, 4.6], to: [-1.15, 0.8, 0.35], size: 0.22, angle: 0.25, soft: 0.6 }, sky: { left: '#3a5fd0', right: '#7a45d8', front: '#3a4a86', above: '#4a78e0', power: 0.85 }, reach: 2.6, at: [-0.8, 0.8, 0.2] });
const behind = new THREE.DirectionalLight('#69a8ff', 3); behind.position.set(0, 2, -3); hall.add(behind);
const confetti = Array.from({ length: 5 }, (_, i) => { const p = sets.puff(70, 0.036, ['#ff5c7a', '#ffd23f', '#3fd0ff', '#7ee6bd', '#b06bff'][i], true); hall.add(p); return p; });
const SLIDE = ['#2f8fe0', '#ff5a55', '#8a55ff', '#ffa13d', '#8a55ff'];

const TALK = [[0, 'open_palm'], [at.slide1 - 0.6, 'point'], [at.volume + 1.4, 'fist'], [at.volume + 1.62, 'thumbs_up'], [at.drop - 0.05, 'open_palm']];
function bePresenter(t, now) {
  const m = music(t), up = flick(t, at.slide1) + flick(t, at.slide2) + flick(t, at.slide3), enter = 1 - outCubic((t - at.stage) / 1.3);
  const thumb = smooth(at.volume + 1.4, at.volume + 1.75, t) * (1 - smooth(at.drop - 0.1, at.drop, t)), drop = t >= at.drop - 0.05 ? 1 : 0, talk = drop || thumb > 0.5 ? 0 : 1;
  const spin = drop ? inOut((t - 40.9375) / 0.9) * Math.PI * 2 : 0, sway = Math.sin(Math.PI * m.beat / 2), bob = Math.abs(Math.sin(Math.PI * m.beat));
  const home = t >= at.volume ? 0 : -1.15; she.group.position.set(home - 1.5 * enter * (t < at.volume ? 1 : 0), 0, 0.35); she.group.rotation.y = (t < at.volume ? 0.22 + 0.9 * enter : 0) + spin;
  hallLights.from.set(she.group.position.x + 1.1, 3.6, 4.6); hallLights.key.target.position.set(she.group.position.x, 0.85, 0.35);
  she.wheels.forEach((w, i) => { w.rotation.x = 1.5 * enter / 0.29 + (i ? -1 : 1) * spin * 0.95; });
  she.body.rotation.set(0.03 * talk * wander(t * 1.6, 4) - 0.05 * drop, 0.05 * wander(t * 1.1, 6), 0.02 * sway * (1 + 2 * drop)); she.body.position.y = drop * 0.02 * bob;
  const R = V(-0.34, 1.04 + 0.16 * up, 0.3).lerp(V(-0.32, 1.02 + 0.05 * m.pulse, 0.36), thumb).lerp(V(-0.36, 1.32 + 0.05 * bob, 0.1), drop); R.x += 0.008 * wander(t * 1.3, 1); R.y += 0.012 * talk * wander(t * 1.3, 2);
  const onWheel = V(0.3, 0.6, 0.1), L = V(0.25, 0.76, 0.3).lerp(onWheel, Math.max(enter * 1.2 > 1 ? 1 : enter * 1.2, thumb)).lerp(V(0.36, 1.32 + 0.05 * bob, 0.1), drop && t < 40.9 ? 1 : 0); L.x += 0.02 * talk * wander(t * 1.7, 7); L.y += 0.03 * talk * wander(t * 1.9, 8);
  she.right.reach(V(-0.125, 0.905, -0.03), R, V(-1, -0.7, -0.1)); she.left.reach(V(0.125, 0.905, -0.03), L, V(1, -0.5, -0.4));
  hold(she.right.hand, she.right.arm, R, [-0.4 * up, 0.1 * (1 - thumb), 0.12 - 0.46 * thumb], posed(TALK, t), now); hold(she.left.hand, she.left.arm, L, [mix(0.7, 0, drop), -0.3 * talk, mix(-0.5, -0.15, drop)], posed([[0, 'relaxed'], [at.drop - 0.1, 'open_palm']], t), now);
  she.head.express({ look: [0.15 * wander(t, 3), 0], blink: blinks(t, [27.6, 29.9, 32.0, 37.0]), brow: 0.3 + 0.5 * Math.max(0, up) + thumb * 0.5 * m.pulse, smile: 0.95, wide: 0.7, open: drop ? 1 : talk ? 0.2 + 0.5 * Math.abs(Math.sin(t * 8.5) * Math.sin(t * 3.1)) : 0.5 });
  she.head.group.rotation.set(-0.04 - 0.08 * drop, 0.12 * wander(t * 1.1, 9) * talk, 0.06 * sway);
  const s = [[-1, 0, 0], [at.slide1, 0, 1], [at.slide2, 1, 2], [at.slide3, 2, 3], [at.drop, 4, 4]].filter(([w]) => t >= w).at(-1), k = changed(t, s[0], 0.45);
  if (now) slideScreen.paint((c, w, h) => screens.slides(c, w, h, { from: s[1], to: s[2], move: k, way: 1, t, pulse: m.pulse, beat: m.beat }));
  const color = new THREE.Color(SLIDE[s[1]]).lerp(new THREE.Color(drop ? ['#ff4f8a', '#3fd0ff', '#ffb52e', '#8a55ff'][Math.floor(m.beat) % 4] : SLIDE[s[2]]), drop ? 1 : k), flash = 1 + 1.2 * Math.exp(-(t - s[0]) * 5) * (s[0] > 0 ? 1 : 0);
  behind.color.copy(color); behind.intensity = 3 * flash; hallLights.power = 0.8 * (1 + 0.25 * m.pulse) * (drop ? 1.7 : 1); hallLights.colors = { left: color, right: drop ? '#7a45d8' : color, front: '#8c96c4', above: color };
  show.light.color.setScalar(1.15 * (1 + 0.1 * m.pulse)); show.mirror.material.color.copy(show.light.color);
  show.beams.forEach((b, i) => { b.rotation.z = (i - 3.5) * -0.09 + (drop ? 0.38 : 0.07) * Math.sin(t * (drop ? 4 : 1.1) + i * 1.3); b.rotation.x = -0.15 + (drop ? 0.3 : 0.05) * Math.sin(t * 2.3 + i); b.material.uniforms.color.value.copy(color).lerp(new THREE.Color('#fff'), 0.15); b.material.uniforms.k.value = (drop ? 0.32 + 0.5 * m.pulse : 0.1 + 0.05 * m.pulse) * (i > 1 && i < 6 && !drop ? 0.45 : 1); });
  const cheer = drop ? 1 : smooth(at.slide3, at.slide3 + 0.3, t) * 0.0;
  crowd.all.forEach((p) => { p.position.y = p.userData.y + (cheer ? 0.11 * Math.abs(Math.sin(Math.PI * m.beat + p.userData.k * 0.8)) : 0.008 * Math.sin(t * 2 + p.userData.k * 9)); });
  confetti.forEach((p, i) => { const a = t - at.drop - 0.02; p.userData.burst(drop && a < 2.6 ? a * 0.55 : -1, V((i - 2) * 1.05, 0.7, 1.2), V((i - 2) * 0.4, 4.2, 0.7), 7); });
}

// --- the shots ---------------------------------------------------------------------------------------------------------
const lens = new THREE.PerspectiveCamera(32, 16 / 9, 0.05, 60), lens2 = lens.clone(), lens3 = lens.clone();
/** Sets a camera. `p` holds from, at, fov, focus (a point or a distance), aperture and roll. */
function film(camera, p, t, still = false) {
  const h = still ? 0 : 0.006; camera.position.set(p.from[0] + h * wander(t * 0.9, 11), p.from[1] + h * wander(t * 0.8, 12), p.from[2]);
  camera.up.set(Math.sin(p.roll ?? 0), Math.cos(p.roll ?? 0), 0); camera.lookAt(p.at[0] + h * wander(t * 0.7, 13), p.at[1] + h * wander(t, 14), p.at[2]); camera.fov = p.fov;
  camera.updateMatrixWorld(true);
  const f = Array.isArray(p.focus) ? -V(...p.focus).applyMatrix4(camera.matrixWorldInverse).z : p.focus;
  return { focus: f, aperture: p.aperture ?? 0.006 };
}
const lerp3 = (a, b, k) => a.map((x, i) => mix(x, b[i], k));
const glide = (a, b, k) => ({ from: lerp3(a.from, b.from, k), at: lerp3(a.at, b.at, k), fov: mix(a.fov, b.fov, k), focus: Array.isArray(a.focus) ? lerp3(a.focus, b.focus, k) : mix(a.focus, b.focus, k), aperture: mix(a.aperture ?? 0.006, b.aperture ?? 0.006, k), roll: mix(a.roll ?? 0, b.roll ?? 0, k) });
const FACE = [0, 1.385, 0.24];

/** One shot: from when, in which place, and the camera for a wide and for a tall picture at 0..1 of its length. */
const SHOTS = [
  { from: 0, set: 'cold', look: { exposure: 0.85 }, wide: (k) => glide({ from: [0.34, 1.46, 1.95], at: [0.12, 1.36, 0], fov: 30, focus: FACE, aperture: 0.009 }, { from: [0.18, 1.43, 1.6], at: [0.06, 1.37, 0], fov: 30, focus: FACE, aperture: 0.009 }, k), tall: (k) => glide({ from: [0.2, 1.46, 2.2], at: [0.02, 1.3, 0], fov: 34, focus: FACE, aperture: 0.009 }, { from: [0.1, 1.43, 1.85], at: [0.01, 1.32, 0], fov: 34, focus: FACE, aperture: 0.009 }, k) },
  { from: at.wide, set: 'cold', behind: true, look: { exposure: 1.05 }, wide: (k, t) => glide({ from: [-0.95, 1.92, -1.5], at: [-0.28, 1.02, 2.6], fov: 40, focus: [-0.3, 1.5, 0], aperture: 0.02 }, { from: [-1.12, 1.88, -1.35], at: [-0.3, 1.0, 2.6], fov: 38, focus: [0.4, 0.75, 2.5], aperture: 0.02 }, smooth(0.1, 0.75, k)), tall: (k) => glide({ from: [-0.72, 2.25, -1.9], at: [-0.12, 1.0, 2.6], fov: 44, focus: [-0.3, 1.5, 0], aperture: 0.02 }, { from: [-0.86, 2.2, -1.75], at: [-0.14, 0.98, 2.6], fov: 42, focus: [0.4, 0.75, 2.5], aperture: 0.02 }, smooth(0.1, 0.75, k)) },
  { from: at.front, set: 'cold', wide: (k) => glide({ from: [0.3, 1.36, 2.75], at: [-0.12, 1.2, 0], fov: 32, focus: FACE, aperture: 0.012 }, { from: [0.12, 1.36, 2.5], at: [-0.16, 1.24, 0], fov: 32, focus: FACE, aperture: 0.012 }, inOut(k)), tall: (k) => glide({ from: [0.1, 1.36, 3.0], at: [-0.16, 1.14, 0], fov: 36, focus: FACE, aperture: 0.012 }, { from: [0.0, 1.36, 2.7], at: [-0.18, 1.18, 0], fov: 36, focus: FACE, aperture: 0.012 }, inOut(k)) },
  { from: at.aim, set: 'cold', behind: true, wide: (k) => glide({ from: [-0.78, 1.98, -1.15], at: [-0.14, 1.12, 2.7], fov: 32, focus: [0, 1.05, 2.8], aperture: 0.012 }, { from: [-0.66, 1.72, -0.45], at: [-0.1, 1.09, 2.7], fov: 28, focus: [0, 1.05, 2.8], aperture: 0.012 }, inOut(k)), tall: (k) => glide({ from: [-0.74, 2.1, -1.75], at: [-0.27, 1.1, 2.7], fov: 42, focus: [0, 1.05, 2.8], aperture: 0.012 }, { from: [-0.72, 1.92, -1.3], at: [-0.27, 1.08, 2.7], fov: 40, focus: [0, 1.05, 2.8], aperture: 0.012 }, inOut(k)) },
  { from: at.groove, set: 'cold', wide: (k) => glide({ from: [-0.55, 1.3, 2.3], at: [-0.1, 1.26, 0], fov: 31, focus: FACE, aperture: 0.009 }, { from: [-0.25, 1.32, 2.25], at: [-0.1, 1.28, 0], fov: 31, focus: FACE, aperture: 0.009 }, k), tall: (k) => glide({ from: [-0.4, 1.3, 2.6], at: [-0.12, 1.2, 0], fov: 36, focus: FACE, aperture: 0.009 }, { from: [-0.2, 1.32, 2.5], at: [-0.12, 1.2, 0], fov: 36, focus: FACE, aperture: 0.009 }, k) },
  { from: at.over, set: 'cold', behind: true, look: { exposure: 1.05 }, wide: (k) => glide({ from: [-0.8, 1.96, -1.1], at: [-0.18, 1.12, 2.7], fov: 32, focus: [-0.4, 1.15, 1.8], aperture: 0.007 }, { from: [-0.76, 1.9, -0.9], at: [-0.18, 1.12, 2.7], fov: 31, focus: [-0.4, 1.15, 1.8], aperture: 0.007 }, inOut(k)), tall: (k) => glide({ from: [-0.8, 2.1, -1.65], at: [-0.3, 1.1, 2.7], fov: 43, focus: [-0.4, 1.15, 1.8], aperture: 0.006, roll: 0 }, { from: [-0.78, 2.05, -1.5], at: [-0.3, 1.1, 2.7], fov: 42, focus: [-0.4, 1.15, 1.8], aperture: 0.006, roll: 0 }, k) },
  { from: 14.0, set: 'cold', wide: (k) => glide({ from: [0.75, 1.0, 2.35], at: [-0.08, 1.12, 0], fov: 38, focus: FACE, aperture: 0.01, roll: 0.05 }, { from: [-0.35, 1.05, 2.15], at: [-0.1, 1.16, 0], fov: 38, focus: FACE, aperture: 0.01, roll: -0.05 }, inOut(k)), tall: (k) => glide({ from: [0.6, 1.0, 2.6], at: [-0.1, 1.08, 0], fov: 42, focus: FACE, aperture: 0.01, roll: 0.05 }, { from: [-0.35, 1.05, 2.4], at: [-0.12, 1.1, 0], fov: 42, focus: FACE, aperture: 0.01, roll: -0.05 }, inOut(k)) },
  { from: 16.0, set: 'cold', behind: true, look: { exposure: 1.05 }, wide: (k) => glide({ from: [-0.76, 1.9, -0.95], at: [-0.17, 1.12, 2.7], fov: 31, focus: [-0.4, 1.15, 1.8], aperture: 0.007 }, { from: [-0.72, 1.84, -0.7], at: [-0.17, 1.12, 2.7], fov: 30, focus: [-0.4, 1.15, 1.8], aperture: 0.007 }, inOut(k)), tall: (k) => glide({ from: [-0.78, 2.05, -1.5], at: [-0.29, 1.1, 2.7], fov: 42, focus: [-0.4, 1.15, 1.8], aperture: 0.006, roll: 0 }, { from: [-0.76, 2.0, -1.35], at: [-0.28, 1.1, 2.7], fov: 41, focus: [-0.4, 1.15, 1.8], aperture: 0.006, roll: 0 }, k) },
  { from: 19.875, set: 'cold', wide: (k) => glide({ from: [0.2, 1.4, 1.75], at: [-0.02, 1.36, 0], fov: 32, focus: FACE, aperture: 0.009 }, { from: [0.12, 1.4, 1.5], at: [0, 1.37, 0], fov: 32, focus: FACE, aperture: 0.009 }, k), tall: (k) => glide({ from: [0.16, 1.4, 2.1], at: [-0.02, 1.3, 0], fov: 36, focus: FACE, aperture: 0.009 }, { from: [0.1, 1.4, 1.8], at: [0, 1.32, 0], fov: 36, focus: FACE, aperture: 0.009 }, k) },
  { from: at.baker, set: 'kitchen', wide: (k) => glide({ from: [-0.1, 1.5, 3.5], at: [0.42, 1.16, 0], fov: 33, focus: [0.05, 1.25, 0.2] }, { from: [0.1, 1.44, 3.0], at: [0.4, 1.17, 0], fov: 33, focus: [0.05, 1.25, 0.2] }, outCubic(k)), tall: (k) => glide({ from: [0.15, 1.55, 3.9], at: [0.52, 1.1, 0], fov: 39, focus: [0.05, 1.25, 0.2], aperture: 0.006, roll: 0 }, { from: [0.25, 1.5, 3.5], at: [0.54, 1.12, 0], fov: 39, focus: [0.05, 1.25, 0.2], aperture: 0.006, roll: 0 }, outCubic(k)) },
  { from: 22.375, set: 'kitchen', wide: (k) => glide({ from: [0.12, 1.42, 2.45], at: [0.5, 1.2, 0.1], fov: 33, focus: [0.4, 1.25, 0.4] }, { from: [0.3, 1.4, 2.3], at: [0.52, 1.2, 0.1], fov: 33, focus: [0.4, 1.25, 0.4] }, k), tall: (k) => glide({ from: [0.36, 1.46, 3.05], at: [0.6, 1.14, 0.1], fov: 40, focus: [0.4, 1.25, 0.4], aperture: 0.006, roll: 0 }, { from: [0.44, 1.44, 2.95], at: [0.61, 1.14, 0.1], fov: 40, focus: [0.4, 1.25, 0.4], aperture: 0.006, roll: 0 }, k) },
  { from: 25.875, set: 'kitchen', whip: at.right3, wide: () => ({ from: [0.3, 1.36, 1.85], at: [0.1, 1.27, 0], fov: 34, focus: [0.08, 1.3, 0.2], aperture: 0.012 }), tall: () => ({ from: [0.3, 1.36, 2.1], at: [0.12, 1.24, 0], fov: 40, focus: [0.08, 1.3, 0.2], aperture: 0.012 }) },
  { from: at.stage, set: 'hall', wide: (k) => glide({ from: [0.5, 1.0, 7.6], at: [0, 1.55, 0], fov: 38, focus: [-1.15, 1, 0.3] }, { from: [0.2, 1.1, 6.4], at: [-0.1, 1.6, 0], fov: 37, focus: [-1.15, 1, 0.3] }, outCubic(k)), tall: (k) => glide({ from: [0.2, 1.0, 9.2], at: [-0.4, 1.75, 0], fov: 40, focus: [-1.15, 1, 0.3] }, { from: [0.0, 1.1, 8.0], at: [-0.45, 1.75, 0], fov: 39, focus: [-1.15, 1, 0.3] }, outCubic(k)) },
  { from: 28.25, set: 'hall', wide: (k) => glide({ from: [-0.5, 1.0, 3.9], at: [-0.42, 1.28, 0], fov: 35, focus: [-1.1, 1.1, 0.5], aperture: 0.008 }, { from: [-0.7, 1.05, 3.6], at: [-0.46, 1.3, 0], fov: 35, focus: [-1.1, 1.1, 0.5], aperture: 0.008 }, k), tall: (k) => glide({ from: [-0.5, 1.0, 4.7], at: [-0.4, 1.36, 0], fov: 44, focus: [-1.1, 1.1, 0.5], aperture: 0.006, roll: 0 }, { from: [-0.6, 1.05, 4.4], at: [-0.42, 1.38, 0], fov: 45, focus: [-1.1, 1.1, 0.5], aperture: 0.006, roll: 0 }, k) },
  { from: 30.25, set: 'hall', wide: (k) => glide({ from: [-2.55, 0.92, 2.55], at: [-0.75, 1.42, 0], fov: 43, focus: [-1.1, 1.0, 0.5], aperture: 0.008, roll: -0.04 }, { from: [-2.3, 0.97, 2.7], at: [-0.7, 1.44, 0], fov: 43, focus: [-1.1, 1.0, 0.5], aperture: 0.008, roll: -0.03 }, k), tall: (k) => glide({ from: [-2.5, 0.92, 3.5], at: [-0.85, 1.4, 0], fov: 49, focus: [-1.1, 1.1, 0.5], aperture: 0.006, roll: -0.04 }, { from: [-2.3, 0.97, 3.6], at: [-0.8, 1.42, 0], fov: 49, focus: [-1.1, 1.1, 0.5], aperture: 0.006, roll: -0.03 }, k) },
  { from: 32.125, set: 'hall', wide: (k) => glide({ from: [0.1, 0.72, 5.9], at: [-0.15, 1.45, 0], fov: 38, focus: [-1.1, 1, 0.5] }, { from: [0.35, 0.85, 6.7], at: [-0.05, 1.5, 0], fov: 38, focus: [-1.1, 1, 0.5] }, k), tall: (k) => glide({ from: [-0.3, 0.72, 7.2], at: [-0.5, 1.6, 0], fov: 41, focus: [-1.1, 1, 0.5] }, { from: [-0.1, 0.85, 8.0], at: [-0.45, 1.65, 0], fov: 41, focus: [-1.1, 1, 0.5] }, k) },
  { from: at.volume, set: 'three' },
  { from: at.drop, set: 'hall', look: { bloom: 0.8 }, wide: (k) => glide({ from: [0, 0.9, 5.6], at: [0, 1.5, 0], fov: 44, focus: [0, 1, 0.5] }, { from: [0, 1.25, 6.6], at: [0, 1.6, 0], fov: 44, focus: [0, 1, 0.5] }, outCubic(k)), tall: (k) => glide({ from: [0, 0.9, 5.4], at: [0, 1.5, 0], fov: 52, focus: [0, 1, 0.5] }, { from: [0, 1.25, 6.4], at: [0, 1.6, 0], fov: 52, focus: [0, 1, 0.5] }, outCubic(k)) },
  { from: at.drop + 0.9375, set: 'kitchen', wide: (k) => glide({ from: [-0.3, 1.0, 2.5], at: [0.1, 1.52, 0], fov: 44, focus: [0.05, 1.3, 0.1], roll: 0.05 }, { from: [0.25, 1.05, 2.25], at: [0.1, 1.54, 0], fov: 44, focus: [0.05, 1.3, 0.1], roll: -0.03 }, k), tall: (k) => glide({ from: [-0.2, 1.0, 2.7], at: [0.06, 1.5, 0], fov: 50, focus: [0.05, 1.3, 0.1], roll: 0.05 }, { from: [0.2, 1.05, 2.45], at: [0.06, 1.52, 0], fov: 50, focus: [0.05, 1.3, 0.1], roll: -0.03 }, k) },
  { from: at.drop + 1.875, set: 'cold', look: { bloom: 0.7 }, wide: (k) => glide({ from: [-0.7, 0.98, 2.1], at: [-0.1, 1.2, 0], fov: 42, focus: FACE, roll: -0.07 }, { from: [0.35, 1.04, 1.95], at: [-0.08, 1.24, 0], fov: 42, focus: FACE, roll: 0.06 }, inOut(k)), tall: (k) => glide({ from: [-0.6, 0.98, 2.4], at: [-0.12, 1.14, 0], fov: 46, focus: FACE, roll: -0.07 }, { from: [0.3, 1.04, 2.25], at: [-0.1, 1.18, 0], fov: 46, focus: FACE, roll: 0.06 }, inOut(k)) },
  { from: at.drop + 2.8125, set: 'hall', look: { bloom: 0.8 }, wide: (k) => glide({ from: [0.5, 0.55, 3.0], at: [0, 1.05, 0.3], fov: 40, focus: [0, 1, 0.4], roll: 0.04 }, { from: [-0.4, 0.75, 3.3], at: [0, 1.12, 0.3], fov: 40, focus: [0, 1, 0.4], roll: -0.04 }, k), tall: (k) => glide({ from: [0.4, 0.55, 3.4], at: [0, 1.05, 0.3], fov: 44, focus: [0, 1, 0.4], roll: 0.04 }, { from: [-0.4, 0.75, 3.7], at: [0, 1.12, 0.3], fov: 44, focus: [0, 1, 0.4], roll: -0.04 }, k) },
  { from: at.app, set: 'app' },
  { from: 44.6875, set: 'cold', behind: true, look: { exposure: 1.05 }, wide: (k) => glide({ from: [-0.7, 1.8, -0.7], at: [-0.12, 1.1, 2.7], fov: 29, focus: [0, 1.05, 2.8], aperture: 0.01 }, { from: [-0.66, 1.74, -0.5], at: [-0.1, 1.09, 2.7], fov: 28, focus: [0, 1.05, 2.8], aperture: 0.01 }, inOut(k)), tall: (k) => glide({ from: [-0.72, 1.98, -1.35], at: [-0.26, 1.08, 2.7], fov: 41, focus: [0, 1.05, 2.8], aperture: 0.01 }, { from: [-0.7, 1.92, -1.2], at: [-0.26, 1.08, 2.7], fov: 40, focus: [0, 1.05, 2.8], aperture: 0.01 }, inOut(k)) },
  { from: 46.2, set: 'cold', wide: (k) => glide({ from: [0.12, 1.38, 2.15], at: [-0.1, 1.27, 0], fov: 32, focus: FACE, aperture: 0.009 }, { from: [0.1, 1.42, 2.6], at: [-0.02, 1.24, 0], fov: 32, focus: FACE, aperture: 0.009 }, inOut(k)), tall: (k) => glide({ from: [0.08, 1.38, 2.45], at: [-0.1, 1.2, 0], fov: 37, focus: FACE, aperture: 0.009 }, { from: [0.06, 1.42, 2.9], at: [-0.03, 1.18, 0], fov: 37, focus: FACE, aperture: 0.009 }, inOut(k)) },
  { from: at.card, set: 'app' },
];

/** The words. Each says what the hand does, or why. */
const WORDS = [
  [0.35, 2.45, 'It was cold.'], [2.75, 4.5, 'The mouse was over there.'], [7.15, 8.3, 'Point.'], [8.5, 9.9, 'Pinch.'],
  [12.35, 14.0, 'Flick right: next song.'], [18.4, 19.875, 'Left: the one before.'], [22.45, 24.45, 'Flick up: next step.'], [24.6, 25.8, 'Down: one back.'],
  [28.35, 30.2, 'Flick up: next slide.'], [34.5, 37.7, 'Thumb up: louder.'],
];
function write(c, w, h, t) {
  const tall = h > w, size = tall ? h * 0.036 : h * 0.05;
  for (const [from, to, words] of WORDS) {
    if (t < from || t > to) continue;
    const a = smooth(from, from + 0.18, t) * (1 - smooth(to - 0.16, to, t));
    const shade = c.createLinearGradient(0, h * (tall ? 0.8 : 0.74), 0, h); shade.addColorStop(0, 'rgba(8,8,14,0)'); shade.addColorStop(1, 'rgba(8,8,14,.62)'); c.globalAlpha = a; c.fillStyle = shade; c.fillRect(0, h * 0.7, w, h * 0.3 + 1);
    font(c, size, 600, -0.025); c.textBaseline = 'alphabetic'; c.textAlign = tall ? 'center' : 'left';
    c.shadowColor = 'rgba(0,0,0,.55)'; c.shadowBlur = size * 0.6; c.fillStyle = '#fff';
    c.fillText(words, tall ? w / 2 : w * 0.055, (tall ? h * 0.925 : h * 0.9) + (1 - outCubic((t - from) / 0.35)) * size * 0.35);
    c.shadowBlur = 0; c.globalAlpha = 1;
  }
  if (t >= at.volume && t < at.drop) { // the volume, one step per beat
    const n = Math.floor((t - at.volume) / 0.46875), f = (t - at.volume) / 0.46875 - n, v = clamp((3 + n + outCubic(f * 2.5)) / 11), bw = w * (tall ? 0.7 : 0.4), bh = h * 0.0085, x = tall ? (w - bw) / 2 : w * 0.545, y = tall ? h * 0.955 : h * 0.888;
    c.fillStyle = 'rgba(255,255,255,.28)'; c.beginPath(); c.roundRect(x, y, bw, bh, bh); c.fill(); c.fillStyle = '#7ee6bd'; c.shadowColor = '#7ee6bd'; c.shadowBlur = bh * (1 + 3 * Math.exp(-f * 5)); c.beginPath(); c.roundRect(x, y, bw * v, bh, bh); c.fill(); c.shadowBlur = 0;
  }
}

/** The shot at a time, for a picture of that shape. Null where the app itself is shown (see tools/make_trailer.py). */
export function shot(t, shape) {
  const i = SHOTS.findLastIndex((s) => s.from <= t + 1e-6), S = SHOTS[i], next = SHOTS[i + 1]?.from ?? line.end, tall = shape < 1;
  if (S.set === 'app') return null;
  const be = { cold: (x, now) => { beHero(x, now); mood(x, S.behind); place.back.visible = !S.behind; hero.group.visible = true; }, kitchen: beBaker, hall: bePresenter };
  if (S.set === 'three') {
    const cams = [
      [cold, lens, coldLights, { from: [-0.1, 1.38, 2.3], at: [-0.21, 1.27, 0], fov: 26, half: 0.56, focus: FACE }],
      [kitchen, lens2, kitchenLights, { from: [0.28, 1.34, 2.4], at: [0.2, 1.3, 0], fov: 25, half: 0.5, focus: [0.1, 1.3, 0.2] }],
      [hall, lens3, hallLights, { from: [-0.16, 1.12, 2.7], at: [-0.15, tall ? 1.0 : 1.13, 0.3], fov: tall ? 26 : 23, half: 0.46, focus: [0, 1.1, 0.4] }],
    ];
    const starts = [at.volume, at.volume + 0.9375, at.volume + 1.875], g = tall ? 0.006 : 0.005;
    return {
      look: { exposure: 1.02 }, write, prepare(x) { this.pose(x, true); },
      pose(x, now) { this.now = x; place.back.visible = true; beHero(x, now); mood(x); beBaker(x, now); bePresenter(x, now); },
      parts() {
        const in_ = starts.map((s) => outCubic((this.now - s) / 0.42)), open = 1 + in_[1] + in_[2]; let from = 0; const lean = 1 - 0.1 * ((this.now - at.volume) / 3.75);
        return cams.map(([scene, camera, lights, p], k) => {
          const size = k ? in_[k] / open : 1 / open, a = from; from += size; if (size < 0.02) return null;
          const q = { ...p, from: [p.from[0], p.from[1], p.from[2] * lean] }, view = tall ? [0, a + (k ? g / 2 : 0), 1, size - (k ? g / 2 : 0) - (k < 2 ? g / 2 : 0)] : [a + (k ? g / 2 : 0), 0, size - (k ? g / 2 : 0) - (k < 2 ? g / 2 : 0), 1];
          const panel = view[2] / view[3] * shape; q.fov = Math.max(p.fov, 2 * Math.atan(p.half / (p.from[2] - 0.2) / panel) * 180 / Math.PI);
          return { scene, camera, lights, view, ...film(camera, q, this.now) };
        }).filter(Boolean);
      },
    };
  }
  const [scene, lights] = { cold: [cold, coldLights], kitchen: [kitchen, kitchenLights], hall: [hall, hallLights] }[S.set];
  return {
    more: (x) => (S.whip && Math.abs(x - S.whip + 0.05) < 0.12 ? 4 : 1),
    look: S.look, write, prepare(x) { this.pose(x, true); }, pose(x, now) { this.now = x; be[S.set](x, now); },
    lookAt: (x) => ({ fade: smooth(0, 0.7, x) * (S.from === 46.2 ? 1 - smooth(at.card - 0.45, at.card, x) : 1), exposure: (S.look?.exposure ?? 1) * (S.from === 46.2 ? 1 - 0.35 * smooth(at.hide, at.hide + 0.8, x) : 1) }),
    parts() {
      const k = clamp((this.now - S.from) / (next - S.from)), p = (tall ? S.tall : S.wide)(k, this.now);
      const kick = music(this.now), punch = kick.track && this.now > at.right1 && kick.track !== 'elise' ? 1 - 0.012 * kick.pulse : 1;
      if (S.whip) { const x = smooth(-0.12, 0.02, this.now - S.whip); p.at = [p.at[0] - 2.0 * x, p.at[1], p.at[2]]; }
      return [{ scene, camera: lens, lights, ...film(lens, { ...p, fov: p.fov * punch }, this.now) }];
    },
  };
}
