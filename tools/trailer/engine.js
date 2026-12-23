// Draws a frame as the average of many: each one with the camera, the lamps and the time moved a little. That gives soft
// shadows, light that darkens in corners, depth of field, motion blur and smooth edges, as in an offline renderer.
import * as THREE from 'three';
import { FullScreenQuad } from 'three/addons/postprocessing/Pass.js';

export const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;
renderer.toneMapping = THREE.NoToneMapping;
renderer.autoClear = false;

const half = { type: THREE.HalfFloatType, magFilter: THREE.LinearFilter, minFilter: THREE.LinearFilter };
let one, sum, small = [];
let W = 0, H = 0;

export function resize(w, h) {
  if (w === W && h === H) return;
  W = w; H = h;
  renderer.setPixelRatio(1);
  renderer.setSize(w, h, false);
  one?.dispose(); sum?.dispose(); small.forEach((s) => s.forEach((t) => t.dispose()));
  one = new THREE.WebGLRenderTarget(w, h, { ...half, depthBuffer: true });
  sum = new THREE.WebGLRenderTarget(w, h, { ...half, depthBuffer: false });
  small = [4, 8, 16, 32].map((d) => [0, 1].map(() => new THREE.WebGLRenderTarget(Math.ceil(w / d), Math.ceil(h / d), { ...half, depthBuffer: false })));
}

const vertexShader = 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }';
const pass = (fragmentShader, uniforms, more = {}) => new FullScreenQuad(new THREE.ShaderMaterial({ vertexShader, fragmentShader, uniforms, depthTest: false, depthWrite: false, ...more }));

const adding = pass('varying vec2 vUv; uniform sampler2D map; uniform float k; void main(){ gl_FragColor = vec4(min(texture2D(map, vUv).rgb, vec3(24.0)) * k, 1.0); }',
  { map: { value: null }, k: { value: 1 } }, { blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, transparent: true });
const shrinking = pass(`varying vec2 vUv; uniform sampler2D map; uniform vec2 step; uniform float cut;
  void main(){ vec3 c = vec3(0.0);
    for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) c += texture2D(map, vUv + vec2(x, y) * step).rgb;
    c /= 9.0; float l = max(c.r, max(c.g, c.b)); gl_FragColor = vec4(c * smoothstep(cut, cut * 2.2 + 1e-4, l + (cut > 0.0 ? 0.0 : 1.0)), 1.0); }`,
  { map: { value: null }, step: { value: new THREE.Vector2() }, cut: { value: 0 } });
const blurring = pass(`varying vec2 vUv; uniform sampler2D map; uniform vec2 step;
  void main(){ vec3 c = texture2D(map, vUv).rgb * 0.2; float w[4]; w[0]=0.17; w[1]=0.12; w[2]=0.075; w[3]=0.035;
    for (int i = 0; i < 4; i++) c += (texture2D(map, vUv + step * float(i + 1)).rgb + texture2D(map, vUv - step * float(i + 1)).rgb) * w[i];
    gl_FragColor = vec4(c, 1.0); }`, { map: { value: null }, step: { value: new THREE.Vector2() } });
const grading = pass(`varying vec2 vUv;
  uniform sampler2D map, b0, b1, b2, b3, text; uniform float exposure, bloom, vignette, grain, seed, contrast, saturation, fade, lines; uniform vec2 size; uniform vec3 lift, gain;
  float hash(vec2 p){ vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
  vec3 film(vec3 x){ // Khronos' neutral curve: colours stay what they were painted, only the brightest parts roll off
    float s = 0.8 - 0.04, d = 0.15; float m = min(x.r, min(x.g, x.b)); float o = m < 0.08 ? m - 6.25 * m * m : 0.04; x -= o;
    float p = max(x.r, max(x.g, x.b)); if (p < s) return x;
    float e = 1.0 - s; float n = 1.0 - e * e / (p + e - s); x *= n / p; float g = 1.0 - 1.0 / (d * (p - n) + 1.0); return mix(x, vec3(n), g); }
  void main(){
    vec2 c = vUv - 0.5; float r2 = dot(c * vec2(size.x / size.y, 1.0), c * vec2(size.x / size.y, 1.0));
    vec2 shift = c * r2 * 0.0035;
    vec3 col = vec3(texture2D(map, vUv + shift).r, texture2D(map, vUv).g, texture2D(map, vUv - shift).b);
    vec3 glow = texture2D(b0, vUv).rgb * 0.35 + texture2D(b1, vUv).rgb * 0.3 + texture2D(b2, vUv).rgb * 0.22 + texture2D(b3, vUv).rgb * 0.13;
    col = (col + glow * bloom) * exposure * mix(1.0, 1.0 - smoothstep(0.1, 1.0, r2), vignette);
    col = col * gain + lift;
    col = film(max(col, 0.0));
    float l = dot(col, vec3(0.2126, 0.7152, 0.0722));
    col = mix(vec3(l), col, saturation);
    col = pow(max(col, 0.0), vec3(1.0 / 2.2));
    col = mix(col, col * col * (3.0 - 2.0 * col), contrast);
    col *= fade;
    vec4 t = texture2D(text, vUv); col = col * (1.0 - t.a) + t.rgb;
    col += (hash(gl_FragCoord.xy + seed * 91.7) - 0.5) * grain;
    gl_FragColor = vec4(col, 1.0); }`,
  { map: { value: null }, b0: { value: null }, b1: { value: null }, b2: { value: null }, b3: { value: null }, text: { value: null }, exposure: { value: 1 }, bloom: { value: 0.5 }, vignette: { value: 0.5 },
    grain: { value: 0.03 }, seed: { value: 0 }, contrast: { value: 0.35 }, saturation: { value: 1.08 }, fade: { value: 1 }, lines: { value: 0 }, size: { value: new THREE.Vector2(1, 1) }, lift: { value: new THREE.Vector3() }, gain: { value: new THREE.Vector3(1, 1, 1) } });

// the text over the picture
const paper = document.createElement('canvas');
const ink = paper.getContext('2d');
const text = new THREE.CanvasTexture(paper);
text.colorSpace = THREE.NoColorSpace;
text.premultiplyAlpha = true;
text.generateMipmaps = false;
text.minFilter = THREE.LinearFilter;

const halton = (i, b) => { let f = 1, r = 0; for (; i > 0; i = Math.floor(i / b)) { f /= b; r += f * (i % b); } return r; };

/** The lamps of a set: `key` throws the main shadow, `sky` is sampled all around for the soft one. */
export class Lights {
  constructor(scene, { key, sky, reach = 3.2, at = [0, 0.8, 0] }) {
    this.key = new THREE.SpotLight(key.color, key.power, 0, key.angle ?? 0.6, key.soft ?? 0.7, 2);
    this.key.castShadow = true;
    this.key.shadow.mapSize.set(1536, 1536);
    this.key.shadow.radius = 2.5;
    this.key.shadow.bias = -0.0006; this.key.shadow.normalBias = 0.02;
    this.key.shadow.camera.near = 0.4; this.key.shadow.camera.far = 18;
    this.from = new THREE.Vector3(...key.from);
    this.size = key.size ?? 0.35;
    this.key.target.position.set(...(key.to ?? at));
    this.sky = new THREE.DirectionalLight('#fff', 1);
    this.sky.castShadow = true;
    this.sky.shadow.mapSize.set(1024, 1024);
    this.sky.shadow.radius = 4;
    this.sky.shadow.bias = -0.001; this.sky.shadow.normalBias = 0.03;
    Object.assign(this.sky.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach, near: 0.1, far: reach * 5 });
    this.sky.target.position.set(...at);
    this.colors = sky; this.reach = reach; this.at = new THREE.Vector3(...at);
    this.power = sky.power ?? 1;
    scene.add(this.key, this.key.target, this.sky, this.sky.target);
    this.a = new THREE.Color(); this.b = new THREE.Color();
  }
  jitter(i, n) {
    const u = halton(i + 1, 2), v = halton(i + 1, 3), a = v * Math.PI * 2, r = Math.sqrt(u) * this.size;
    this.key.position.copy(this.from).add(new THREE.Vector3(Math.cos(a) * r, Math.sin(a) * r * 0.8, Math.sin(a) * r * 0.6));
    // a direction of the sky, more often from above; the set decides its colour: from the left, the right, the front, above
    const p = (i + 0.5) / n, y = Math.sqrt(1 - p * 0.92), phi = i * 2.399963 + 0.6, q = Math.sqrt(1 - y * y);
    const d = new THREE.Vector3(Math.cos(phi) * q, y, Math.sin(phi) * q);
    const c = this.colors;
    this.a.set(c.left).lerp(this.b.set(c.right), 0.5 + 0.5 * d.x);
    this.a.lerp(this.b.set(c.front), Math.max(0, d.z) * 0.6).lerp(this.b.set(c.above), Math.max(0, y - 0.35) * 0.9);
    this.sky.color.copy(this.a);
    this.sky.intensity = this.power;
    this.sky.position.copy(this.at).addScaledVector(d, this.reach * 2.4);
  }
}

/**
 * Draws a frame. `shot` has: prepare(t), pose(t), parts() -> [{scene, camera, lights, focus, aperture, view: [x, y, w, h]}],
 * look: grading values, and write(ink, w, h, t) for the text.
 */
export function draw(shot, t, { samples = 12, shutter = 0.5, fps = 30 } = {}) {
  shot.prepare?.(t);
  samples = Math.round(samples * (shot.more?.(t) ?? 1)); // quick movements need more pictures to blur into one
  renderer.setRenderTarget(sum); renderer.setClearColor(0, 1); renderer.clear();
  for (let i = 0; i < samples; i++) {
    const now = t + ((i + 0.5) / samples - 0.5) * shutter / fps;
    shot.pose(now);
    renderer.setRenderTarget(one); renderer.setScissorTest(false); renderer.setViewport(0, 0, W, H); renderer.clear();
    for (const { scene, camera, lights, focus = 3, aperture = 0, view = [0, 0, 1, 1] } of shot.parts()) {
      const [x, y, w, h] = [view[0] * W, view[1] * H, view[2] * W, view[3] * H].map(Math.round);
      lights?.jitter(i, samples);
      camera.aspect = w / h; camera.updateProjectionMatrix(); camera.updateMatrixWorld(true);
      const home = camera.position.clone();
      const a = halton(i + 1, 3) * Math.PI * 2, r = Math.sqrt(halton(i + 1, 5)) * aperture, dx = Math.cos(a) * r, dy = Math.sin(a) * r;
      camera.translateX(dx); camera.translateY(dy); camera.updateMatrixWorld(true);
      const e = camera.projectionMatrix.elements;
      e[8] += -e[0] * dx / focus + (halton(i + 1, 2) - 0.5) * 2 / w;
      e[9] += -e[5] * dy / focus + (halton(i + 1, 3) - 0.5) * 2 / h;
      camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
      one.viewport.set(x, H - y - h, w, h); one.scissor.set(x, H - y - h, w, h); one.scissorTest = true;
      renderer.setRenderTarget(one);
      renderer.render(scene, camera);
      camera.position.copy(home);
    }
    one.scissorTest = false; one.viewport.set(0, 0, W, H);
    adding.material.uniforms.map.value = one.texture; adding.material.uniforms.k.value = 1 / samples;
    renderer.setRenderTarget(sum); adding.render(renderer);
  }
  // glow
  const look = { exposure: 1, bloom: 0.5, vignette: 0.5, grain: 0.028, contrast: 0.35, saturation: 1.08, fade: 1, cut: 0.9, lift: [0, 0, 0], gain: [1, 1, 1], ...shot.look, ...(shot.lookAt?.(t) ?? {}) };
  let from = sum;
  small.forEach(([a, b], i) => {
    const s = shrinking.material.uniforms;
    s.map.value = from.texture; s.step.value.set(1.2 / from.width, 1.2 / from.height); s.cut.value = i ? 0 : look.cut;
    renderer.setRenderTarget(a); shrinking.render(renderer);
    const u = blurring.material.uniforms;
    u.map.value = a.texture; u.step.value.set(1.3 / a.width, 0); renderer.setRenderTarget(b); blurring.render(renderer);
    u.map.value = b.texture; u.step.value.set(0, 1.3 / a.height); renderer.setRenderTarget(a); blurring.render(renderer);
    from = a;
  });
  if (paper.width !== W || paper.height !== H) { paper.width = W; paper.height = H; text.dispose(); }
  ink.setTransform(1, 0, 0, 1, 0, 0); ink.clearRect(0, 0, W, H);
  shot.write?.(ink, W, H, t);
  text.needsUpdate = true;
  const g = grading.material.uniforms;
  g.map.value = sum.texture; small.forEach(([a], i) => { g['b' + i].value = a.texture; }); g.text.value = text;
  for (const name of ['exposure', 'bloom', 'vignette', 'grain', 'contrast', 'saturation', 'fade']) g[name].value = look[name];
  g.seed.value = Math.round(t * fps) % 97; g.size.value.set(W, H); g.lift.value.set(...look.lift); g.gain.value.set(...look.gain);
  renderer.setRenderTarget(null); renderer.setViewport(0, 0, W, H); grading.render(renderer);
}

// --- helpers for time ------------------------------------------------------------------------------------------------
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const mix = (a, b, k) => a + (b - a) * k;
export const smooth = (a, b, x) => { const k = clamp((x - a) / (b - a)); return k * k * (3 - 2 * k); };
export const outCubic = (x) => 1 - (1 - clamp(x)) ** 3;
export const inOut = (x) => { x = clamp(x); return x < 0.5 ? 4 * x ** 3 : 1 - (-2 * x + 2) ** 3 / 2; };
/** Runs to 1 and past it, and settles. */
export const spring = (x, bounce = 0.35, speed = 9) => (x <= 0 ? 0 : 1 - Math.exp(-x * speed * (1 - bounce)) * Math.cos(x * speed * (0.6 + bounce * 1.6)));
/** A smooth random walk. */
export const wander = (t, seed = 0) => (Math.sin(t * 1.3 + seed * 7.1) + Math.sin(t * 2.17 + seed * 3.7) * 0.6 + Math.sin(t * 3.71 + seed * 1.3) * 0.3) / 1.9;
